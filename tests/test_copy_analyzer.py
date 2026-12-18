"""Testes da Fase 3: analisador de copy com mock do Gemini."""

from __future__ import annotations

from pathlib import Path

from analyzer import CopyAnalysisPayload, CopyAnalyzer
from core.ai_client import AIRateLimitError
from database import AdRecord, RadarRepository, init_db


class _FakeAIClient:
    def __init__(self, payload: CopyAnalysisPayload | None = None, exc: Exception | None = None) -> None:
        self.payload = payload
        self.exc = exc

    def generate_json(self, **kwargs):  # type: ignore[no-untyped-def]
        if self.exc:
            raise self.exc
        return self.payload


def test_copy_analyzer_success_and_persistence(tmp_path: Path) -> None:
    db_file = tmp_path / "copy.db"
    init_db(db_file)
    repo = RadarRepository(db_file)
    repo.upsert_ad(
        AdRecord(
            ad_archive_id="ad_copy_1",
            page_id="p1",
            page_name="Guia Pro",
            country="ES",
            days_active=18,
            body_text="¿Cansado de perder horas? Descubre esta plantilla por solo 9€.",
            active_ads_count=22,
        )
    )

    fake_payload = CopyAnalysisPayload(
        niche="Produtividade",
        subniche="Templates Notion/Excel",
        main_pain="Perda de tempo organizando tarefas",
        promise_and_mechanism="Plantilla pronta para organizar sua rotina em minutos",
        hook="¿Cansado de perder horas?",
    )
    analyzer = CopyAnalyzer(ai_client=_FakeAIClient(payload=fake_payload), repository=repo)  # type: ignore[arg-type]

    res = analyzer.analyze_ad("ad_copy_1")
    assert res.status == "success"
    assert res.niche == "Produtividade"

    saved = repo.get_ad("ad_copy_1")
    assert saved is not None
    assert saved["copy_status"] == "success"
    assert saved["subniche"] == "Templates Notion/Excel"


def test_copy_analyzer_handles_empty_body_and_api_errors(tmp_path: Path) -> None:
    db_file = tmp_path / "copy_err.db"
    init_db(db_file)
    repo = RadarRepository(db_file)

    repo.upsert_ad(
        AdRecord(
            ad_archive_id="ad_empty",
            page_id="p1",
            page_name="Sem Texto",
            country="BR",
            body_text="",
        )
    )
    repo.upsert_ad(
        AdRecord(
            ad_archive_id="ad_rate",
            page_id="p1",
            page_name="Com Texto",
            country="BR",
            days_active=20,
            active_ads_count=25,
            body_text="Compre por R$ 19,90 agora!",
        )
    )

    analyzer_empty = CopyAnalyzer(ai_client=_FakeAIClient(), repository=repo)  # type: ignore[arg-type]
    res_empty = analyzer_empty.analyze_ad("ad_empty")
    assert res_empty.status == "failed"
    assert "vazio" in (res_empty.error_message or "")

    analyzer_rate = CopyAnalyzer(
        ai_client=_FakeAIClient(exc=AIRateLimitError("429 quota exceeded")),  # type: ignore[arg-type]
        repository=repo,
    )
    results = analyzer_rate.analyze_pending(min_score=0, limit=5)
    assert len(results) == 1
    assert results[0].status == "failed"
    assert "429" in (results[0].error_message or "")
