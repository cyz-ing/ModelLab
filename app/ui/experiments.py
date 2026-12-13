from __future__ import annotations

import streamlit as st
import json
from app import evaluation, evaluation_rules, prompts, questions

from app.errors import ServiceError
from app.services import catalog, evaluations, experiments as service, ollama_runs
from app.ui.common import STATUS, choose_experiment, heading, initialize_selection, navigate, perform, requested_id, table, text_panel, question_panel
from app.ui.common import lineage, structured_panel
from app.ui.charts import bars


def overview(user):
    actor = user["user_id"]
    heading("实验总览", "查看可访问的实验，比较运行结果，或开始一组新的模型评测。")
    rows = service.list_experiments(actor)
    columns = st.columns(4)
    for column, label, value in zip(columns, ["可访问实验", "已完成", "成功运行", "失败运行"],
                                    [len(rows), sum(row["status"] == "COMPLETED" for row in rows),
                                     sum(row["success_count"] for row in rows), sum(row["failed_count"] for row in rows)]):
        column.metric(label, value)
    st.caption("演示实验及模拟运行的数据用于展示系统流程，不代表真实模型性能。")
    labels = {"all": "全部状态", "DRAFT": "草稿", "RUNNING": "运行中", "COMPLETED": "已完成"}
    requested = st.query_params.get("status", "all")
    initialize_selection("overview_status", list(labels), requested)
    selected = st.radio("实验状态", list(labels),
                        format_func=lambda value: labels[value], horizontal=True, key="overview_status")
    st.query_params["status"] = selected
    filtered = [dict(row, status_label=STATUS[row["status"]]) for row in rows if selected == "all" or row["status"] == selected]
    search = st.text_input("搜索实验", placeholder="实验名称、编号、数据集或创建者", key="overview_search").strip().casefold()
    filtered = [row for row in filtered if not search or search in " ".join(str(row[k]) for k in ("name", "experiment_id", "dataset_name", "owner_name")).casefold()]
    st.caption("当前列表 {} 项 / 可访问 {} 项；统计卡片覆盖全部可访问实验。".format(len(filtered), len(rows)))
    table(filtered, [("experiment_id", "编号"), ("name", "实验"), ("subject", "学科"), ("dataset_name", "数据集"),
                     ("status_label", "状态"), ("config_count", "配置数"), ("run_count", "运行数"),
                     ("owner_name", "创建者")], "当前筛选下没有实验。可以切换状态或创建新实验。")
    if rows:
        chosen = choose_experiment(rows, "overview_experiment")
        if chosen and st.button("打开实验工作台", type="primary"):
            navigate("workbench", chosen["experiment_id"])
    if user["role"] != "observer":
        _new_experiment(user)


def _new_experiment(user):
    actor = user["user_id"]
    datasets = [row for row in catalog.list_datasets(actor) if row["item_count"]]
    configurations = catalog.list_configurations(actor)
    with st.expander("新建实验"):
        if not datasets or not configurations:
            st.info("需要至少一个包含题目的数据集和一套评测配置。请先在题库、模型与提示词页面准备。")
            return
        by_dataset = {row["dataset_id"]: row for row in datasets}
        by_config = {row["config_id"]: row for row in configurations}
        with st.form("new_experiment"):
            name = st.text_input("实验名称", max_chars=200, placeholder="例如 E002 提示词对比…", autocomplete="off")
            dataset_id = st.selectbox("实验数据集", list(by_dataset),
                                      format_func=lambda value: "{} / {} / {} 个版本".format(by_dataset[value]["name"], by_dataset[value]["subject"], by_dataset[value]["item_count"]))
            config_ids = st.multiselect("参与对比的配置", list(by_config),
                                        format_func=lambda value: "#{} {} / {} v{} / 温度 {}".format(value, by_config[value]["model_name"], by_config[value]["prompt_name"], by_config[value]["prompt_version_no"], by_config[value]["temperature"]))
            st.caption("实验学科沿用所选数据集。创建后先保存为草稿，运行时再锁定结果。")
            if st.form_submit_button("创建实验草稿", type="primary"):
                perform(service.create_experiment, "实验草稿已创建，可在工作台查看运行方式。",
                        actor, name, by_dataset[dataset_id]["subject"], dataset_id, config_ids)


def workbench(user):
    actor = user["user_id"]
    heading("实验工作台", "对比各配置的评测指标和耗时，单独查看失败运行。")
    chosen = choose_experiment(service.list_experiments(actor), "workbench_experiment")
    if chosen is None:
        if user["role"] != "observer":
            _new_experiment(user)
        return
    experiment = service.get_experiment(actor, chosen["experiment_id"])
    eid = experiment["experiment_id"]
    real = experiment['execution_mode'] == 'ollama'
    rating = '参考答案匹配率' if real else '正确率'
    st.header(experiment["name"])
    st.caption("{} · {} · 创建者 {}".format(STATUS[experiment["status"]], experiment["dataset_name"], experiment["owner_name"]))
    st.caption('Ollama 本机真实运行；规则评测检查事实和关键含义，原严格匹配率保留用于对照。' if real else '模拟运行；输出与指标为合成数据。')
    metrics = st.columns(4)
    for column, label, value in zip(metrics, ["评测配置", "总运行", "成功", "失败"],
                                    [experiment["config_count"], experiment["run_count"], experiment["success_count"], experiment["failed_count"]]):
        column.metric(label, value)
    st.caption("实验 #{} · 请求成功率 {} · 请求成功不等于回答正确。".format(
        eid, "{:.1%}".format(experiment['success_count'] / experiment['run_count']) if experiment['run_count'] else '暂无运行'))
    _input_preview(actor, eid, real)
    if experiment["status"] == "COMPLETED":
        st.info("实验已完成，题目版本、配置与结果已锁定，可继续查看和追溯。")
    elif experiment['can_edit'] and real and experiment['status'] in ('DRAFT', 'RUNNING'):
        with st.form('ollama_run_{}'.format(eid)):
            confirmed = st.checkbox('确认使用本机 Ollama 真实运行；运行时锁定题集和配置。')
            st.caption('逐条保存真实输出、耗时和Token数；中断后可继续尚未写入的组合。已记录失败不会自动重试。')
            label = '继续剩余真实运行' if experiment['status'] == 'RUNNING' else '开始 Ollama 真实运行'
            if st.form_submit_button(label, type='primary'):
                if confirmed:
                    bar = st.progress(0, text='正在连接本机模型…')
                    perform(ollama_runs.run_experiment, '真实运行已完成。', actor, eid,
                            lambda done, total: bar.progress(done / total, text='已处理 {} / {}'.format(done, total)))
                else:
                    st.error('请先确认真实运行与锁定操作。')
    elif experiment["can_edit"] and experiment["status"] == "DRAFT":
        with st.form("run_{}".format(eid)):
            confirmed = st.checkbox("确认模拟运行；完成后锁定本实验及其数据集。")
            st.caption("使用合成输出，不调用真实模型 API。失败请求也保留运行记录。")
            if st.form_submit_button("模拟运行并完成实验", type="primary"):
                if confirmed:
                    perform(service.run_experiment, "模拟运行完成，结果已保存并锁定。", actor, eid)
                else:
                    st.error("请先确认运行与锁定操作。")
    elif experiment["status"] == "RUNNING":
        st.info("实验正在运行，完成后可查看全部结果。")
    else:
        st.info("你可以查看此实验，但没有运行权限。")

    assessments = _evaluation_summary(user, experiment) if real else {}
    comparison = service.comparison(actor, eid)
    if any(row["run_count"] for row in comparison):
        st.header("原严格匹配与耗时对照" if real else "配置效果对比")
        chart_rows = []
        for row in comparison:
            chart_rows.append({
                "配置": "{} / {} v{} / #{}".format(row["model_name"], row["prompt_name"], row["prompt_version_no"], row["config_id"]),
                rating + '（%）': float(row["accuracy"]) * 100 if row["accuracy"] is not None else None,
                "平均耗时（ms）": float(row["avg_latency_ms"]) if row["avg_latency_ms"] is not None else None,
            })
        left, right = st.columns(2)
        with left:
            bars(chart_rows, "配置", rating + '（%）', rating, "%", percent=True)
        with right:
            bars(chart_rows, "配置", "平均耗时（ms）", "平均响应耗时", "ms", color="#395CAC")
        st.caption("按实验内配置对比，不构成跨模型性能排名；Prompt、参数和题目条件应结合明细解释。")
        bars([{"请求状态": "成功返回", "次数": experiment["success_count"]},
              {"请求状态": "请求失败", "次数": experiment["failed_count"]}],
             "请求状态", "次数", "运行请求分布", "次", color="#395CAC")
        st.caption('匹配率以成功返回为分母，完整JSON字段与参考答案比较；开放文本需人工复核。耗时和Token来自真实请求。' if real else "正确率与平均耗时以成功运行计算；失败请求不计入正确率分母。全部数值为模拟数据。")
        data = [dict(row, accuracy_percent=round(float(row["accuracy"]) * 100, 2) if row["accuracy"] is not None else None) for row in comparison]
        table(data, [("model_name", "模型"), ("prompt_name", "提示词"), ("prompt_version_no", "版本"),
                     ("success_count", "成功"), ("failed_count", "失败"), ("accuracy_percent", rating + '（%）'),
                     ("avg_latency_ms", "平均耗时（ms）")], height=250)

    st.header("运行明细")
    runs = service.list_runs(actor, eid)
    run_labels = {"all": "全部运行", "SUCCESS": "成功返回", "FAILED": "失败运行"}
    requested = st.query_params.get("runs", "all")
    initialize_selection("run_filter_{}".format(eid), list(run_labels), requested)
    status = st.radio("运行状态", list(run_labels),
                      format_func=lambda value: run_labels[value], horizontal=True, key="run_filter_{}".format(eid))
    st.query_params["runs"] = status
    visible = [dict(row, status_label="请求失败" if row["status"] == "FAILED" else "未判定" if row["is_correct"] is None else ('匹配' if row['is_correct'] else '未匹配') if real else "答对" if row["is_correct"] else "答错")
               for row in runs if status == "all" or row["status"] == status]
    if real:
        options = {'all': '全部评测结果', **evaluation.LABELS}
        verdict = st.radio('规则评测结果', list(options), format_func=options.get,
                           horizontal=True, key='evaluation_filter_{}'.format(eid))
        visible = [dict(row, evaluation_label=evaluation.LABELS[assessments[row['result_id']]['status']],
                        evaluation_score=float(assessments[row['result_id']]['score']))
                   if row['result_id'] in assessments else dict(row, evaluation_label='不适用（请求失败）' if row['status'] == 'FAILED' else '未评测', evaluation_score=None)
                   for row in visible if verdict == 'all' or
                   (row['result_id'] in assessments and assessments[row['result_id']]['status'] == verdict)]
    query = st.text_input("搜索运行记录", placeholder="运行编号、模型或题目", key="run_search_{}".format(eid)).strip().casefold()
    visible = [row for row in visible if not query or query in " ".join(str(row[k]) for k in ("run_id", "model_name", "question_text")).casefold()]
    table(visible, [("run_id", "运行编号"), ("model_name", "模型"), ("prompt_version_no", "Prompt 版本"),
                    ("question_text", "题目"), ("status_label", "原严格匹配" if real else "结果"), ("latency_ms", "耗时（ms）"),
                    ("error_message", "失败原因")] +
          ([("evaluation_label", "规则判定"), ("evaluation_score", "规则得分")] if real else []),
          "没有符合当前筛选的运行记录。")
    succeeded = {row["result_id"]: row for row in visible if row["result_id"] is not None}
    if succeeded:
        result = st.selectbox("选择结果追溯", list(succeeded),
                              format_func=lambda value: "结果 #{} · {} · {}".format(value, succeeded[value]["model_name"], questions.title(succeeded[value]["question_text"])[:50]))
        if st.button("查看这条结果的完整来源"):
            navigate("trace", eid, result)
    if user["role"] != "observer" and (user["role"] == "admin" or experiment["owner_id"] == actor):
        _access(user, experiment)


def _evaluation_summary(user, experiment):
    actor, eid = user['user_id'], experiment['experiment_id']
    rows = evaluations.list_results(actor, eid)
    # 服务按当前规则筛选；再按结果编号去重，确保每条回答只贡献一个样本。
    rows = list({row['result_id']: row for row in rows}.values())
    st.header('规则评测')
    st.caption('规则 {}：必要要点全部满足才达标；缺少说明计部分分，核心事实、数值、单位或约束错误不达标。无待审核状态。'.format(evaluation_rules.VERSION))
    if rows:
        summaries = []
        for config_id in sorted({r['config_id'] for r in rows}):
            group = [r for r in rows if r['config_id'] == config_id]
            summaries.append({'config_id': config_id, 'version': group[0]['prompt_version_no'], 'count': len(group),
                'passed': sum(r['status'] == 'PASS' for r in group),
                'partial': sum(r['status'] == 'PARTIAL' for r in group),
                'failed': sum(r['status'] == 'FAIL' for r in group),
                'rate': round(100 * sum(r['status'] == 'PASS' for r in group) / len(group), 2),
                'average': round(sum(float(r['score']) for r in group) / len(group), 2),
                'wording': sum(r['category'] == 'wording' for r in group)})
        table(summaries, [('config_id', '配置'), ('version', 'Prompt 版本'), ('count', '已评测'),
            ('passed', '达标'), ('partial', '部分达标'), ('failed', '未达标'), ('rate', '规则达标率（%）'),
            ('average', '平均规则得分'), ('wording', '仅措辞或格式不同')], height=250)
        st.caption('达标率分母为当前规则已评测的成功回答；请求失败单列。已评测 {} / {} 条成功回答。'.format(len(rows), experiment['success_count']))
        plot = [dict(r, label="配置 #{} / Prompt v{}".format(r['config_id'], r['version'])) for r in summaries]
        left, right = st.columns(2)
        with left:
            bars(plot, 'label', 'rate', '规则达标率', '%', percent=True)
        with right:
            bars(plot, 'label', 'average', '平均评测得分', '分', color='#395CAC')
        bars([{'判定': label, '回答数': sum(r['status'] == status for r in rows)}
              for status, label in [('PASS', '达标'), ('PARTIAL', '部分达标'), ('FAIL', '未达标')]],
             '判定', '回答数', '规则评分分布', '条', color='#395CAC')
    else:
        st.info('当前规则尚无评分。未评测不等于未达标。')
    if (experiment['status'] == 'COMPLETED' and len(rows) < experiment['success_count']
            and (user['role'] == 'admin' or experiment['owner_id'] == actor)):
        if st.button('按当前规则追加评测', key='regrade_{}'.format(eid)):
            perform(evaluations.regrade, '规则评测已追加，原始结果保持不变。', actor, eid)
    return {r['result_id']: r for r in rows}


def _input_preview(actor, experiment_id, real=False):
    with st.expander("评测配置与输入预览"):
        choices = service.input_choices(actor, experiment_id)
        configurations = {row["config_id"]: row for row in choices["configurations"]}
        cases = {row["case_version_id"]: row for row in choices["cases"]}
        table(choices["configurations"], [("model_name", "模型"), ("prompt_name", "提示词"),
              ("prompt_version_no", "版本"), ("temperature", "温度"), ("params_json", "参数")], height=250)
        if not configurations or not cases:
            st.info("请先为实验准备题目和配置。")
            return
        configuration = st.selectbox("预览配置", list(configurations), key="input_config_{}".format(experiment_id),
            format_func=lambda value: "{} / {} v{}".format(configurations[value]["model_name"],
                configurations[value]["prompt_name"], configurations[value]["prompt_version_no"]))
        case = st.selectbox("预览题目", list(cases), key="input_case_{}".format(experiment_id),
            format_func=lambda value: questions.title(cases[value]["question_text"]))
        st.caption('以下按所选版本生成输入，不包含参考答案和评分要点。' + ('真实运行将发送至本机Ollama。' if real else '模拟运行不会发送真实模型请求。'))
        text_panel("完整输入预览", service.preview_input(actor, experiment_id, configuration, case))


def _access(user, experiment):
    actor, eid = user["user_id"], experiment["experiment_id"]
    with st.expander("实验查看与编辑授权"):
        rows = service.list_access(actor, eid)
        table(rows, [("username", "账号"), ("role", "角色"), ("can_edit", "允许编辑")], "暂无额外授权。", 180)
        if experiment["status"] == "COMPLETED":
            st.caption("已完成实验的授权已锁定。请在运行前设置观察者访问权限。")
            return
        users = {row["user_id"]: row for row in service.list_users(actor) if row["user_id"] != experiment["owner_id"]}
        if not users:
            st.info("暂无可授权的其他账号。")
            return
        target = st.selectbox("授权账号", list(users), format_func=lambda value: users[value]["username"], key="grant_user_{}".format(eid))
        with st.form("grant_{}_{}".format(eid, target)):
            editable = st.checkbox("允许编辑和运行", disabled=users[target]["role"] == "observer",
                                   help="观察者始终为只读。实验完成后，所有角色都不能修改。")
            if st.form_submit_button("保存授权"):
                perform(service.set_access, "实验授权已保存。", actor, eid, target,
                        editable and users[target]["role"] != "observer")
        if rows:
            existing = {row["user_id"]: row for row in rows}
            with st.form("revoke_{}".format(eid)):
                revoke = st.selectbox("撤销授权账号", list(existing), format_func=lambda value: existing[value]["username"])
                confirmed = st.checkbox("确认撤销此账号的实验授权。")
                if st.form_submit_button("撤销授权"):
                    if confirmed:
                        perform(service.remove_access, "实验授权已撤销。", actor, eid, revoke)
                    else:
                        st.error("请先确认撤销操作。")


def trace(user):
    actor = user["user_id"]
    heading("结果追溯", "回到执行时的题目、提示词和参数，核对每一条结果的完整来源。")
    chosen = choose_experiment(service.list_experiments(actor), "trace_experiment")
    if chosen is None:
        return
    eid = chosen["experiment_id"]
    runs = [row for row in service.list_runs(actor, eid) if row["result_id"] is not None]
    if not runs:
        st.info("此实验还没有成功结果。先在工作台运行实验，或选择已有结果的实验。")
        return
    by_result = {row["result_id"]: row for row in runs}
    requested = requested_id("result")
    if requested is not None and requested not in by_result:
        raise ServiceError("结果不属于当前实验或没有访问权限，请从工作台重新选择。")
    ids = list(by_result)
    initialize_selection("trace_result_{}".format(eid), ids, requested)
    selected = st.selectbox("评测结果", ids,
                            format_func=lambda value: "#{} {} / Prompt v{} / {}".format(value, by_result[value]["model_name"], by_result[value]["prompt_version_no"], questions.title(by_result[value]["question_text"])[:50]),
                            key="trace_result_{}".format(eid))
    st.query_params["result"] = str(selected)
    row = service.get_trace(actor, selected)
    real = row['provider'] == 'Ollama'
    st.header("{} · 结果 #{}".format(row["experiment_name"], selected))
    st.caption("{} · Run #{} · {} · {}".format("Ollama 真实运行" if real else "模拟运行", row['run_id'], row['model_name'], STATUS[row['experiment_status']]))
    lineage([('01 实验', '#{} · {}'.format(eid, row['experiment_name'])),
             ('02 数据集', '#{} · {}'.format(row['dataset_id'], row['dataset_name'])),
             ('03 题目版本', '#{} · v{}'.format(row['case_version_id'], row['case_version_no'])),
             ('04 评测配置', '#{} · 温度 {}'.format(row['config_id'], row['temperature'])),
             ('05 模型 / Prompt', '{} · Prompt #{} / v{}'.format(row['model_name'], row['prompt_version_id'], row['prompt_version_no'])),
             ('06 运行记录', 'Run #{} · 第 {} 次'.format(row['run_id'], row['attempt_no'])),
             ('07 原始结果', 'Result #{}'.format(selected)),
             ('08 评分历史', '按规则版本查看下方记录' if real else '模拟匹配判定')])
    metrics = st.columns(4)
    for column, label, value in zip(metrics, ["原严格匹配" if real else "判定", "耗时", "输入 Token", "输出 Token"],
                                    [('匹配' if row['is_correct'] else '未匹配') if real else "正确" if row["is_correct"] else "错误", "{} ms".format(row["latency_ms"]), row["input_tokens"], row["output_tokens"]]):
        column.metric(label, value)
    tokens = (row['input_tokens'], row['output_tokens'])
    st.caption("运行状态：{} · 总 Token：{} · 固定历史版本，不随资源后续修订改变。".format(
        '成功返回' if row['run_status'] == 'SUCCESS' else '请求失败',
        sum(tokens) if all(value is not None for value in tokens) else '未记录'))
    if real:
        history = evaluations.history(actor, selected)
        if history:
            st.subheader('规则评测依据')
            versions = {h['evaluation_id']: h for h in history}
            picked = st.selectbox('评测规则版本', list(versions),
                format_func=lambda value: versions[value]['rule_version'], key='evaluation_version_{}'.format(selected))
            record = versions[picked]
            detail = json.loads(record['details_json'])
            st.write('{} · 得分 {} · {}'.format(evaluation.LABELS[record['status']], record['score'],
                                               evaluation.CATEGORIES[record['category']]))
            table([dict(f, importance='核心' if f['core'] else '说明') for f in detail['fields']],
                [('field', '字段'), ('importance', '要求'), ('score', '得分'), ('reason', '判定依据')])
            with st.expander('逐项证据与规则快照'):
                st.json(detail)
                st.caption('规则摘要 {} · 输入摘要 {} · 评测时间 {}'.format(
                    record['rule_digest'], record['source_digest'], record['created_at']))
        else:
            st.info('该回答尚无规则评分；原始匹配判定与规则评分相互独立。')
    question_panel("题目 #{} / v{}".format(row["case_id"], row["case_version_no"]), row["question_text"])
    left, right = st.columns(2)
    with left:
        structured_panel("标准答案", row["standard_answer"])
    with right:
        structured_panel("模型输出", row["model_output"])
    with st.expander("历史 Prompt 原文", expanded=True):
        text_panel("{} / v{}".format(row["prompt_name"], row["prompt_version_no"]), row["prompt_content"])
    with st.expander("按冻结版本重建输入"):
        st.caption('按冻结版本重建输入。' + ('本实验调用了Ollama；匹配标签不是语义评分，原始输出供人工复核。' if real else '当前实验使用模拟输出，未发送真实模型请求。'))
        text_panel("完整输入", prompts.render(row["prompt_content"], row["question_text"]))
    st.header("执行信息")
    table([row], [("owner_username", "实验创建者"), ("executed_by_username", "执行账号"),
                  ("executed_at", "执行时间"), ("attempt_no", "尝试次数"), ("dataset_name", "数据集"),
                  ("model_name", "模型"), ("provider", "厂商"), ("version_tag", "模型版本"),
                  ("temperature", "温度")], height=100)
    text_panel("配置参数", row["params_json"])
    if st.button("返回实验工作台", key="trace_back"):
        navigate("workbench", eid)
