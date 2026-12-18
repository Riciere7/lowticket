"""Aba 3: Monitoramento de páginas favoritadas e evolução temporal de anúncios ativos."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from collector import ApifyAdsCollector, ApifyAuthError, ApifyCollectorError, ApifyQuotaError
from core.constants import SUPPORTED_COUNTRIES
from database import RadarRepository


def render_monitoring_tab(repo: RadarRepository) -> None:
    """Renderiza gestão de páginas favoritadas, refresh via Apify e gráfico de evolução."""
    st.subheader("Monitoramento de Páginas Escalando")

    with st.expander("Adicionar Página ao Monitoramento", expanded=False):
        known_pages = repo.list_known_pages()
        if known_pages:
            selected_known = st.selectbox(
                "Escolher página já minerada",
                options=known_pages,
                format_func=lambda p: f"{p['page_name']} ({p['country']}) — {p['max_active_ads']} ads | ID: {p['page_id']}",
            )
            if st.button("Favoritar Página Selecionada", width="stretch"):
                repo.add_favorite_page(
                    page_id=selected_known["page_id"],
                    page_name=selected_known["page_name"],
                    country=selected_known["country"],
                    page_url=selected_known.get("page_url"),
                )
                st.success(f"Página '{selected_known['page_name']}' favoritada!")
                st.rerun()

        st.markdown("---")
        c1, c2, c3 = st.columns([2, 2, 1])
        manual_page_id = c1.text_input("Page ID (Meta)", placeholder="Ex: 1029384756")
        manual_page_name = c2.text_input("Nome da Página", placeholder="Ex: Ofertas Digitais")
        manual_country = c3.selectbox("País", options=list(SUPPORTED_COUNTRIES.keys()))
        if st.button("Adicionar Manualmente"):
            if manual_page_id.strip():
                repo.add_favorite_page(
                    page_id=manual_page_id.strip(),
                    page_name=manual_page_name.strip() or f"Página {manual_page_id.strip()}",
                    country=manual_country,
                )
                st.success("Página adicionada aos favoritos!")
                st.rerun()
            else:
                st.warning("Informe um Page ID válido.")

    favorites = repo.list_favorite_pages()
    if not favorites:
        st.info(
            "Nenhuma página favoritada ainda. Favorite uma página na aba **Ofertas Escaladas** "
            "ou adicione acima para acompanhar a evolução diária."
        )
        return

    fav_df = pd.DataFrame(
        [
            {
                "Page ID": f["page_id"],
                "Página": f["page_name"],
                "País": f["country"],
                "Última Contagem Ativa": f.get("latest_active_ads") if f.get("latest_active_ads") is not None else "—",
                "Último Snapshot": f.get("latest_snapshot_at") or "—",
            }
            for f in favorites
        ]
    )
    st.dataframe(fav_df, width="stretch", hide_index=True)

    selected_page_id = st.selectbox(
        "Selecione uma página favoritada para detalhar ou atualizar",
        options=[f["page_id"] for f in favorites],
        format_func=lambda pid: next(
            (f"{f['page_name']} ({f['country']}) — ID {pid}" for f in favorites if f["page_id"] == pid),
            pid,
        ),
    )
    selected_fav = next(f for f in favorites if f["page_id"] == selected_page_id)

    btn1, btn2, btn3 = st.columns(3)
    with btn1:
        if st.button("Atualizar Snapshot via Apify", type="primary", width="stretch"):
            collector = ApifyAdsCollector(repository=repo)
            with st.spinner(f"Buscando anúncios ativos da página {selected_fav['page_name']}..."):
                try:
                    info = collector.refresh_page_snapshot(
                        page_id=selected_fav["page_id"],
                        country=selected_fav["country"],
                        page_name=selected_fav["page_name"],
                    )
                    st.success(
                        f"Snapshot atualizado! **{info['active_ads_count']}** anúncios ativos detectados."
                    )
                    st.rerun()
                except (ApifyAuthError, ApifyQuotaError, ApifyCollectorError) as exc:
                    st.error(str(exc))

    with btn2:
        if st.button("Atualizar Todas Favoritas", width="stretch"):
            collector = ApifyAdsCollector(repository=repo)
            with st.spinner("Atualizando snapshots de todas as páginas favoritadas..."):
                try:
                    for fav in favorites:
                        collector.refresh_page_snapshot(
                            page_id=fav["page_id"],
                            country=fav["country"],
                            page_name=fav["page_name"],
                        )
                    st.success(f"{len(favorites)} páginas atualizadas!")
                    st.rerun()
                except (ApifyAuthError, ApifyQuotaError, ApifyCollectorError) as exc:
                    st.error(str(exc))

    with btn3:
        if st.button("Remover Favorito", width="stretch"):
            repo.remove_favorite_page(selected_page_id)
            st.rerun()

    snapshots = repo.get_page_snapshots(selected_page_id)
    st.markdown(f"#### Evolução de Anúncios Ativos — {selected_fav['page_name']}")
    if not snapshots:
        st.info("Ainda não há snapshots registrados para esta página. Clique em 'Atualizar Snapshot via Apify'.")
    else:
        chart_df = pd.DataFrame(snapshots)
        chart_df["Data"] = pd.to_datetime(chart_df["timestamp"])
        chart_df = chart_df.sort_values("Data").set_index("Data")
        st.line_chart(chart_df[["active_ads_count"]].rename(columns={"active_ads_count": "Anúncios Ativos"}))
