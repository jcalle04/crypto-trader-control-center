from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from crypto_trader_bot.analytics.dashboard_queries import (
    read_mode_equity_curve,
    read_mode_metrics,
    read_open_positions,
    read_recent_copy_signals,
    read_recent_fills,
    read_recent_news,
    read_symbol_copy_scores,
    read_symbol_news_scores,
)

DB_PATH = Path("state/trading.db")

st.set_page_config(page_title="Crypto Trader Control Center", layout="wide")

st.markdown(
    """
    <style>
      @import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;600;700&display=swap');
      html, body, [class*="css"] { font-family: 'Space Grotesk', sans-serif; }
      .stApp {
        background: radial-gradient(1200px 700px at 15% 15%, #0f3c68 0%, #0b1728 45%, #050910 100%);
        color: #ecf4ff;
      }
      .title-chip {
        display: inline-block;
        padding: 6px 10px;
        border-radius: 999px;
        background: rgba(47, 189, 255, 0.18);
        border: 1px solid rgba(47, 189, 255, 0.36);
        font-size: 12px;
        letter-spacing: 0.06em;
        text-transform: uppercase;
      }
      .section-title {
        font-size: 1.05rem;
        font-weight: 700;
        margin: 8px 0 10px 0;
      }
      [data-testid="stMetric"] {
        background: linear-gradient(135deg, rgba(15, 39, 63, 0.92), rgba(8, 20, 34, 0.92));
        border: 1px solid rgba(122, 190, 255, 0.23);
        padding: 10px;
        border-radius: 12px;
      }
      @media (max-width: 768px) {
        h1 { font-size: 1.45rem !important; }
        .section-title { font-size: 0.95rem; }
        [data-testid="stMetricValue"] { font-size: 1rem !important; }
        [data-testid="stMetricLabel"] { font-size: 0.8rem !important; }
      }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown('<span class="title-chip">Live AB Test Dashboard</span>', unsafe_allow_html=True)
st.title("Crypto Trader Control Center")
st.caption("Modulo 1: Paper Hibrido vs Modulo 2: Copy-Only")

if not DB_PATH.exists():
    st.warning("No database found yet. Run `ctb paper-vs-copy --days 7` first.")
    st.stop()

refresh_seconds = st.sidebar.slider("Auto-refresh (seconds)", min_value=2, max_value=30, value=5)
layout_mode = st.sidebar.radio("Layout", ["Desktop", "Mobile"], horizontal=True)


def area_chart(df: pd.DataFrame, title: str, line_color: str) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=df["ts"],
            y=df["equity_usdt"],
            mode="lines",
            line=dict(color=line_color, width=3),
            fill="tozeroy",
            fillcolor="rgba(72, 169, 255, 0.2)",
            name="Equity",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=df["ts"],
            y=df["balance_usdt"],
            mode="lines",
            line=dict(color="#ff9f4a", width=2, dash="dot"),
            name="Balance",
        )
    )
    fig.update_layout(
        title=title,
        template="plotly_dark",
        height=320,
        margin=dict(l=8, r=8, t=40, b=8),
        legend=dict(orientation="h", y=1.08, x=0),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def compare_chart(df_1: pd.DataFrame, df_2: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=df_1["ts"],
            y=df_1["equity_usdt"],
            mode="lines",
            line=dict(color="#42b7ff", width=3),
            name="Modulo 1 (paper)",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=df_2["ts"],
            y=df_2["equity_usdt"],
            mode="lines",
            line=dict(color="#2dd4bf", width=3),
            name="Modulo 2 (copy_paper)",
        )
    )
    fig.update_layout(
        title="Equity Head-to-Head",
        template="plotly_dark",
        height=350,
        margin=dict(l=8, r=8, t=45, b=8),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
    )
    return fig


def metrics_grid(metrics: dict[str, float], compact: bool = False) -> None:
    if compact:
        r1c1, r1c2 = st.columns(2)
        r2c1, r2c2 = st.columns(2)
        r1c1.metric("Equity", f"{metrics['equity_usdt']:.2f}")
        r1c2.metric("Return", f"{metrics['return_pct']:.2f}%")
        r2c1.metric("PnL", f"{metrics['realized_pnl']:.2f}")
        r2c2.metric("Win Rate", f"{metrics['win_rate_pct']:.1f}%")
    else:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Equity", f"{metrics['equity_usdt']:.2f}")
        c2.metric("Return", f"{metrics['return_pct']:.2f}%")
        c3.metric("PnL", f"{metrics['realized_pnl']:.2f}")
        c4.metric("Win Rate", f"{metrics['win_rate_pct']:.1f}%")


def module_block(mode: str, title: str, line_color: str, compact: bool = False) -> None:
    metrics = read_mode_metrics(DB_PATH, mode=mode, initial_capital=100.0)
    curve = read_mode_equity_curve(DB_PATH, mode=mode, limit=1200)

    st.markdown(f'<div class="section-title">{title}</div>', unsafe_allow_html=True)
    metrics_grid(metrics, compact=compact)
    if curve.empty:
        st.info(f"Sin datos de {mode}")
    else:
        st.plotly_chart(area_chart(curve, f"{mode} equity", line_color), use_container_width=True)

    with st.expander(f"Ver operaciones y posiciones ({mode})", expanded=False):
        fills = read_recent_fills(DB_PATH, limit=160, mode=mode)
        st.dataframe(fills, use_container_width=True) if not fills.empty else st.info("Sin fills")
        pos = read_open_positions(DB_PATH, mode=mode)
        st.dataframe(pos, use_container_width=True) if not pos.empty else st.info("Sin posiciones")


if hasattr(st, "fragment"):

    @st.fragment(run_every=f"{refresh_seconds}s")
    def render() -> None:
        curve_1 = read_mode_equity_curve(DB_PATH, mode="paper", limit=1200)
        curve_2 = read_mode_equity_curve(DB_PATH, mode="copy_paper", limit=1200)

        if layout_mode == "Desktop":
            left, right = st.columns(2)
            with left:
                module_block("paper", "Modulo 1 · Hibrido", "#42b7ff", compact=False)
            with right:
                module_block("copy_paper", "Modulo 2 · Copy-Only", "#2dd4bf", compact=False)

            st.markdown('<div class="section-title">Comparativa Directa</div>', unsafe_allow_html=True)
            if not curve_1.empty and not curve_2.empty:
                st.plotly_chart(compare_chart(curve_1, curve_2), use_container_width=True)
            else:
                st.info("Necesitamos datos de ambos modulos para comparar.")

            tab_news, tab_copy = st.tabs(["Noticias", "Copy Signals"])
            with tab_news:
                st.dataframe(read_symbol_news_scores(DB_PATH, limit=20), use_container_width=True)
                st.dataframe(read_recent_news(DB_PATH, limit=120), use_container_width=True)
            with tab_copy:
                st.dataframe(read_symbol_copy_scores(DB_PATH, limit=20), use_container_width=True)
                st.dataframe(read_recent_copy_signals(DB_PATH, limit=140), use_container_width=True)

        else:
            module_block("paper", "Modulo 1 · Hibrido", "#42b7ff", compact=True)
            st.divider()
            module_block("copy_paper", "Modulo 2 · Copy-Only", "#2dd4bf", compact=True)
            st.divider()
            st.markdown('<div class="section-title">Comparativa Directa</div>', unsafe_allow_html=True)
            if not curve_1.empty and not curve_2.empty:
                st.plotly_chart(compare_chart(curve_1, curve_2), use_container_width=True)
            else:
                st.info("Necesitamos datos de ambos modulos para comparar.")

            with st.expander("Inteligencia de Mercado", expanded=False):
                st.subheader("News Score")
                st.dataframe(read_symbol_news_scores(DB_PATH, limit=20), use_container_width=True)
                st.subheader("Copy Score")
                st.dataframe(read_symbol_copy_scores(DB_PATH, limit=20), use_container_width=True)
                st.subheader("Ultimas Noticias")
                st.dataframe(read_recent_news(DB_PATH, limit=80), use_container_width=True)
                st.subheader("Ultimas Copy Signals")
                st.dataframe(read_recent_copy_signals(DB_PATH, limit=100), use_container_width=True)

    render()
else:
    st.info("Your Streamlit version does not support auto fragment refresh. Press R to refresh manually.")
