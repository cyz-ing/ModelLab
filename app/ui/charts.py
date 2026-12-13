"""展示层图表；仅使用服务层返回的数据，不查询数据库或调用模型。"""
import altair as alt
import pandas as pd
import streamlit as st


def bars(rows, category, value, title, unit="", color="#0D22E8", percent=False):
    st.subheader(title)
    data = pd.DataFrame(rows)
    if data.empty or value not in data or data[value].notna().sum() == 0:
        st.info("暂无可用于此指标的数据。")
        return
    data = data.loc[data[value].notna()].copy()
    data[value] = data[value].astype(float)
    scale = alt.Scale(domain=[0, 100]) if percent else alt.Scale(zero=True)
    chart = alt.Chart(data).mark_bar(color=color, cornerRadiusEnd=4, size=20).encode(
        y=alt.Y(category + ":N", title=None, sort=None, axis=alt.Axis(labelLimit=230)),
        x=alt.X(value + ":Q", title=title + ("（" + unit + "）" if unit else ""), scale=scale),
        tooltip=[alt.Tooltip(category + ":N", title="配置 / 分类"),
                 alt.Tooltip(value + ":Q", title=title + (" / " + unit if unit else ""), format=".2f")],
    ).properties(height=max(220, min(900, len(data) * 38)), padding={"left": 12, "right": 12, "top": 12, "bottom": 12}).configure_view(
        stroke=None
    ).configure_axis(labelFontSize=12, titleFontSize=13, gridColor="#E2E8F0",
                     labelColor="#334155", titleColor="#64748B").configure(background="#FFFFFF")
    st.altair_chart(chart, use_container_width=True)
