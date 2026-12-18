"""Ponto de entrada do Dashboard Streamlit do LowTicket Radar."""

from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import streamlit as st

from core.config import get_settings
from core.constants import SUPPORTED_COUNTRIES
from dashboard.tabs.mining_tab import render_mining_tab
from dashboard.tabs.monitoring_tab import render_monitoring_tab
from dashboard.tabs.offers_tab import render_offers_tab
from dashboard.theme import (
    inject_cyber_theme,
    render_hud_banner,
    render_sidebar_status_pill,
)
from database import RadarRepository, init_db


def main() -> None:
    st.set_page_config(
        page_title="LowTicket Radar — Command Center",
        page_icon="📡",
        layout="wide",
    )

    inject_cyber_theme()
    init_db()
    repo = RadarRepository()
    settings = get_settings()
    stats = repo.get_dashboard_stats(min_scaled_score=settings.min_score_for_spy)

    st.title("LowTicket Radar — Command Center")
    render_hud_banner(countries_supported=len(SUPPORTED_COUNTRIES), stats=stats)

    with st.sidebar:
        st.markdown("### ⚡ Radar Telemetry")
        apify_ok = bool(settings.apify_api_token and settings.apify_api_token != "your_apify_token_here")
        gemini_ok = bool(settings.gemini_api_key and settings.gemini_api_key != "your_gemini_api_key_here")
        render_sidebar_status_pill("Apify Scraper", apify_ok)
        render_sidebar_status_pill("Gemini Flash IA", gemini_ok)

        st.divider()
        st.markdown("### ⚙️ Engine Config")
        st.caption(f"**Modelo IA:** `{settings.gemini_model}`")
        st.caption(f"**Actor Apify:** `{settings.apify_actor_id}`")
        st.caption(f"**Score mín. Spy:** `{settings.min_score_for_spy}`")
        st.caption(f"**Score mín. Vídeo:** `{settings.min_score_for_video}`")
        st.caption(f"**Concorrência Spy:** `{settings.funnel_spy_concurrency}x`")

    tab_mining, tab_offers, tab_monitoring = st.tabs(
        ["🛰️ 1. Mineração", "🎯 2. Ofertas Escaladas", "📈 3. Monitoramento de Páginas"]
    )

    with tab_mining:
        render_mining_tab(repo)

    with tab_offers:
        render_offers_tab(repo)

    with tab_monitoring:
        render_monitoring_tab(repo)


if __name__ == "__main__":
    main()
