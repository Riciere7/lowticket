"""Tema visual tecnológico (Dark Cyber HUD) e componentes HTML/CSS para o Streamlit."""

from __future__ import annotations

import html
import streamlit as st

_CYBER_CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@400;500;600;700&family=JetBrains+Mono:wght@400;600&display=swap');

:root {
    --radar-bg: #070B14;
    --radar-surface: rgba(15, 23, 42, 0.78);
    --radar-border: rgba(0, 229, 255, 0.20);
    --radar-cyan: #00E5FF;
    --radar-emerald: #10B981;
    --radar-amber: #F59E0B;
    --radar-text: #E2E8F0;
    --radar-muted: #94A3B8;
}

/* Fundo tech com grade sutil e glow orbital */
.stApp {
    background-color: var(--radar-bg);
    background-image:
        radial-gradient(circle at 12% 10%, rgba(0, 229, 255, 0.09) 0%, transparent 38%),
        radial-gradient(circle at 88% 15%, rgba(16, 185, 129, 0.08) 0%, transparent 35%),
        linear-gradient(rgba(148, 163, 184, 0.03) 1px, transparent 1px),
        linear-gradient(90deg, rgba(148, 163, 184, 0.03) 1px, transparent 1px);
    background-size: 100% 100%, 100% 100%, 36px 36px, 36px 36px;
    font-family: 'Space Grotesk', system-ui, -apple-system, sans-serif;
}

/* Sidebar translúcida */
section[data-testid="stSidebar"] {
    background: linear-gradient(180deg, rgba(10, 16, 30, 0.96) 0%, rgba(7, 11, 20, 0.98) 100%);
    border-right: 1px solid rgba(0, 229, 255, 0.16);
}

/* Título principal com gradiente neon */
h1 {
    background: linear-gradient(90deg, #F8FAFC 0%, #00E5FF 55%, #10B981 100%);
    -webkit-background-clip: text;
    -webkit-text-fill-color: transparent;
    font-weight: 700 !important;
    letter-spacing: -0.02em;
    margin-bottom: 0.25rem !important;
}

h2, h3, h4, h5 {
    color: #F1F5F9 !important;
    letter-spacing: -0.01em;
}

/* Cards de Métricas estilo HUD */
div[data-testid="stMetric"] {
    background: linear-gradient(135deg, rgba(15, 23, 42, 0.88), rgba(15, 23, 42, 0.55));
    border: 1px solid var(--radar-border);
    border-left: 3px solid var(--radar-cyan);
    border-radius: 12px;
    padding: 0.85rem 1rem;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.35), inset 0 1px 0 rgba(255, 255, 255, 0.04);
    backdrop-filter: blur(8px);
}

div[data-testid="stMetricLabel"] {
    color: var(--radar-muted) !important;
    font-size: 0.78rem !important;
    text-transform: uppercase;
    letter-spacing: 0.06em;
}

div[data-testid="stMetricValue"] {
    font-family: 'JetBrains Mono', monospace;
    color: #F8FAFC !important;
    font-weight: 600 !important;
}

/* Containers com borda estilo Glass Card */
div[data-testid="stVerticalBlockBorderWrapper"] {
    background: var(--radar-surface);
    border: 1px solid var(--radar-border) !important;
    border-radius: 14px !important;
    box-shadow: 0 10px 30px rgba(0, 0, 0, 0.32), 0 0 18px rgba(0, 229, 255, 0.04);
    backdrop-filter: blur(10px);
    padding: 0.35rem;
}

/* Tabs como barra de comando */
button[data-baseweb="tab"] {
    background: rgba(15, 23, 42, 0.65) !important;
    border: 1px solid rgba(148, 163, 184, 0.16) !important;
    border-radius: 10px !important;
    padding: 0.55rem 1.15rem !important;
    margin-right: 0.45rem !important;
    color: #94A3B8 !important;
    font-weight: 600 !important;
    transition: all 0.18s ease;
}

button[data-baseweb="tab"][aria-selected="true"] {
    background: linear-gradient(135deg, rgba(0, 229, 255, 0.16), rgba(16, 185, 129, 0.14)) !important;
    border-color: rgba(0, 229, 255, 0.55) !important;
    color: #F8FAFC !important;
    box-shadow: 0 0 16px rgba(0, 229, 255, 0.16);
}

/* Botões Primários e Link Buttons */
button[kind="primary"] {
    background: linear-gradient(135deg, #00B8D9 0%, #00E5FF 50%, #10B981 100%) !important;
    color: #04101B !important;
    font-weight: 700 !important;
    border: none !important;
    border-radius: 10px !important;
    box-shadow: 0 0 18px rgba(0, 229, 255, 0.28);
    transition: transform 0.15s ease, box-shadow 0.15s ease;
}

button[kind="primary"]:hover {
    transform: translateY(-1px);
    box-shadow: 0 0 26px rgba(0, 229, 255, 0.48);
}

button[kind="secondary"], a[data-testid="stLinkButton"] {
    background: rgba(15, 23, 42, 0.85) !important;
    border: 1px solid rgba(0, 229, 255, 0.26) !important;
    border-radius: 10px !important;
    color: #E2E8F0 !important;
    transition: border-color 0.15s ease, box-shadow 0.15s ease;
}

button[kind="secondary"]:hover, a[data-testid="stLinkButton"]:hover {
    border-color: var(--radar-cyan) !important;
    box-shadow: 0 0 12px rgba(0, 229, 255, 0.2);
}

/* Inputs e DataFrame */
div[data-testid="stDataFrame"] {
    border: 1px solid rgba(0, 229, 255, 0.18);
    border-radius: 12px;
    overflow: hidden;
}

/* Badges e Status Pills */
.radar-hud-banner {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.75rem;
    padding: 0.75rem 1.1rem;
    margin: 0.35rem 0 1rem 0;
    background: linear-gradient(90deg, rgba(0, 229, 255, 0.08), rgba(15, 23, 42, 0.85), rgba(16, 185, 129, 0.08));
    border: 1px solid rgba(0, 229, 255, 0.25);
    border-radius: 12px;
}

.radar-pill {
    display: inline-flex;
    align-items: center;
    gap: 0.4rem;
    padding: 0.25rem 0.65rem;
    border-radius: 999px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.74rem;
    font-weight: 600;
    border: 1px solid rgba(148, 163, 184, 0.25);
    background: rgba(15, 23, 42, 0.85);
    color: #CBD5E1;
}

.radar-pill-ok {
    border-color: rgba(16, 185, 129, 0.45);
    color: #34D399;
    background: rgba(16, 185, 129, 0.10);
}

.radar-pill-warn {
    border-color: rgba(245, 158, 11, 0.45);
    color: #FBBF24;
    background: rgba(245, 158, 11, 0.10);
}

.radar-dot {
    width: 7px;
    height: 7px;
    border-radius: 50%;
    background: #10B981;
    box-shadow: 0 0 8px #10B981;
    display: inline-block;
}

.radar-score-badge {
    display: inline-block;
    padding: 0.2rem 0.65rem;
    border-radius: 8px;
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.82rem;
    font-weight: 600;
    background: rgba(0, 229, 255, 0.14);
    border: 1px solid rgba(0, 229, 255, 0.45);
    color: #67E8F9;
}

.radar-mono-code {
    font-family: 'JetBrains Mono', monospace;
    font-size: 0.78rem;
    color: #94A3B8;
}
</style>
"""


def inject_cyber_theme() -> None:
    """Injeta CSS tecnológico no app Streamlit."""
    st.markdown(_CYBER_CSS, unsafe_allow_html=True)


def render_hud_banner(*, countries_supported: int, stats: dict[str, int]) -> None:
    """Exibe barra de telemetria em tempo real abaixo do título."""
    st.markdown(
        f"""
        <div class="radar-hud-banner">
            <div>
                <span class="radar-pill radar-pill-ok"><span class="radar-dot"></span> SYSTEM ONLINE</span>
                <span class="radar-pill">MERCADOS: {countries_supported} PAÍSES</span>
                <span class="radar-pill">COLETADOS: {stats['total_ads']:,} ADS</span>
            </div>
            <div>
                <span class="radar-pill">ESCALADOS: {stats['scaled_ads']:,}</span>
                <span class="radar-pill">CHECKOUTS: {stats['spied_funnels']:,}</span>
                <span class="radar-pill">VÍDEOS IA: {stats['video_analyses']:,}</span>
                <span class="radar-pill">FAVORITAS: {stats['favorites']:,}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_sidebar_status_pill(label: str, ok: bool, ok_text: str = "ONLINE", fail_text: str = "PENDENTE") -> None:
    """Renderiza indicador tecnológico estilizado na sidebar."""
    cls = "radar-pill-ok" if ok else "radar-pill-warn"
    status_txt = ok_text if ok else fail_text
    st.markdown(
        f"""
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.45rem;">
            <span style="color:#CBD5E1;font-size:0.85rem;">{html.escape(label)}</span>
            <span class="radar-pill {cls}">{html.escape(status_txt)}</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
