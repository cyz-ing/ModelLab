from __future__ import annotations

from pathlib import Path

import pyodbc
import streamlit as st

from app.errors import ServiceError
from app.services import auth
from app.ui import catalog, experiments, login
from app.ui.common import ROLES, initialize_selection, show_error


st.set_page_config(page_title="ModelLab · 模型评测工作台", page_icon=":material/science:", layout="wide")
st.html("<style>" + (Path(__file__).parent / "app/ui/style.css").read_text(encoding="utf-8") + "</style>")
st.html('<a class="skip-link" href="#main-content">跳到主要内容</a><div id="main-content" tabindex="-1"></div>')


def main():
    if "user_id" not in st.session_state:
        login.render()
        return
    try:
        user = auth.get_user(st.session_state["user_id"])
    except ServiceError as error:
        st.session_state.clear()
        st.query_params.clear()
        show_error(error)
        login.render()
        return

    pages = {"overview": "实验总览", "workbench": "实验工作台", "trace": "结果追溯"}
    if user["role"] != "observer":
        pages = {"overview": "实验总览", "datasets": "题库与版本", "models": "模型与提示词",
                 "workbench": "实验工作台", "trace": "结果追溯"}
    requested = st.query_params.get("page", "overview")
    if requested not in pages:
        requested = "overview"
        st.query_params["page"] = requested

    with st.sidebar:
        st.html('<p class="brand" translate="no"><span class="brand-mark">M</span> ModelLab</p>')
        st.caption("模型评测与实验管理")
        initialize_selection("navigation", list(pages), requested)
        page = st.radio("工作区", list(pages),
                        format_func=lambda name: pages[name], key="navigation")
        st.divider()
        st.write(user["display_name"])
        st.caption(ROLES[user["role"]])
        if st.button("退出登录", use_container_width=True):
            st.session_state.clear()
            st.query_params.clear()
            st.rerun()
        st.caption("表单填写后请先保存，再切换页面。")
    st.query_params["page"] = page
    if "notice" in st.session_state:
        st.success(st.session_state.pop("notice"))
    renderers = {"overview": experiments.overview, "datasets": catalog.datasets,
                 "models": catalog.models, "workbench": experiments.workbench, "trace": experiments.trace}
    try:
        renderers[page](user)
    except (ServiceError, pyodbc.Error) as error:
        show_error(error)


try:
    main()
except pyodbc.Error as error:
    show_error(error)
