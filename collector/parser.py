"""Parser e normalizador dos itens brutos retornados pelo Apify Meta Ad Library."""

from __future__ import annotations

import json
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Literal

from collector.url_builder import build_ad_detail_url
from core.logger import get_logger
from database.models import AdRecord
from database.repository import RadarRepository

logger = get_logger(__name__)


def _first_non_empty(*values: Any) -> Any:
    for val in values:
        if val is not None and val != "":
            return val
    return None


def _parse_start_date(raw_value: Any, reference_date: date | None = None) -> tuple[str | None, int]:
    """Converte timestamp/string de data inicial em YYYY-MM-DD e dias ativos."""
    if raw_value is None or raw_value == "":
        return None, 0

    ref = reference_date or datetime.now(timezone.utc).date()
    parsed_date: date | None = None

    if isinstance(raw_value, (int, float)):
        ts = float(raw_value)
        if ts > 1e12:  # milissegundos
            ts /= 1000.0
        try:
            parsed_date = datetime.fromtimestamp(ts, tz=timezone.utc).date()
        except (ValueError, OSError):
            parsed_date = None
    elif isinstance(raw_value, str):
        cleaned = raw_value.strip()
        if cleaned.isdigit():
            return _parse_start_date(int(cleaned), reference_date=ref)
        for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S%z", "%d/%m/%Y"):
            try:
                parsed_date = datetime.strptime(cleaned[:25], fmt).date()
                break
            except ValueError:
                continue
        if parsed_date is None:
            try:
                parsed_date = datetime.fromisoformat(cleaned.replace("Z", "+00:00")).date()
            except ValueError:
                parsed_date = None

    if parsed_date is None:
        return None, 0

    days = max(0, (ref - parsed_date).days)
    return parsed_date.isoformat(), days


def _parse_int(val: Any) -> int | None:
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return int(val)
    if isinstance(val, str):
        digits = "".join(ch for ch in val if ch.isdigit())
        return int(digits) if digits else None
    return None


def _extract_media(item: dict[str, Any], snapshot: dict[str, Any]) -> tuple[Literal["image", "video", "unknown"], str | None]:
    """Extrai tipo de mídia (image/video) e URL principal do criativo."""
    videos = snapshot.get("videos") or item.get("videos") or []
    if isinstance(videos, list) and videos:
        first_vid = videos[0] if isinstance(videos[0], dict) else {}
        vid_url = _first_non_empty(
            first_vid.get("video_hd_url"),
            first_vid.get("video_sd_url"),
            first_vid.get("video_url"),
            first_vid.get("url"),
        )
        if vid_url:
            return "video", str(vid_url)

    direct_video = _first_non_empty(
        item.get("video_hd_url"),
        item.get("video_sd_url"),
        item.get("video_url"),
        snapshot.get("video_hd_url"),
        snapshot.get("video_url"),
    )
    if direct_video:
        return "video", str(direct_video)

    cards = snapshot.get("cards") or item.get("cards") or []
    if isinstance(cards, list) and cards:
        first_card = cards[0] if isinstance(cards[0], dict) else {}
        card_vid = _first_non_empty(
            first_card.get("video_hd_url"),
            first_card.get("video_sd_url"),
            first_card.get("video_url"),
        )
        if card_vid:
            return "video", str(card_vid)
        card_img = _first_non_empty(
            first_card.get("original_image_url"),
            first_card.get("resized_image_url"),
            first_card.get("image_url"),
        )
        if card_img:
            return "image", str(card_img)

    images = snapshot.get("images") or item.get("images") or []
    if isinstance(images, list) and images:
        first_img = images[0] if isinstance(images[0], dict) else {}
        img_url = _first_non_empty(
            first_img.get("original_image_url"),
            first_img.get("resized_image_url"),
            first_img.get("image_url"),
            first_img.get("url"),
        )
        if img_url:
            return "image", str(img_url)

    direct_image = _first_non_empty(
        item.get("image_url"),
        item.get("original_image_url"),
        snapshot.get("image_url"),
    )
    if direct_image:
        return "image", str(direct_image)

    raw_type = str(_first_non_empty(item.get("media_type"), snapshot.get("display_format"), "")).lower()
    if "video" in raw_type:
        return "video", None
    if "image" in raw_type:
        return "image", None
    return "unknown", None


def _extract_eu_reach(item: dict[str, Any]) -> int | None:
    """Extrai métrica eu_total_reach quando presente nos metadados de transparência UE."""
    transparency = item.get("transparency_by_location") or {}
    aaa_info = item.get("aaa_info") or {}
    eu_transp = (
        item.get("eu_transparency")
        or (transparency.get("eu_transparency") if isinstance(transparency, dict) else None)
        or {}
    )
    reach_est = item.get("reach_estimate") or {}

    raw = _first_non_empty(
        item.get("eu_total_reach"),
        item.get("euTotalReach"),
        transparency.get("eu_total_reach") if isinstance(transparency, dict) else None,
        aaa_info.get("eu_total_reach") if isinstance(aaa_info, dict) else None,
        eu_transp.get("eu_total_reach") if isinstance(eu_transp, dict) else None,
        eu_transp.get("total_reach") if isinstance(eu_transp, dict) else None,
        reach_est.get("eu_total_reach") if isinstance(reach_est, dict) else None,
    )
    return _parse_int(raw)


def _extract_body_text(item: dict[str, Any], snapshot: dict[str, Any]) -> str | None:
    body = snapshot.get("body")
    snapshot_body_text = body.get("text") if isinstance(body, dict) else body
    bodies_list = item.get("ad_creative_bodies") or []
    first_list_body = bodies_list[0] if isinstance(bodies_list, list) and bodies_list else None

    cards = snapshot.get("cards") or []
    first_card_body = (
        cards[0].get("body") if isinstance(cards, list) and cards and isinstance(cards[0], dict) else None
    )

    text = _first_non_empty(
        item.get("body_text"),
        snapshot_body_text,
        first_list_body,
        first_card_body,
        item.get("text"),
    )
    return str(text).strip() if text else None


def _extract_link_url(item: dict[str, Any], snapshot: dict[str, Any]) -> str | None:
    cards = snapshot.get("cards") or []
    first_card_link = (
        cards[0].get("link_url") if isinstance(cards, list) and cards and isinstance(cards[0], dict) else None
    )
    url = _first_non_empty(
        item.get("link_url"),
        snapshot.get("link_url"),
        snapshot.get("cta_link"),
        first_card_link,
        item.get("cta_url"),
    )
    return str(url).strip() if url else None


def parse_apify_items(
    raw_items: list[dict[str, Any]],
    *,
    default_country: str = "BR",
    search_keyword: str | None = None,
    raw_cache_file: str | None = None,
    reference_date: date | None = None,
) -> list[AdRecord]:
    """Converte uma lista de itens brutos do Apify em objetos AdRecord normalizados."""
    page_batch_counts: Counter[str] = Counter()
    for item in raw_items:
        snap = item.get("snapshot") if isinstance(item.get("snapshot"), dict) else {}
        pid = _first_non_empty(item.get("page_id"), item.get("pageID"), item.get("pageId"), snap.get("page_id"))
        if pid is not None:
            page_batch_counts[str(pid)] += 1

    records: list[AdRecord] = []
    seen_ids: set[str] = set()

    for item in raw_items:
        if not isinstance(item, dict):
            continue
        snapshot = item.get("snapshot") if isinstance(item.get("snapshot"), dict) else {}

        raw_ad_id = _first_non_empty(
            item.get("ad_archive_id"),
            item.get("adArchiveID"),
            item.get("adArchiveId"),
            item.get("archive_id"),
            item.get("id"),
        )
        if not raw_ad_id:
            continue
        ad_archive_id = str(raw_ad_id).strip()
        if ad_archive_id in seen_ids:
            continue
        seen_ids.add(ad_archive_id)

        raw_page_id = _first_non_empty(
            item.get("page_id"),
            item.get("pageID"),
            item.get("pageId"),
            snapshot.get("page_id"),
            "unknown_page",
        )
        page_id = str(raw_page_id).strip()

        page_name = str(
            _first_non_empty(
                item.get("page_name"),
                item.get("pageName"),
                snapshot.get("page_name"),
                f"Página {page_id}",
            )
        ).strip()

        page_url = _first_non_empty(
            item.get("page_url"),
            item.get("pageUrl"),
            snapshot.get("page_profile_uri"),
        )
        if not page_url and page_id != "unknown_page":
            page_url = f"https://www.facebook.com/{page_id}"

        reached = item.get("reached_countries") or []
        country = str(
            _first_non_empty(
                item.get("country"),
                snapshot.get("country_iso_code"),
                reached[0] if isinstance(reached, list) and reached else None,
                default_country,
            )
        ).upper()

        start_date_iso, days_active = _parse_start_date(
            _first_non_empty(
                item.get("start_date"),
                item.get("startDate"),
                item.get("start_date_formatted"),
                snapshot.get("start_date"),
            ),
            reference_date=reference_date,
        )

        raw_count = _parse_int(
            _first_non_empty(
                item.get("total_active_ads"),
                item.get("page_active_ads_count"),
                item.get("ads_count"),
                item.get("collation_count"),
                item.get("collationCount"),
            )
        )
        active_ads_count = max(raw_count or 1, page_batch_counts.get(page_id, 1))

        media_type, media_url = _extract_media(item, snapshot)
        body_text = _extract_body_text(item, snapshot)
        link_url = _extract_link_url(item, snapshot)
        eu_total_reach = _extract_eu_reach(item)

        ad_library_url = _first_non_empty(
            item.get("ad_library_url"),
            item.get("url"),
        ) or build_ad_detail_url(ad_archive_id, country)

        records.append(
            AdRecord(
                ad_archive_id=ad_archive_id,
                page_id=page_id,
                page_name=page_name,
                page_url=str(page_url) if page_url else None,
                country=country,
                start_date=start_date_iso,
                days_active=days_active,
                body_text=body_text,
                link_url=link_url,
                media_type=media_type,
                media_url=media_url,
                active_ads_count=active_ads_count,
                eu_total_reach=eu_total_reach,
                search_keyword=search_keyword,
                ad_library_url=str(ad_library_url),
                raw_cache_file=raw_cache_file,
            )
        )

    return records


def ingest_cache_file(
    cache_path: Path | str,
    *,
    repository: RadarRepository | None = None,
    default_country: str = "BR",
    search_keyword: str | None = None,
) -> list[AdRecord]:
    """Lê um JSON salvo em cache/apify/, normaliza os itens e grava no SQLite sem gastar créditos."""
    path = Path(cache_path)
    if not path.exists():
        raise FileNotFoundError(f"Arquivo de cache não encontrado: {path}")

    payload = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(payload, dict) and "items" in payload:
        raw_items = payload["items"]
        meta = payload.get("meta") or {}
        default_country = str(meta.get("country") or default_country)
        search_keyword = search_keyword or meta.get("keyword")
    elif isinstance(payload, list):
        raw_items = payload
    else:
        raise ValueError(f"Formato inválido no cache {path.name}: esperado lista ou objeto com 'items'.")

    records = parse_apify_items(
        raw_items,
        default_country=default_country,
        search_keyword=search_keyword,
        raw_cache_file=str(path),
    )

    repo = repository or RadarRepository()
    for record in records:
        record.score = repo.upsert_ad(record, record_snapshot=True)

    logger.info("Reprocessados %d anúncios de %s", len(records), path.name)
    return records
