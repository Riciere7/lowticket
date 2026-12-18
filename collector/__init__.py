"""Módulo de coleta na Meta Ad Library via Apify e cache local."""

from collector.apify_client import (
    ApifyAdsCollector,
    ApifyAuthError,
    ApifyCollectorError,
    ApifyQuotaError,
)
from collector.parser import ingest_cache_file, parse_apify_items
from collector.presets import KEYWORD_PRESETS, get_presets_for_countries, validate_countries
from collector.url_builder import (
    build_ad_detail_url,
    build_keyword_search_url,
    build_page_ads_url,
)

__all__ = [
    "ApifyAdsCollector",
    "ApifyAuthError",
    "ApifyCollectorError",
    "ApifyQuotaError",
    "KEYWORD_PRESETS",
    "build_ad_detail_url",
    "build_keyword_search_url",
    "build_page_ads_url",
    "get_presets_for_countries",
    "ingest_cache_file",
    "parse_apify_items",
    "validate_countries",
]
