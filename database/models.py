"""Modelos Pydantic e DTOs do banco de dados."""

from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class AdRecord(BaseModel):
    """Anúncio normalizado pronto para persistência e cálculo de score."""

    ad_archive_id: str
    page_id: str
    page_name: str
    page_url: str | None = None
    country: str
    start_date: str | None = None
    days_active: int = 0
    body_text: str | None = None
    link_url: str | None = None
    media_type: Literal["image", "video", "unknown"] = "unknown"
    media_url: str | None = None
    active_ads_count: int = 1
    eu_total_reach: int | None = None
    search_keyword: str | None = None
    ad_library_url: str | None = None
    raw_cache_file: str | None = None
    score: int = 0
    score_breakdown_json: str | None = None


class PageSnapshot(BaseModel):
    """Registro histórico diário de anúncios ativos de uma página."""

    page_id: str
    page_name: str | None = None
    country: str | None = None
    active_ads_count: int
    timestamp: str


class CopyAnalysisResult(BaseModel):
    """Resultado da análise de copy via Gemini."""

    ad_archive_id: str
    niche: str | None = None
    subniche: str | None = None
    main_pain: str | None = None
    promise_and_mechanism: str | None = None
    hook: str | None = None
    status: Literal["success", "failed"] = "success"
    error_message: str | None = None


class OrderBumpItem(BaseModel):
    """Item de order bump detectado na página de checkout."""

    name: str
    price: float | None = None
    description: str | None = None


class FunnelDetailsResult(BaseModel):
    """Resultado consolidado do Funnel Spy para uma oferta."""

    ad_archive_id: str
    sales_page_url: str | None = None
    checkout_url: str | None = None
    checkout_platform: str | None = None
    main_product_name: str | None = None
    main_price: float | None = None
    currency: str | None = None
    order_bumps: list[OrderBumpItem] = Field(default_factory=list)
    total_ticket_potential: float | None = None
    status: Literal["success", "no_checkout_found", "failed"] = "success"
    error_message: str | None = None


class ScriptStructure(BaseModel):
    """Estrutura de roteiro do criativo em vídeo."""

    problem_agitation: str | None = None
    unique_mechanism: str | None = None
    offer_and_price: str | None = None
    cta: str | None = None


class VideoAnalysisResult(BaseModel):
    """Resultado da transcrição e análise de criativo em vídeo."""

    ad_archive_id: str
    original_language: str | None = None
    full_transcript: str | None = None
    translated_transcript_pt: str | None = None
    hook_0_3s: str | None = None
    script_structure: ScriptStructure | None = None
    creative_format: str | None = None
    adaptation_ideas_br: list[str] | str | None = None
    status: Literal["success", "failed"] = "success"
    error_message: str | None = None
