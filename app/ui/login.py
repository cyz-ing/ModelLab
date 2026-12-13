from __future__ import annotations

import pyodbc
import streamlit as st

from app.errors import ServiceError
from app.services import auth
from app.ui.common import show_error


def render():
    left, right = st.columns([1.15, 1], gap="large")
    with left:
        st.html('<div class="login-intro"><p class="brand" translate="no"><span class="brand-mark">M</span> ModelLab</p>'
                '<p class="eyebrow">模型评测 · 实验管理 · 历史追溯</p>'
                '<h1>每一次评测，<br>都有据可查。</h1>'
                '<p>从数学题库到结构化任务，从模拟评测到 Ollama 真实运行。<br>连接每一版题目、提示词与回答，让实验结论有迹可循。</p></div>')
        st.html('<div class="login-flow"><span>固定题目版本</span><span>对比模型与提示词</span>'
                '<span>保留运行与结果</span></div>')
        st.html('<div class="archive-preview"><span class="eyebrow">实验记录的完整生命周期</span>'
                '<h3>固定条件，留存证据。</h3><div class="archive-line">题目版本 <b>→</b> 评测配置 <b>→</b> 运行结果 <b>→</b> 评分历史</div>'
                '<p>版本留存 / 配置对比 / 原始回答追溯</p></div>')
        st.caption("模拟实验用于验证流程；真实实验记录以数据库实际保存内容为准。")
    with right:
        with st.container(border=True):
            st.header("登录工作台")
            st.caption("使用分配给你的账号访问实验。")
            with st.form("login"):
                username = st.text_input("账号", autocomplete="username", placeholder="例如 researcher_demo…", max_chars=80)
                password = st.text_input("密码", type="password", autocomplete="current-password")
                submitted = st.form_submit_button("登录", type="primary", use_container_width=True)
                if submitted:
                    if not username.strip() or not password:
                        st.error("请填写账号和密码。")
                    else:
                        try:
                            with st.spinner("正在验证账号…"):
                                user = auth.authenticate(username.strip(), password)
                            if user is None:
                                st.error("账号或密码不正确，请检查后重试。")
                            else:
                                st.session_state.clear()
                                st.session_state["user_id"] = user["user_id"]
                                st.rerun()
                        except (ServiceError, pyodbc.Error) as error:
                            show_error(error)
            with st.expander("演示账号"):
                st.markdown("- 管理员：`admin_demo`\n- 研究员：`researcher_demo`\n- 观察者：`observer_demo`")
                st.caption("演示密码均为 123456。E001 为模拟实验；Ollama 实验为真实模型运行，两者分别标注。")
