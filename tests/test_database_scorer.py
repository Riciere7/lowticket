"""Testes da Fase 1: schema SQLite, repositório e motor de score."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from database import (
    AdRecord,
    CopyAnalysisResult,
    FunnelDetailsResult,
    OrderBumpItem,
    RadarRepository,
    ScriptStructure,
    VideoAnalysisResult,
    calculate_offer_score,
    has_known_checkout_domain,
    has_low_ticket_price_anchor,
    init_db,
)


def test_init_db_creates_all_tables(tmp_path: Path) -> None:
    db_file = tmp_path / "test_radar.db"
    init_db(db_file)

    conn = sqlite3.connect(db_file)
    tables = {
        row[0]
        for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    }
    conn.close()

    expected = {
        "ads",
        "page_snapshots",
        "favorite_pages",
        "copy_analyses",
        "funnel_details",
        "video_analyses",
    }
    assert expected.issubset(tables)


def test_low_ticket_price_anchors_and_domains() -> None:
    assert has_low_ticket_price_anchor("Aproveite por apenas R$ 19,90 hoje!")
    assert has_low_ticket_price_anchor("Oferta de R$97")
    assert not has_low_ticket_price_anchor("Mentoria premium por R$ 497")

    assert has_low_ticket_price_anchor("Solo hoy 9€ acceso inmediato")
    assert has_low_ticket_price_anchor("Get the bundle for £27.50")
    assert has_low_ticket_price_anchor("Instant access for only $17 today")
    assert has_low_ticket_price_anchor("Aproveite por R$ 80")
    assert not has_low_ticket_price_anchor("Full course € 199")
    assert not has_low_ticket_price_anchor("Premium program $297")

    assert has_known_checkout_domain("https://pay.kiwify.com.br/abc123")
    assert has_known_checkout_domain("https://checkout.systeme.io/offer")
    assert not has_known_checkout_domain("https://meusite.com.br/artigo")


def test_calculate_offer_score_all_rules() -> None:
    # Oferta básica sem sinais
    base = calculate_offer_score(days_active=3, active_ads_count=2)
    assert base.total == 0

    # Longevidade escalonada
    assert calculate_offer_score(days_active=8, active_ads_count=1).longevity_points == 15
    assert calculate_offer_score(days_active=16, active_ads_count=1).longevity_points == 25
    assert calculate_offer_score(days_active=35, active_ads_count=1).longevity_points == 40

    # Oferta completa escalada
    full = calculate_offer_score(
        days_active=31,
        active_ads_count=25,
        body_text="Acesso imediato por apenas R$ 27,00!",
        link_url="https://pay.cakto.com.br/xyz",
        eu_total_reach=60_000,
        snapshot_delta=5,
    )
    assert full.longevity_points == 40
    assert full.active_ads_points == 20
    assert full.snapshot_growth_points == 15
    assert full.low_ticket_anchor_points == 15
    assert full.checkout_domain_points == 10
    assert full.eu_reach_points == 20
    assert full.total == 120


def test_repository_flow_snapshots_and_queries(tmp_path: Path) -> None:
    db_file = tmp_path / "radar_flow.db"
    init_db(db_file)
    repo = RadarRepository(db_file)

    # Snapshot dia anterior com 10 anúncios
    repo.record_page_snapshot(
        page_id="page_1",
        page_name="Ofertas Digitais",
        country="BR",
        active_ads_count=10,
        timestamp="2026-12-10T10:00:00Z",
    )

    ad = AdRecord(
        ad_archive_id="ad_1001",
        page_id="page_1",
        page_name="Ofertas Digitais",
        page_url="https://facebook.com/page_1",
        country="BR",
        start_date="2026-11-20",
        days_active=21,
        body_text="Pack de atividades por apenas R$ 19,90!",
        link_url="https://lp.ofertas.com/pack",
        media_type="video",
        media_url="https://cdn.example.com/video.mp4",
        active_ads_count=24,
        eu_total_reach=15000,
        search_keyword="pack de atividades",
    )
    score = repo.upsert_ad(ad, record_snapshot=True)
    # 25 (days >15) + 20 (>20 ads) + 15 (snapshot delta 24-10) + 15 (R$ 19,90) + 10 (eu >= 10k) = 85
    assert score == 85

    # Salvar análises relacionadas
    repo.save_copy_analysis(
        CopyAnalysisResult(
            ad_archive_id="ad_1001",
            niche="Educação Infantil",
            subniche="Atividades Pedagógicas",
            main_pain="Falta de tempo dos pais",
            promise_and_mechanism="Pack pronto para imprimir em 5 minutos",
            hook="Seu filho passa tempo demais no celular?",
        )
    )
    repo.save_funnel_details(
        FunnelDetailsResult(
            ad_archive_id="ad_1001",
            sales_page_url="https://lp.ofertas.com/pack",
            checkout_url="https://pay.kiwify.com.br/123",
            checkout_platform="Kiwify",
            main_product_name="Pack Atividades Kids",
            main_price=19.90,
            currency="BRL",
            order_bumps=[OrderBumpItem(name="Caderno Caligrafia", price=9.90, description="Extra")],
            total_ticket_potential=29.80,
        )
    )
    repo.save_video_analysis(
        VideoAnalysisResult(
            ad_archive_id="ad_1001",
            original_language="pt",
            full_transcript="Oi mãe...",
            translated_transcript_pt="Oi mãe...",
            hook_0_3s="Você sabia que...",
            script_structure=ScriptStructure(
                problem_agitation="Excesso de telas",
                unique_mechanism="Método lúdico imprimível",
                offer_and_price="Apenas R$ 19,90",
                cta="Clique em saiba mais",
            ),
            creative_format="UGC",
            adaptation_ideas_br=["Testar gancho com caderno físico na mão"],
        )
    )

    # Favoritos e consulta filtrada
    repo.add_favorite_page(page_id="page_1", page_name="Ofertas Digitais", country="BR")
    favs = repo.list_favorite_pages()
    assert len(favs) == 1
    assert favs[0]["latest_active_ads"] == 24

    offers = repo.query_offers(
        countries=["BR"],
        min_score=80,
        checkout_platform="Kiwify",
        niche="Educação",
    )
    assert len(offers) == 1
    assert offers[0]["ad_archive_id"] == "ad_1001"
    assert offers[0]["total_ticket_potential"] == 29.80
