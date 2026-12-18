"""Testes da Fase 2: presets, URL builder, parser Apify e cache offline."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock
from urllib.parse import parse_qs, urlparse

import pytest

from collector import (
    ApifyAdsCollector,
    ApifyAuthError,
    build_keyword_search_url,
    build_page_ads_url,
    get_presets_for_countries,
    ingest_cache_file,
    parse_apify_items,
    validate_countries,
)
from database import RadarRepository, init_db


def test_presets_and_country_validation() -> None:
    valid = validate_countries(["br", "es", "BR", "fr", "us", "mx", "ch"])
    assert valid == ["BR", "ES", "FR", "US", "MX", "CH"]

    with pytest.raises(ValueError):
        validate_countries(["XX"])

    presets = get_presets_for_countries(["BR", "ES", "US", "DE", "MX"])
    assert "por apenas 19,90" in presets
    assert "solo hoy" in presets
    assert "only $17" in presets
    assert "nur 19€" in presets
    assert "por solo $9" in presets


def test_url_builder_filters() -> None:
    url = build_keyword_search_url(country="br", keyword="pack de atividades")
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    assert qs["active_status"] == ["active"]
    assert qs["ad_type"] == ["all"]
    assert qs["country"] == ["BR"]
    assert qs["q"] == ["pack de atividades"]

    page_url = build_page_ads_url(page_id="123456", country="ES")
    page_qs = parse_qs(urlparse(page_url).query)
    assert page_qs["view_all_page_id"] == ["123456"]
    assert page_qs["country"] == ["ES"]


def test_parse_apify_items_nested_and_flat() -> None:
    raw_items = [
        {
            "ad_archive_id": "999001",
            "page_id": "page_eu_1",
            "page_name": "Guia Digital ES",
            "country": "ES",
            "start_date": "2026-11-15",
            "collation_count": 25,
            "eu_total_reach": 42000,
            "snapshot": {
                "page_profile_uri": "https://facebook.com/guiadigital",
                "body": {"text": "Solo hoy por solo 9€ acceso inmediato!"},
                "link_url": "https://pay.hotmart.com/X123",
                "videos": [{"video_hd_url": "https://video.fbcdn.net/v1.mp4"}],
            },
        },
        {
            "adArchiveID": "999002",
            "pageID": "page_br_1",
            "pageName": "Kits Criativos",
            "startDate": 1796083200,  # 2026-12-01 UTC
            "ad_creative_bodies": ["Pack de atividades por apenas R$ 19,90"],
            "link_url": "https://pay.kiwify.com.br/abc",
            "images": [{"original_image_url": "https://img.fbcdn.net/i1.jpg"}],
        },
    ]

    records = parse_apify_items(
        raw_items,
        default_country="BR",
        search_keyword="teste",
        reference_date=date(2026, 12, 11),
    )
    assert len(records) == 2

    eu_ad = records[0]
    assert eu_ad.ad_archive_id == "999001"
    assert eu_ad.country == "ES"
    assert eu_ad.days_active == 26
    assert eu_ad.active_ads_count == 25
    assert eu_ad.eu_total_reach == 42000
    assert eu_ad.media_type == "video"
    assert eu_ad.media_url == "https://video.fbcdn.net/v1.mp4"
    assert eu_ad.link_url == "https://pay.hotmart.com/X123"

    br_ad = records[1]
    assert br_ad.ad_archive_id == "999002"
    assert br_ad.country == "BR"
    assert br_ad.media_type == "image"
    assert br_ad.media_url == "https://img.fbcdn.net/i1.jpg"


def test_ingest_cache_file_offline(tmp_path: Path) -> None:
    db_file = tmp_path / "offline.db"
    init_db(db_file)
    repo = RadarRepository(db_file)

    cache_file = tmp_path / "20261211_ES_solo_hoy.json"
    cache_payload = {
        "meta": {"country": "ES", "keyword": "solo hoy"},
        "items": [
            {
                "ad_archive_id": "es_500",
                "page_id": "p_es",
                "page_name": "Plantillas Pro",
                "start_date": "2026-11-01",
                "collation_count": 30,
                "eu_total_reach": 55000,
                "body_text": "Plantilla editable por solo 19€",
                "link_url": "https://systeme.io/checkout",
            }
        ],
    }
    cache_file.write_text(json.dumps(cache_payload), encoding="utf-8")

    records = ingest_cache_file(cache_file, repository=repo)
    assert len(records) == 1
    assert records[0].score > 40

    saved = repo.get_ad("es_500")
    assert saved is not None
    assert saved["eu_total_reach"] == 55000


def test_collector_auth_error_and_mocked_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = tmp_path / "collector.db"
    init_db(db_file)
    repo = RadarRepository(db_file)

    collector_no_token = ApifyAdsCollector(api_token="", repository=repo)
    with pytest.raises(ApifyAuthError):
        collector_no_token.mine_keywords(countries=["BR"], keywords=["R$ 27"])

    collector = ApifyAdsCollector(api_token="fake_token", repository=repo)
    collector.cache_dir = tmp_path / "apify_cache"
    collector.cache_dir.mkdir(parents=True, exist_ok=True)

    mock_client = MagicMock()
    mock_client.actor.return_value.call.return_value = {"defaultDatasetId": "ds_123"}
    mock_client.dataset.return_value.iterate_items.return_value = [
        {
            "ad_archive_id": "br_777",
            "page_id": "p_br",
            "page_name": "Renda Extra BR",
            "start_date": "2026-11-20",
            "body_text": "Acesso imediato por R$ 27",
            "link_url": "https://pay.kiwify.com.br/777",
        }
    ]
    monkeypatch.setattr(collector, "_ensure_client", lambda: mock_client)

    summary = collector.mine_keywords(countries=["BR"], keywords=["R$ 27"], max_items_per_search=10)
    assert summary["total_ads"] == 1
    assert len(summary["cache_files"]) == 1
    assert Path(summary["cache_files"][0]).exists()
    assert repo.get_ad("br_777") is not None


def test_collector_supports_apify_v3_run_object(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Garante compatibilidade com apify-client v3 (objeto Run com .default_dataset_id)."""
    db_file = tmp_path / "collector_v3.db"
    init_db(db_file)
    repo = RadarRepository(db_file)

    collector = ApifyAdsCollector(api_token="fake_token", repository=repo)
    collector.cache_dir = tmp_path / "apify_cache_v3"
    collector.cache_dir.mkdir(parents=True, exist_ok=True)

    class _FakeRunObject:
        default_dataset_id = "ds_v3_456"

    mock_client = MagicMock()
    mock_client.actor.return_value.call.return_value = _FakeRunObject()
    mock_client.dataset.return_value.iterate_items.return_value = [
        {
            "ad_archive_id": "es_v3_1",
            "page_id": "p_es_v3",
            "page_name": "Plantillas ES",
            "start_date": "2026-11-15",
            "body_text": "Solo hoy por 9€",
            "link_url": "https://pay.hotmart.com/abc",
        }
    ]
    monkeypatch.setattr(collector, "_ensure_client", lambda: mock_client)

    summary = collector.mine_keywords(countries=["ES"], keywords=["solo hoy"], max_items_per_search=5)
    assert summary["total_ads"] == 1
    assert summary["errors"] == []
    assert repo.get_ad("es_v3_1") is not None
