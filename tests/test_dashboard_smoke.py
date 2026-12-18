"""Smoke test da Fase 6: inicialização do Dashboard Streamlit sem exceções."""

from __future__ import annotations

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from core.config import reload_settings
from database import AdRecord, RadarRepository, init_db


def test_streamlit_dashboard_renders_all_tabs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = tmp_path / "dash_test.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_file))
    reload_settings()

    init_db(db_file)
    repo = RadarRepository(db_file)
    repo.upsert_ad(
        AdRecord(
            ad_archive_id="dash_ad_1",
            page_id="dash_page_1",
            page_name="Ofertas Europa",
            country="ES",
            days_active=16,
            active_ads_count=25,
            eu_total_reach=35000,
            body_text="Solo hoy por solo 19€ acceso inmediato",
            link_url="https://systeme.io/offer",
            media_type="video",
            media_url="https://cdn.example.com/ad.mp4",
        )
    )
    repo.add_favorite_page(page_id="dash_page_1", page_name="Ofertas Europa", country="ES")

    app_path = Path(__file__).resolve().parent.parent / "dashboard" / "app.py"
    at = AppTest.from_file(str(app_path), default_timeout=45)
    at.run()

    assert not at.exception
    assert len(at.title) >= 1
    assert "LowTicket Radar" in at.title[0].value
    assert len(at.tabs) == 3
