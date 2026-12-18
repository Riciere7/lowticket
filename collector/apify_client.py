"""Integração com o Apify SDK (apify-client) e cache obrigatório em disco."""

from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from collector.parser import parse_apify_items
from collector.presets import validate_countries
from collector.url_builder import build_keyword_search_url, build_page_ads_url
from core.config import get_settings
from core.logger import get_logger
from database.models import AdRecord
from database.repository import RadarRepository

logger = get_logger(__name__)


class ApifyCollectorError(Exception):
    """Erro base para coleta via Apify."""


class ApifyAuthError(ApifyCollectorError):
    """Token Apify ausente ou inválido."""


class ApifyQuotaError(ApifyCollectorError):
    """Limite de créditos ou cota atingida no Apify."""


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", value.strip())
    return slug.strip("_")[:40] or "query"


def _translate_apify_error(exc: Exception) -> ApifyCollectorError:
    msg = str(exc)
    lower = msg.lower()
    if any(tok in lower for tok in ("401", "invalid token", "authentication", "unauthorized")):
        return ApifyAuthError(f"Token APIFY_API_TOKEN inválido ou expirado: {msg}")
    if any(tok in lower for tok in ("402", "403", "usage limit", "credit", "quota", "exceeded")):
        return ApifyQuotaError(f"Limite de créditos/cota atingido no Apify: {msg}")
    return ApifyCollectorError(f"Erro na execução do Actor Apify: {msg}")


class ApifyAdsCollector:
    """Cliente de mineração na Meta Ad Library com cache local obrigatório."""

    def __init__(
        self,
        *,
        api_token: str | None = None,
        actor_id: str | None = None,
        repository: RadarRepository | None = None,
    ) -> None:
        settings = get_settings()
        self.api_token = (api_token if api_token is not None else settings.apify_api_token).strip()
        self.actor_id = (actor_id if actor_id is not None else settings.apify_actor_id).strip()
        self.cache_dir = settings.cache_apify_dir
        self.repository = repository or RadarRepository()
        self._client: Any = None

    def _ensure_client(self) -> Any:
        if not self.api_token or self.api_token == "your_apify_token_here":
            raise ApifyAuthError(
                "APIFY_API_TOKEN não configurado. Defina seu token no arquivo .env."
            )
        if self._client is None:
            try:
                from apify_client import ApifyClient
            except ImportError as exc:
                raise ApifyCollectorError(
                    "Pacote 'apify-client' não instalado. Execute: python -m pip install -r requirements.txt"
                ) from exc
            self._client = ApifyClient(self.api_token)
        return self._client

    def _extract_dataset_id(self, run: Any) -> str | None:
        if run is None:
            return None
        if isinstance(run, dict):
            return run.get("defaultDatasetId") or run.get("default_dataset_id")
        return getattr(run, "default_dataset_id", None) or getattr(run, "defaultDatasetId", None)

    def _run_actor(self, search_url: str, max_items: int) -> list[dict[str, Any]]:
        client = self._ensure_client()
        run_input = {
            "urls": [{"url": search_url}],
            "count": max_items,
            "maxItems": max_items,
            "scrapeAdDetails": True,
        }
        logger.info("Disparando Actor %s | limite=%d | URL=%s", self.actor_id, max_items, search_url)
        try:
            run = client.actor(self.actor_id).call(run_input=run_input, max_items=max_items)
            dataset_id = self._extract_dataset_id(run)
            if not dataset_id:
                raise ApifyCollectorError("Actor finalizou sem retornar defaultDatasetId.")
            items = list(client.dataset(dataset_id).iterate_items())
            return items
        except ApifyCollectorError:
            raise
        except Exception as exc:
            raise _translate_apify_error(exc) from exc

    def _save_raw_cache(
        self,
        *,
        items: list[dict[str, Any]],
        country: str,
        label: str,
        search_url: str,
        run_id: str | None = None,
        dataset_id: str | None = None,
    ) -> Path:
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        suffix = f"_{run_id[:8]}" if run_id else ""
        filename = f"{ts}_{country.upper()}_{_slugify(label)}{suffix}.json"
        cache_path = self.cache_dir / filename
        payload = {
            "meta": {
                "collected_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "actor_id": self.actor_id,
                "run_id": run_id,
                "dataset_id": dataset_id,
                "country": country.upper(),
                "keyword": label,
                "search_url": search_url,
                "items_count": len(items),
            },
            "items": items,
        }
        cache_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        logger.info("Cache Apify salvo em: %s (%d itens)", cache_path, len(items))
        return cache_path

    def _already_cached_run_ids(self) -> set[str]:
        cached: set[str] = set()
        for path in self.cache_dir.glob("*.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                rid = (data.get("meta") or {}).get("run_id") if isinstance(data, dict) else None
                if rid:
                    cached.add(str(rid))
            except Exception:
                continue
        return cached

    def sync_recent_runs(self, *, limit: int = 50) -> dict[str, Any]:
        """Recupera datasets de runs SUCCEEDED já executados no Apify sem gastar novos créditos."""
        client = self._ensure_client()
        already_cached = self._already_cached_run_ids()
        runs_page = client.runs().list(limit=limit, desc=True)
        run_items = getattr(runs_page, "items", []) or []

        recovered_ads = 0
        recovered_runs = 0
        skipped_runs = 0
        cache_files: list[str] = []

        for run in run_items:
            status = str(getattr(run, "status", "")).upper()
            run_id = getattr(run, "id", None)
            dataset_id = getattr(run, "default_dataset_id", None)
            kv_id = getattr(run, "default_key_value_store_id", None)

            if status != "SUCCEEDED" or not dataset_id or not run_id:
                continue
            if str(run_id) in already_cached:
                skipped_runs += 1
                continue

            country = "BR"
            keyword = f"run_{str(run_id)[:8]}"
            search_url = ""

            if kv_id:
                try:
                    inp_record = client.key_value_store(kv_id).get_record("INPUT")
                    inp_val = inp_record.get("value") if isinstance(inp_record, dict) else None
                    urls = inp_val.get("urls") if isinstance(inp_val, dict) else None
                    if isinstance(urls, list) and urls and isinstance(urls[0], dict):
                        search_url = str(urls[0].get("url") or "")
                        qs = parse_qs(urlparse(search_url).query)
                        if qs.get("country"):
                            country = qs["country"][0].upper()
                        if qs.get("q"):
                            keyword = qs["q"][0]
                        elif qs.get("view_all_page_id"):
                            keyword = f"page_{qs['view_all_page_id'][0]}"
                except Exception as exc:
                    logger.debug("Não foi possível ler INPUT da run %s: %s", run_id, exc)

            items = list(client.dataset(dataset_id).iterate_items())
            if not items:
                continue

            cache_path = self._save_raw_cache(
                items=items,
                country=country,
                label=keyword,
                search_url=search_url,
                run_id=str(run_id),
                dataset_id=str(dataset_id),
            )
            cache_files.append(str(cache_path))

            records = parse_apify_items(
                items,
                default_country=country,
                search_keyword=keyword,
                raw_cache_file=str(cache_path),
            )
            for rec in records:
                rec.score = self.repository.upsert_ad(rec, record_snapshot=True)

            recovered_runs += 1
            recovered_ads += len(records)

        logger.info(
            "Sync Apify concluído: %d runs recuperadas (%d anúncios), %d já em cache.",
            recovered_runs,
            recovered_ads,
            skipped_runs,
        )
        return {
            "recovered_runs": recovered_runs,
            "recovered_ads": recovered_ads,
            "skipped_runs": skipped_runs,
            "cache_files": cache_files,
        }

    def mine_keywords(
        self,
        *,
        countries: list[str],
        keywords: list[str],
        max_items_per_search: int | None = None,
        country_keywords_map: dict[str, list[str]] | None = None,
    ) -> dict[str, Any]:
        """Executa mineração para cada combinação País x Palavra-chave e persiste no SQLite."""
        valid_countries = validate_countries(countries)
        cleaned_keywords = [kw.strip() for kw in keywords if kw.strip()]
        if not cleaned_keywords and not country_keywords_map:
            raise ValueError("Informe ao menos uma palavra-chave para mineração.")

        limit = max_items_per_search or get_settings().max_items_per_search
        collected_records: list[AdRecord] = []
        cache_files: list[str] = []
        errors: list[str] = []

        for country in valid_countries:
            country_kws = (
                [kw.strip() for kw in country_keywords_map.get(country, []) if kw.strip()]
                if country_keywords_map is not None
                else cleaned_keywords
            )
            for keyword in country_kws:
                search_url = build_keyword_search_url(country=country, keyword=keyword)
                try:
                    raw_items = self._run_actor(search_url, limit)
                    cache_path = self._save_raw_cache(
                        items=raw_items,
                        country=country,
                        label=keyword,
                        search_url=search_url,
                    )
                    cache_files.append(str(cache_path))

                    records = parse_apify_items(
                        raw_items,
                        default_country=country,
                        search_keyword=keyword,
                        raw_cache_file=str(cache_path),
                    )
                    for rec in records:
                        rec.score = self.repository.upsert_ad(rec, record_snapshot=True)
                    collected_records.extend(records)
                    logger.info(
                        "[%s | %s] %d anúncios normalizados e salvos.",
                        country,
                        keyword,
                        len(records),
                    )
                except (ApifyAuthError, ApifyQuotaError):
                    raise
                except Exception as exc:
                    err_msg = f"[{country} | {keyword}] {exc}"
                    logger.error(err_msg)
                    errors.append(err_msg)

        return {
            "total_ads": len(collected_records),
            "cache_files": cache_files,
            "errors": errors,
            "records": collected_records,
        }

    def refresh_page_snapshot(
        self,
        *,
        page_id: str,
        country: str = "BR",
        page_name: str | None = None,
        max_items: int | None = None,
    ) -> dict[str, Any]:
        """Atualiza o snapshot diário de anúncios ativos de uma página favoritada via Apify."""
        limit = max_items or get_settings().max_items_per_search
        page_url = build_page_ads_url(page_id=page_id, country=country)
        raw_items = self._run_actor(page_url, limit)
        cache_path = self._save_raw_cache(
            items=raw_items,
            country=country,
            label=f"page_{page_id}",
            search_url=page_url,
        )
        records = parse_apify_items(
            raw_items,
            default_country=country,
            raw_cache_file=str(cache_path),
        )
        active_count = (
            max(r.active_ads_count for r in records) if records else 0
        )
        resolved_name = page_name or (records[0].page_name if records else None)

        self.repository.record_page_snapshot(
            page_id=page_id,
            page_name=resolved_name,
            country=country,
            active_ads_count=active_count,
        )
        for rec in records:
            rec.score = self.repository.upsert_ad(rec, record_snapshot=False)
        self.repository.recalculate_scores_for_page(page_id)

        logger.info(
            "Snapshot atualizado para página %s (%s): %d anúncios ativos.",
            page_id,
            resolved_name,
            active_count,
        )
        return {
            "page_id": page_id,
            "active_ads_count": active_count,
            "ads_ingested": len(records),
            "cache_file": str(cache_path),
        }

    def list_cache_files(self) -> list[Path]:
        """Lista caches JSON do Apify em ordem do mais recente para o mais antigo."""
        return sorted(self.cache_dir.glob("*.json"), reverse=True)
