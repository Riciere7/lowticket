"""Aba 2: Ofertas Escaladas, filtros avançados, painel detalhado e espionagem em lote."""

from __future__ import annotations

import json
from typing import Any

import pandas as pd
import streamlit as st

from analyzer import CopyAnalyzer
from core.config import get_settings
from core.constants import SUPPORTED_COUNTRIES
from database import RadarRepository
from funnel_spy import FunnelSpy
from video_analyzer import VideoAnalyzer


def _format_currency(val: float | None, currency: str | None) -> str:
    if val is None:
        return "—"
    cur = currency or ""
    return f"{cur} {val:,.2f}".strip()


def _render_funnel_card(ad: dict[str, Any], repo: RadarRepository) -> None:
    st.markdown("##### Funil & Order Bumps")
    status = ad.get("funnel_status")

    if status == "success":
        c1, c2, c3 = st.columns(3)
        c1.metric("Plataforma", ad.get("checkout_platform") or "—")
        c2.metric("Ticket Principal", _format_currency(ad.get("main_price"), ad.get("currency")))
        c3.metric(
            "Ticket Potencial Total",
            _format_currency(ad.get("total_ticket_potential"), ad.get("currency")),
        )
        st.write(f"**Produto Principal:** {ad.get('main_product_name') or '—'}")

        bumps_raw = ad.get("order_bumps_json")
        bumps: list[dict[str, Any]] = []
        if bumps_raw:
            try:
                bumps = json.loads(bumps_raw)
            except json.JSONDecodeError:
                bumps = []

        if bumps:
            st.markdown("**Order Bumps Detectados:**")
            for idx, bump in enumerate(bumps, start=1):
                price_str = _format_currency(bump.get("price"), ad.get("currency"))
                desc = bump.get("description") or ""
                st.markdown(f"- **{idx}. {bump.get('name')}** ({price_str}) — {desc}")
        else:
            st.caption("Nenhum order bump detectado neste checkout.")
    elif status == "no_checkout_found":
        st.warning(ad.get("funnel_error") or "Nenhum gateway conhecido encontrado na página.")
    elif status == "failed":
        st.error(f"Falha na última espionagem: {ad.get('funnel_error') or 'Erro desconhecido'}")
    else:
        st.info("Checkout ainda não espionado para esta oferta.")

    btn_label = "Re-espionar Checkout" if status else "Espionar Checkout"
    if st.button(btn_label, key=f"spy_btn_{ad['ad_archive_id']}", width="stretch"):
        with st.spinner("Abrindo página de vendas (bypass VSL) e extraindo checkout..."):
            res = FunnelSpy(repository=repo).spy_offer_sync(ad["ad_archive_id"])
            if res.status == "success":
                st.success(f"Checkout extraído: {res.checkout_platform} — {res.main_product_name}")
            elif res.status == "no_checkout_found":
                st.warning(res.error_message or "Checkout não encontrado.")
            else:
                st.error(res.error_message or "Falha ao espionar checkout.")
            st.rerun()


def _render_video_card(ad: dict[str, Any], repo: RadarRepository) -> None:
    st.markdown("##### Análise de Vídeo & Gancho")
    media_type = ad.get("media_type")
    media_url = ad.get("media_url")
    status = ad.get("video_status")

    if status == "success":
        c1, c2 = st.columns(2)
        c1.write(f"**Idioma Original:** {ad.get('original_language') or '—'}")
        c2.write(f"**Formato Criativo:** {ad.get('creative_format') or '—'}")

        st.success(f"**Gancho (0–3s):** {ad.get('hook_0_3s') or '—'}")

        script_raw = ad.get("script_structure_json")
        if script_raw:
            try:
                script = json.loads(script_raw)
                with st.expander("Estrutura do Roteiro", expanded=True):
                    st.write(f"**Problema / Agitação:** {script.get('problem_agitation') or '—'}")
                    st.write(f"**Mecanismo Único:** {script.get('unique_mechanism') or '—'}")
                    st.write(f"**Oferta & Preço:** {script.get('offer_and_price') or '—'}")
                    st.write(f"**CTA:** {script.get('cta') or '—'}")
            except json.JSONDecodeError:
                pass

        if ad.get("adaptation_ideas_br"):
            st.markdown("**Ideias de Adaptação (BR / Cross-border):**")
            st.markdown(ad["adaptation_ideas_br"])

        t_col1, t_col2 = st.columns(2)
        with t_col1:
            st.text_area(
                "Transcrição Original",
                value=ad.get("full_transcript") or "",
                height=160,
                disabled=True,
                key=f"orig_tr_{ad['ad_archive_id']}",
            )
        with t_col2:
            st.text_area(
                "Transcrição em Português (PT-BR)",
                value=ad.get("translated_transcript_pt") or "",
                height=160,
                disabled=True,
                key=f"pt_tr_{ad['ad_archive_id']}",
            )
    elif status == "failed":
        st.error(f"Falha na análise de vídeo: {ad.get('video_error') or 'Erro desconhecido'}")
    elif media_type != "video" and not media_url:
        st.caption("Este criativo não foi identificado como vídeo com media_url.")
    else:
        st.info("Criativo em vídeo ainda não transcrito/analisado.")

    if media_url and (media_type == "video" or ".mp4" in str(media_url).lower()):
        btn_label = "Re-analisar Vídeo" if status else "Transcrever e Analisar Vídeo"
        if st.button(btn_label, key=f"vid_btn_{ad['ad_archive_id']}", width="stretch"):
            with st.spinner("Baixando vídeo, extraindo áudio via FFmpeg e analisando no Gemini..."):
                res = VideoAnalyzer(repository=repo).analyze_ad(ad["ad_archive_id"])
                if res.status == "success":
                    st.success("Vídeo transcrito e analisado com sucesso!")
                else:
                    st.error(res.error_message or "Falha ao analisar vídeo.")
                st.rerun()


def _render_copy_card(ad: dict[str, Any], repo: RadarRepository) -> None:
    st.markdown("##### Análise de Copy")
    status = ad.get("copy_status")

    if status == "success":
        st.write(f"**Nicho / Subnicho:** {ad.get('niche') or '—'} / {ad.get('subniche') or '—'}")
        st.write(f"**Dor Principal:** {ad.get('main_pain') or '—'}")
        st.write(f"**Promessa & Mecanismo:** {ad.get('promise_and_mechanism') or '—'}")
        st.info(f"**Hook da Copy:** {ad.get('hook') or '—'}")
    elif status == "failed":
        st.error("Última análise de copy falhou.")
    else:
        st.info("Copy ainda não analisada pela IA.")

    btn_label = "Re-analisar Copy" if status else "Analisar Copy com IA"
    if st.button(btn_label, key=f"copy_btn_{ad['ad_archive_id']}", width="stretch"):
        with st.spinner("Dissecando copy no Gemini..."):
            res = CopyAnalyzer(repository=repo).analyze_ad(ad["ad_archive_id"])
            if res.status == "success":
                st.success("Análise de copy concluída!")
            else:
                st.error(res.error_message or "Falha ao analisar copy.")
            st.rerun()


def render_offers_tab(repo: RadarRepository) -> None:
    """Renderiza filtros, tabela de ofertas escaladas e painel de inspeção detalhada."""
    settings = get_settings()
    st.subheader("Ofertas Escaladas")

    platforms = ["Todas"] + repo.list_checkout_platforms()
    f1, f2, f3, f4 = st.columns(4)
    with f1:
        filter_countries = st.multiselect(
            "País / Região",
            options=list(SUPPORTED_COUNTRIES.keys()),
            default=[],
            placeholder="Todos",
        )
    with f2:
        filter_keyword = st.text_input("Palavra-chave (copy/página)", placeholder="Ex: pack, guia, R$ 19")
    with f3:
        filter_min_score = st.number_input("Score mínimo", min_value=0, max_value=200, value=0, step=5)
    with f4:
        filter_min_days = st.number_input("Dias no ar (mín.)", min_value=0, max_value=365, value=0, step=1)

    f5, f6, f7 = st.columns(3)
    with f5:
        filter_min_eu_reach = st.number_input("Alcance UE mínimo", min_value=0, value=0, step=5000)
    with f6:
        filter_platform = st.selectbox("Plataforma de Checkout", options=platforms)
    with f7:
        filter_niche = st.text_input("Nicho (analisado)", placeholder="Ex: Educação, Saúde")

    offers = repo.query_offers(
        countries=filter_countries or None,
        keyword=filter_keyword or None,
        min_score=int(filter_min_score),
        min_days_active=int(filter_min_days),
        min_eu_reach=int(filter_min_eu_reach),
        checkout_platform=None if filter_platform == "Todas" else filter_platform,
        niche=filter_niche or None,
    )

    if not offers:
        st.info("Nenhuma oferta encontrada com os filtros atuais. Rode uma coleta na aba Mineração ou ajuste os filtros.")
        return

    pending_spy_ids = [
        o["ad_archive_id"]
        for o in offers
        if o.get("funnel_status") != "success" and (o.get("link_url") or "").strip()
    ]

    top_bar_left, top_bar_right = st.columns([3, 1])
    with top_bar_left:
        st.caption(
            f"**{len(offers)}** ofertas encontradas | "
            f"**{len(pending_spy_ids)}** pendentes de espionagem de checkout "
            f"(Score padrão spy ≥ {settings.min_score_for_spy})."
        )
    with top_bar_right:
        if st.button(
            f"Espionar Checkouts Pendentes ({len(pending_spy_ids)})",
            type="primary",
            disabled=len(pending_spy_ids) == 0,
            width="stretch",
        ):
            with st.spinner(f"Espionando até {len(pending_spy_ids)} checkouts (máx. 3 simultâneos)..."):
                results = FunnelSpy(repository=repo).spy_batch_sync(pending_spy_ids)
                ok_count = sum(1 for r in results if r.status == "success")
                st.success(f"Lote concluído: {ok_count}/{len(results)} checkouts extraídos com sucesso.")
                st.rerun()

    df = pd.DataFrame(
        [
            {
                "ID": o["ad_archive_id"],
                "Score": o["score"],
                "País": o["country"],
                "Página": o["page_name"],
                "Dias": o["days_active"],
                "Ads Ativos": o["active_ads_count"],
                "Alcance UE": o["eu_total_reach"] or 0,
                "Mídia": o["media_type"],
                "Checkout": o.get("checkout_platform") or o.get("funnel_status") or "Pendente",
                "Ticket Potencial": o.get("total_ticket_potential"),
                "Nicho": o.get("niche") or "—",
            }
            for o in offers
        ]
    )
    st.dataframe(
        df,
        width="stretch",
        hide_index=True,
        column_config={
            "Score": st.column_config.ProgressColumn(
                "Score",
                help="Score de validação de escala",
                format="%d pts",
                min_value=0,
                max_value=120,
            ),
            "Alcance UE": st.column_config.NumberColumn("Alcance UE", format="%d"),
            "Ticket Potencial": st.column_config.NumberColumn("Ticket Potencial", format="%.2f"),
        },
    )

    selected_id = st.selectbox(
        "Selecione uma oferta para dissecar",
        options=[o["ad_archive_id"] for o in offers],
        format_func=lambda aid: next(
            (
                f"[Score {o['score']}] {o['country']} | {o['page_name']} ({o['days_active']}d) — {aid}"
                for o in offers
                if o["ad_archive_id"] == aid
            ),
            aid,
        ),
    )

    ad = repo.get_ad(selected_id)
    if not ad:
        return

    st.divider()
    header_col, fav_col = st.columns([4, 1])
    with header_col:
        st.markdown(f"### {ad['page_name']} — `{ad['country']}` | Score **{ad['score']}**")
    with fav_col:
        fav_ids = {f["page_id"] for f in repo.list_favorite_pages()}
        is_fav = ad["page_id"] in fav_ids
        if is_fav:
            if st.button("Remover dos Favoritos", width="stretch"):
                repo.remove_favorite_page(ad["page_id"])
                st.rerun()
        else:
            if st.button("Favoritar Página", width="stretch"):
                repo.add_favorite_page(
                    page_id=ad["page_id"],
                    page_name=ad["page_name"],
                    country=ad["country"],
                    page_url=ad.get("page_url"),
                )
                st.success("Página adicionada ao Monitoramento!")
                st.rerun()

    # Botões de acesso rápido
    link_cols = st.columns(3)
    with link_cols[0]:
        if ad.get("ad_library_url"):
            st.link_button("Abrir na Meta Ad Library", ad["ad_library_url"], width="stretch")
    with link_cols[1]:
        sales_url = ad.get("sales_page_url") or ad.get("link_url")
        if sales_url:
            st.link_button("Abrir Página de Vendas", sales_url, width="stretch")
    with link_cols[2]:
        if ad.get("checkout_url"):
            st.link_button("Abrir Checkout", ad["checkout_url"], width="stretch")
        else:
            st.button("Checkout ainda não localizado", disabled=True, width="stretch")

    # Resumo da copy e métricas
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Dias Ativos", ad["days_active"])
    m2.metric("Anúncios Ativos (Página)", ad["active_ads_count"])
    m3.metric("Alcance UE", f"{ad['eu_total_reach']:,}" if ad.get("eu_total_reach") else "—")
    m4.metric("Tipo de Criativo", ad.get("media_type", "unknown").upper())

    if ad.get("body_text"):
        with st.expander("Copy Original do Anúncio", expanded=False):
            st.write(ad["body_text"])

    if ad.get("score_breakdown_json"):
        try:
            bd = json.loads(ad["score_breakdown_json"])
            st.caption(
                f"Detalhamento do Score: Longevidade (+{bd.get('longevity_points', 0)}) | "
                f"+20 Ads (+{bd.get('active_ads_points', 0)}) | "
                f"Crescimento Snapshot (+{bd.get('snapshot_growth_points', 0)}) | "
                f"Preço Low Ticket (+{bd.get('low_ticket_anchor_points', 0)}) | "
                f"Domínio Checkout (+{bd.get('checkout_domain_points', 0)}) | "
                f"Alcance UE (+{bd.get('eu_reach_points', 0)})"
            )
        except json.JSONDecodeError:
            pass

    card_left, card_right = st.columns(2)
    with card_left:
        with st.container(border=True):
            _render_funnel_card(ad, repo)
        with st.container(border=True):
            _render_copy_card(ad, repo)

    with card_right:
        with st.container(border=True):
            _render_video_card(ad, repo)
