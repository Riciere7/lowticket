"""Aba 1: Mineração Multi-Região via Apify e reprocessamento de cache offline."""

from __future__ import annotations

import streamlit as st

from collector import (
    KEYWORD_PRESETS,
    ApifyAdsCollector,
    ApifyAuthError,
    ApifyCollectorError,
    ApifyQuotaError,
    get_presets_for_countries,
    ingest_cache_file,
)
from collector.presets import COUNTRY_DEFAULT_PRESET
from core.config import get_settings
from core.constants import SUPPORTED_COUNTRIES
from database import RadarRepository


def _build_country_keywords_map(
    *,
    countries: list[str],
    selected_presets: list[str],
    custom_keywords: list[str],
    match_language: bool,
) -> dict[str, list[str]]:
    """Mapeia palavras-chave por país evitando rodar termos em idioma incompatível."""
    if not match_language:
        combined = list(dict.fromkeys([*selected_presets, *custom_keywords]))
        return {c: combined for c in countries}

    mapping: dict[str, list[str]] = {}
    for country in countries:
        group = COUNTRY_DEFAULT_PRESET.get(country)
        group_kws = set(KEYWORD_PRESETS.get(group or "", []))
        matched_presets = [kw for kw in selected_presets if kw in group_kws]
        # Se o usuário selecionou manualmente presets de outro idioma sem nenhum do idioma do país,
        # mantém apenas os customizados + matched para economizar créditos.
        kws = list(dict.fromkeys([*matched_presets, *custom_keywords]))
        mapping[country] = kws
    return mapping


def render_mining_tab(repo: RadarRepository) -> None:
    """Renderiza controles de mineração na Meta Ad Library e cache local."""
    settings = get_settings()
    st.subheader("Mineração na Meta Ad Library (BR, Europa, LATAM & Tier-1)")

    col_left, col_right = st.columns([2, 1])
    with col_left:
        country_options = list(SUPPORTED_COUNTRIES.keys())
        selected_countries = st.multiselect(
            "Países / Regiões",
            options=country_options,
            default=["BR", "PT", "ES"],
            format_func=lambda code: f"{code} — {SUPPORTED_COUNTRIES[code]}",
        )

    with col_right:
        max_items = st.number_input(
            "Limite de itens por busca",
            min_value=5,
            max_value=500,
            value=int(settings.max_items_per_search),
            step=5,
            help="Controla o consumo de créditos no Apify por combinação País x Palavra-chave.",
        )

    st.markdown("#### Palavras-chave")
    preset_group = st.selectbox(
        "Carregar preset por idioma/região",
        options=["Automático pelos países selecionados"] + list(KEYWORD_PRESETS.keys()),
    )

    if preset_group == "Automático pelos países selecionados":
        suggested_keywords = get_presets_for_countries(selected_countries) or KEYWORD_PRESETS["PT-BR / PT"]
    else:
        suggested_keywords = KEYWORD_PRESETS[preset_group]

    all_preset_keywords = sorted({kw for kws in KEYWORD_PRESETS.values() for kw in kws})
    selected_presets = st.multiselect(
        "Presets selecionados",
        options=all_preset_keywords,
        default=[kw for kw in suggested_keywords if kw in all_preset_keywords],
    )

    match_language = st.checkbox(
        "Associar presets ao idioma de cada país (economiza créditos no Apify)",
        value=True,
        help="Quando marcado, termos PT-BR/PT rodam só em BR/PT, termos ES só em ES, etc. Termos customizados rodam em todos.",
    )

    custom_kw_raw = st.text_area(
        "Palavras-chave customizadas (uma por linha ou separadas por vírgula)",
        placeholder="ex: planner digital\nguía de alimentación\n€ 17",
        height=90,
    )
    custom_keywords = [
        item.strip()
        for line in custom_kw_raw.splitlines()
        for item in line.split(",")
        if item.strip()
    ]
    final_keywords = list(dict.fromkeys([*selected_presets, *custom_keywords]))
    country_kw_map = _build_country_keywords_map(
        countries=selected_countries,
        selected_presets=selected_presets,
        custom_keywords=custom_keywords,
        match_language=match_language,
    )
    total_searches = sum(len(kws) for kws in country_kw_map.values())

    st.caption(
        f"Total de buscas a executar no Apify: **{total_searches}** "
        f"(distribuídas em {len(selected_countries)} países)."
    )

    if st.button("Disparar Coleta no Apify", type="primary", width="stretch"):
        if not selected_countries:
            st.warning("Selecione ao menos um país.")
        elif total_searches == 0:
            st.warning("Selecione ou informe ao menos uma palavra-chave compatível com os países escolhidos.")
        else:
            collector = ApifyAdsCollector(repository=repo)
            with st.spinner(f"Minerando anúncios ativos ({total_searches} buscas) na Meta Ad Library via Apify..."):
                try:
                    summary = collector.mine_keywords(
                        countries=selected_countries,
                        keywords=final_keywords,
                        max_items_per_search=int(max_items),
                        country_keywords_map=country_kw_map,
                    )
                    st.success(
                        f"Coleta concluída! **{summary['total_ads']}** anúncios ingeridos e pontuados."
                    )
                    if summary["cache_files"]:
                        st.caption(f"Arquivos salvos em cache: {len(summary['cache_files'])}")
                    if summary["errors"]:
                        with st.expander("Avisos/erros parciais"):
                            for err in summary["errors"]:
                                st.error(err)
                except ApifyAuthError as exc:
                    st.error(f"Erro de autenticação Apify: {exc}")
                except ApifyQuotaError as exc:
                    st.error(f"Créditos/cota Apify atingidos: {exc}")
                except ApifyCollectorError as exc:
                    st.error(f"Erro na coleta Apify: {exc}")

    st.divider()
    st.markdown("#### Recuperação & Cache Local (Zero Créditos)")
    col_rec, col_cache = st.columns(2)

    with col_rec:
        st.caption("Puxa datasets de execuções já concluídas na sua conta Apify sem gastar novos créditos.")
        if st.button("Recuperar Runs Recentes do Apify", width="stretch"):
            collector_sync = ApifyAdsCollector(repository=repo)
            with st.spinner("Baixando datasets de runs já finalizadas no Apify..."):
                try:
                    sync_res = collector_sync.sync_recent_runs(limit=60)
                    st.success(
                        f"Recuperados **{sync_res['recovered_ads']}** anúncios de "
                        f"**{sync_res['recovered_runs']}** runs "
                        f"({sync_res['skipped_runs']} já estavam em cache)."
                    )
                except Exception as exc:
                    st.error(f"Falha ao recuperar runs do Apify: {exc}")

    with col_cache:
        collector_cache = ApifyAdsCollector(repository=repo)
        cache_files = collector_cache.list_cache_files()

        if not cache_files:
            st.info("Nenhum arquivo JSON salvo em `cache/apify/` ainda.")
        else:
            selected_cache = st.selectbox(
                "Reprocessar arquivo local de cache (parser + score)",
                options=cache_files,
                format_func=lambda p: p.name,
            )
            if st.button("Reprocessar Cache Selecionado", width="stretch"):
                try:
                    records = ingest_cache_file(selected_cache, repository=repo)
                    st.success(f"{len(records)} anúncios reprocessados de `{selected_cache.name}`.")
                except Exception as exc:
                    st.error(f"Falha ao reprocessar cache: {exc}")
