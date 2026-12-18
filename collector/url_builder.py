"""Construtor de URLs da Meta Ad Library para buscas por palavra-chave ou página."""

from __future__ import annotations

from urllib.parse import urlencode

META_AD_LIBRARY_BASE = "https://www.facebook.com/ads/library/"


def build_keyword_search_url(
    *,
    country: str,
    keyword: str,
    active_status: str = "active",
    ad_type: str = "all",
    media_type: str = "all",
) -> str:
    """Monta URL oficial da Meta Ad Library filtrada por país, status ativo e todas as categorias."""
    params = {
        "active_status": active_status,
        "ad_type": ad_type,
        "country": country.upper(),
        "q": keyword.strip(),
        "search_type": "keyword_unordered",
        "media_type": media_type,
    }
    return f"{META_AD_LIBRARY_BASE}?{urlencode(params)}"


def build_page_ads_url(
    *,
    page_id: str,
    country: str = "ALL",
    active_status: str = "active",
    ad_type: str = "all",
) -> str:
    """Monta URL da Meta Ad Library para listar todos os anúncios ativos de uma página."""
    params = {
        "active_status": active_status,
        "ad_type": ad_type,
        "country": country.upper(),
        "view_all_page_id": page_id.strip(),
        "search_type": "page",
        "media_type": "all",
    }
    return f"{META_AD_LIBRARY_BASE}?{urlencode(params)}"


def build_ad_detail_url(ad_archive_id: str, country: str | None = None) -> str:
    """Monta link direto para visualização do anúncio na Meta Ad Library."""
    params: dict[str, str] = {"id": ad_archive_id.strip()}
    if country:
        params["country"] = country.upper()
    return f"{META_AD_LIBRARY_BASE}?{urlencode(params)}"
