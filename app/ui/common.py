from __future__ import annotations

from html import escape
import logging
import json

import pyodbc
import streamlit as st

from app.db import explain_error
from app.errors import ServiceError
from app import questions


STATUS = {"DRAFT": "草稿", "RUNNING": "运行中", "COMPLETED": "已完成"}
ROLES = {"admin": "管理员", "researcher": "研究员", "observer": "观察者"}


def heading(title, description):
    st.title(title)
    st.caption(description)


def show_error(error):
    if isinstance(error, pyodbc.Error):
        logging.exception("Database operation failed")
    st.error(str(error) if isinstance(error, ServiceError) else explain_error(error))


def perform(action, message, *args):
    """保存成功后重新读取页面数据；业务和数据库错误在操作位置显示。"""
    try:
        with st.spinner("正在保存…"):
            action(*args)
    except (ServiceError, pyodbc.Error) as error:
        show_error(error)
        return
    st.session_state["notice"] = message
    st.rerun()


def navigate(page, experiment=None, result=None):
    st.query_params["page"] = page
    if experiment is not None:
        st.query_params["experiment"] = str(experiment)
        st.session_state.pop(page + "_experiment", None)
    if result is not None:
        st.query_params["result"] = str(result)
        st.session_state.pop("trace_result_{}".format(experiment), None)
    elif "result" in st.query_params:
        del st.query_params["result"]
    st.session_state.pop("navigation", None)
    st.rerun()


def requested_id(name):
    value = st.query_params.get(name)
    if value is None:
        return None
    try:
        number = int(value)
    except ValueError:
        raise ServiceError("链接中的编号无效，请从页面重新选择。")
    if number < 1:
        raise ServiceError("链接中的编号无效，请从页面重新选择。")
    return number


def initialize_selection(key, options, requested=None):
    # 固定控件的默认 index；URL 每次变化时重设 index 会让 Streamlit 重建控件并丢掉本次选择。
    if key not in st.session_state or st.session_state[key] not in options:
        st.session_state[key] = requested if requested in options else options[0]


def choose_experiment(rows, key):
    if not rows:
        st.info("暂无可查看的实验。研究员可新建实验；观察者请联系实验创建者授权。")
        return None
    by_id = {row["experiment_id"]: row for row in rows}
    requested = requested_id("experiment")
    if requested is not None and requested not in by_id:
        raise ServiceError("该实验不存在或你没有查看权限，请返回实验总览选择。")
    ids = list(by_id)
    initialize_selection(key, ids, requested)
    selected = st.selectbox(
        "选择实验", ids,
        format_func=lambda value: "{} · {}".format(by_id[value]["name"], STATUS[by_id[value]["status"]]),
        key=key,
    )
    if requested != selected:
        st.query_params["experiment"] = str(selected)
        if requested is not None and "result" in st.query_params:
            del st.query_params["result"]
    return by_id[selected]


def table(rows, columns, empty="暂无记录。", height=330):
    if not rows:
        st.info(empty)
        return
    st.dataframe(
        [{label: questions.title(row[field]) if field == "question_text" else row[field]
          for field, label in columns} for row in rows],
        use_container_width=True, hide_index=True, height=min(height, max(100, 38 + 35 * len(rows))),
    )


def text_panel(label, value):
    st.html('<section class="text-panel"><h2>{}</h2><div>{}</div></section>'.format(
        escape(label), escape(str(value)),
    ))


def structured_panel(label, value):
    """格式化可解析的 JSON，并始终保留原文。"""
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        text_panel(label, value)
        return
    if not isinstance(parsed, (dict, list)):
        text_panel(label, value)
        return
    with st.container(border=True):
        st.subheader(label)
        st.json(parsed, expanded=True)
        with st.expander(label + " · 原始内容"):
            st.code(value, language="json")


def lineage(items):
    st.html('<div class="lineage">' + ''.join(
        '<div class="lineage-node"><span>{}</span><strong>{}</strong></div>'.format(
            escape(str(label)), escape(str(value))) for label, value in items) + '</div>')


def question_panel(label, text):
    question = questions.decode(text)
    if question is None:
        text_panel(label, text)
        return
    with st.container(border=True):
        st.subheader(question["title"])
        st.caption("{} / {} / {}".format(label, question["code"], question["task_type"]))
        st.markdown("**背景材料**")
        st.write(question["material"]["text"])
        if question["material"]["data"]:
            st.json(question["material"]["data"])
        st.markdown("**任务要求**")
        st.write(question["instruction"])
        st.markdown("**输出字段与类型**")
        st.json(question["output_fields"])
        st.markdown("**评分要点**")
        for point in question["evaluation_points"]:
            st.write("- " + point)
        kind = "模拟材料" if question["source"]["kind"] == "synthetic" else "用户提供材料"
        st.caption(kind + "：" + question["source"]["reference"])
        with st.expander("查看原始题目 JSON"):
            st.code(text, language="json")
