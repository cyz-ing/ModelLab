from __future__ import annotations

import streamlit as st
import json

from app import questions
from app.services import catalog as service
from app.ui.common import heading, initialize_selection, perform, requested_id, table, text_panel, question_panel


CASE_COLUMNS = [("case_id", "题目编号"), ("version_no", "版本"), ("subject", "学科"),
                ("question_text", "题目"), ("standard_answer", "标准答案")]


def datasets(user):
    actor = user["user_id"]
    heading("题库与版本", "修改题目时新增版本。实验始终保留当时选定的题目和答案。")
    rows = service.list_datasets(actor)
    with st.expander("新建数据集", expanded=not rows):
        with st.form("new_dataset"):
            name = st.text_input("数据集名称", max_chars=200, placeholder="例如 初中数学测试集…", autocomplete="off")
            subject = st.text_input("学科", value="数学", max_chars=50, autocomplete="off")
            description = st.text_area("数据集说明", placeholder="说明题目范围和用途…")
            if st.form_submit_button("创建数据集", type="primary"):
                perform(service.create_dataset, "数据集已创建。", actor, name, subject, description)
    if not rows:
        st.info("创建一个数据集，再添加题目或复用已有版本。")
        return
    by_id = {row["dataset_id"]: row for row in rows}
    ids = list(by_id)
    requested = requested_id("dataset")
    initialize_selection("dataset_selection", ids, requested)
    selected = st.selectbox("选择数据集", ids,
                            format_func=lambda value: by_id[value]["name"], key="dataset_selection")
    st.query_params["dataset"] = str(selected)
    dataset = by_id[selected]
    editable = user["role"] == "admin" or dataset["created_by"] == actor
    col1, col2, col3 = st.columns(3)
    col1.metric("学科", dataset["subject"])
    col2.metric("题目版本", dataset["item_count"])
    col3.metric("编辑状态", "已锁定" if dataset["locked"] else "可编辑" if editable else "只读")
    if dataset["description"]:
        st.write(dataset["description"])
    current = service.dataset_versions(actor, selected)
    table(current, CASE_COLUMNS, "这个数据集还没有题目，请在下方添加。")
    structured = {row["case_version_id"]: row for row in current if questions.decode(row["question_text"]) is not None}
    if structured:
        with st.expander("查看结构化题目", expanded=True):
            preview = st.selectbox("题目详情", list(structured),
                                   format_func=lambda value: _case_label(structured[value]), key="preview_{}".format(selected))
            question_panel("题目 v{}".format(structured[preview]["version_no"]), structured[preview]["question_text"])
            st.markdown("**参考答案（单独保存，不放入提问材料）**")
            st.json(questions.load_json(structured[preview]["standard_answer"]))
    if dataset["locked"]:
        st.info("该题集已被运行中或已完成的实验使用。需要调整题目集合时，请新建数据集并复用题目版本。")
    elif editable:
        choices = ["添加题目", "复用已有版本", "移出题目"]
        requested = st.query_params.get("dataset_action", choices[0])
        initialize_selection("dataset_action", choices, requested)
        action = st.radio("编辑数据集", choices,
                          horizontal=True, key="dataset_action")
        st.query_params["dataset_action"] = action
        if action == "添加题目":
            input_mode = st.radio("题目输入方式", ["纯文本", "结构化 JSON"], horizontal=True,
                                  key="input_mode_{}".format(selected))
            with st.form("new_case_{}".format(selected)):
                if input_mode == "纯文本":
                    question = st.text_area("题目内容", placeholder="例如 计算 12 ÷ 4 的结果…")
                    answer = st.text_area("标准答案", placeholder="填写可用于判分的标准答案…")
                else:
                    template = {
                        "format": questions.FORMAT, "code": "CUSTOM-001", "title": "根据材料提取信息", "task_type": "信息提取",
                        "material": {"text": "模拟活动将在2026年5月1日举行。", "data": {}},
                        "instruction": "仅根据材料返回活动日期，使用 YYYY-MM-DD。",
                        "output_fields": {"event_date": "string"},
                        "source": {"kind": "synthetic", "reference": "教学模拟材料"},
                        "evaluation_points": ["日期与材料一致，不补写地点或参与人数"]}
                    st.caption("按固定字段填写材料和任务。参考答案另存，输出字段与答案字段须一致。")
                    question = st.text_area("题目 JSON", value=json.dumps(template, ensure_ascii=False, indent=2), height=320)
                    answer = st.text_area("参考答案 JSON", value='{"event_date":"2026-05-01"}')
                if st.form_submit_button("添加题目并创建 v1", type="primary"):
                    perform(service.add_case, "题目已加入数据集。", actor, selected, question, answer, input_mode == "结构化 JSON")
        elif action == "复用已有版本":
            existing_ids = {row["case_version_id"] for row in current}
            available = [row for row in service.list_case_versions(actor)
                         if row["subject"] == dataset["subject"] and row["case_version_id"] not in existing_ids]
            if not available:
                st.info("暂无可加入的同学科题目版本。可以先添加题目或新增版本。")
            else:
                versions = {row["case_version_id"]: row for row in available}
                with st.form("reuse_version_{}".format(selected)):
                    version = st.selectbox("选择题目版本", list(versions), format_func=lambda value: _case_label(versions[value]))
                    if st.form_submit_button("加入数据集"):
                        perform(service.attach_version, "题目版本已加入数据集。", actor, selected, version)
        else:
            if current:
                versions = {row["case_version_id"]: row for row in current}
                with st.form("remove_version_{}".format(selected)):
                    version = st.selectbox("移出的题目版本", list(versions), format_func=lambda value: _case_label(versions[value]))
                    confirmed = st.checkbox("确认从此数据集移出，保留题目版本原文。")
                    if st.form_submit_button("移出选中版本"):
                        if confirmed:
                            perform(service.remove_version, "题目版本已从数据集移出。", actor, selected, version)
                        else:
                            st.error("请先确认移出操作。")
            else:
                st.info("数据集没有可移出的题目。")

    st.header("题目版本记录")
    all_versions = service.list_case_versions(actor)
    mine = [row for row in all_versions if user["role"] == "admin" or row["created_by"] == actor]
    if not mine:
        st.info("暂无你可修订的题目。新增题目后，可在这里保存下一版。")
        return
    versions = {row["case_version_id"]: row for row in mine}
    version_id = st.selectbox("查看或修订题目", list(versions), format_func=lambda value: _case_label(versions[value]), key="revise_case")
    source = versions[version_id]
    history = [row for row in all_versions if row["case_id"] == source["case_id"]]
    table(history, CASE_COLUMNS, height=180)
    with st.expander("保存题目新版本"):
        st.caption("旧版本保持不变；新版本需要在可编辑的数据集中手动加入。")
        with st.form("revise_case_{}".format(version_id)):
            question = st.text_area("新版本题目", value=source["question_text"])
            answer = st.text_area("新版本标准答案", value=source["standard_answer"])
            if st.form_submit_button("保存为新版本", type="primary"):
                perform(service.add_case_version, "题目新版本已保存。", actor, source["case_id"], question, answer,
                        questions.decode(source["question_text"]) is not None)


def _case_label(row):
    return "题目 {} / v{}：{}".format(row["case_id"], row["version_no"], questions.title(row["question_text"])[:70])


def models(user):
    actor = user["user_id"]
    heading("模型与提示词", "将模型、提示词版本和参数组合成固定配置，供实验直接复用。")
    choices = ["模型", "提示词版本", "评测配置"]
    requested = st.query_params.get("catalog_section", choices[0])
    initialize_selection("catalog_section", choices, requested)
    section = st.radio("管理内容", choices,
                       horizontal=True, key="catalog_section")
    st.query_params["catalog_section"] = section
    model_rows = service.list_models(actor)
    prompt_rows = service.list_prompt_versions(actor)
    config_rows = service.list_configurations(actor)
    if section == "模型":
        table(model_rows, [("name", "模型"), ("provider", "厂商"), ("version_tag", "版本标签")], "暂无模型，请添加。", 250)
        with st.expander("添加模型"):
            with st.form("new_model"):
                name = st.text_input("模型名称", max_chars=100, placeholder="例如 Qwen…", autocomplete="off")
                provider = st.text_input("厂商", max_chars=100, placeholder="例如 Alibaba…", autocomplete="off")
                version = st.text_input("模型版本标签", max_chars=100, placeholder="例如 demo-v1…", autocomplete="off")
                if st.form_submit_button("添加模型", type="primary"):
                    perform(service.create_model, "模型已添加。", actor, name, provider, version)
    elif section == "提示词版本":
        with st.expander("创建提示词", expanded=not prompt_rows):
            with st.form("new_prompt"):
                name = st.text_input("提示词名称", max_chars=200, placeholder="例如 数学答案复核…", autocomplete="off")
                content = st.text_area("提示词内容", placeholder="例如 请回答下面的题目：{{question}}…", height=160)
                if st.form_submit_button("创建提示词 v1", type="primary"):
                    perform(service.create_prompt, "提示词已创建。", actor, name, content)
        if prompt_rows:
            versions = {row["prompt_version_id"]: row for row in prompt_rows}
            version = st.selectbox("选择提示词版本", list(versions),
                                   format_func=lambda value: "{} / v{}".format(versions[value]["name"], versions[value]["version_no"]))
            source = versions[version]
            st.caption("Prompt #{} · 历史版本 v{} · 版本编号 #{}".format(source['prompt_id'], source['version_no'], version))
            text_panel("提示词原文", source["content"])
            if user["role"] == "admin" or source["created_by"] == actor:
                with st.form("revise_prompt_{}".format(version)):
                    content = st.text_area("修订内容", value=source["content"], height=150)
                    if st.form_submit_button("保存提示词新版本"):
                        perform(service.add_prompt_version, "提示词新版本已保存。", actor, source["prompt_id"], content)
    else:
        table(config_rows, [("config_id", "配置编号"), ("model_name", "模型"), ("prompt_name", "提示词"),
                            ("prompt_version_no", "提示词版本"), ("temperature", "温度"), ("params_json", "其他参数")])
        if not model_rows or not prompt_rows:
            st.info("先添加模型和提示词，再创建评测配置。")
            return
        model_map = {row["model_id"]: row for row in model_rows}
        prompt_map = {row["prompt_version_id"]: row for row in prompt_rows}
        with st.expander("创建评测配置"):
            with st.form("new_configuration"):
                model = st.selectbox("模型", list(model_map), format_func=lambda value: "{} / {}".format(model_map[value]["name"], model_map[value]["version_tag"]))
                prompt = st.selectbox("提示词版本", list(prompt_map), format_func=lambda value: "{} / v{}".format(prompt_map[value]["name"], prompt_map[value]["version_no"]))
                temperature = st.number_input("温度", min_value=0.0, max_value=2.0, value=0.7, step=0.05)
                params = st.text_area("其他参数（JSON）", value='{"max_tokens":256,"top_p":1}',
                                      help="使用扁平对象；数值最多 10 位小数，不使用科学计数法。温度在上方单独设置。")
                if st.form_submit_button("创建配置", type="primary"):
                    perform(service.create_configuration, "配置已创建。", actor, model, prompt, temperature, params)
