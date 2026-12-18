"""Repositório SQLite para anúncios, snapshots, favoritos e análises."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.logger import get_logger
from database.connection import db_session
from database.models import (
    AdRecord,
    CopyAnalysisResult,
    FunnelDetailsResult,
    VideoAnalysisResult,
)
from database.scorer import calculate_offer_score

logger = get_logger(__name__)


def utc_now_iso() -> str:
    """Retorna timestamp UTC atual em formato ISO8601."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class RadarRepository:
    """Camada de acesso a dados e atualização de score no SQLite."""

    def __init__(self, db_path: Path | str | None = None) -> None:
        self.db_path = db_path

    def _get_snapshot_delta(self, conn: sqlite3.Connection, page_id: str) -> int:
        """Retorna crescimento entre os dois snapshots mais recentes de uma página."""
        rows = conn.execute(
            """
            SELECT active_ads_count
            FROM page_snapshots
            WHERE page_id = ?
            ORDER BY timestamp DESC, id DESC
            LIMIT 2
            """,
            (page_id,),
        ).fetchall()
        if len(rows) < 2:
            return 0
        latest = int(rows[0]["active_ads_count"])
        previous = int(rows[1]["active_ads_count"])
        return latest - previous

    def record_page_snapshot(
        self,
        *,
        page_id: str,
        active_ads_count: int,
        page_name: str | None = None,
        country: str | None = None,
        timestamp: str | None = None,
        deduplicate_same_day: bool = True,
    ) -> None:
        """Grava snapshot diário da página (atualiza se já existir no mesmo dia UTC)."""
        ts = timestamp or utc_now_iso()
        day_prefix = ts[:10]

        with db_session(self.db_path) as conn:
            if deduplicate_same_day:
                existing = conn.execute(
                    """
                    SELECT id FROM page_snapshots
                    WHERE page_id = ? AND substr(timestamp, 1, 10) = ?
                    ORDER BY id DESC LIMIT 1
                    """,
                    (page_id, day_prefix),
                ).fetchone()
                if existing:
                    conn.execute(
                        """
                        UPDATE page_snapshots
                        SET active_ads_count = ?, page_name = COALESCE(?, page_name),
                            country = COALESCE(?, country), timestamp = ?
                        WHERE id = ?
                        """,
                        (active_ads_count, page_name, country, ts, existing["id"]),
                    )
                    return

            conn.execute(
                """
                INSERT INTO page_snapshots (page_id, page_name, country, active_ads_count, timestamp)
                VALUES (?, ?, ?, ?, ?)
                """,
                (page_id, page_name, country, active_ads_count, ts),
            )

    def upsert_ad(self, ad: AdRecord, *, record_snapshot: bool = True) -> int:
        """Insere ou atualiza anúncio, calcula score considerando snapshots e retorna o score."""
        now_iso = utc_now_iso()
        if record_snapshot and ad.page_id:
            self.record_page_snapshot(
                page_id=ad.page_id,
                active_ads_count=ad.active_ads_count,
                page_name=ad.page_name,
                country=ad.country,
                timestamp=now_iso,
            )

        with db_session(self.db_path) as conn:
            delta = self._get_snapshot_delta(conn, ad.page_id) if ad.page_id else 0
            breakdown = calculate_offer_score(
                days_active=ad.days_active,
                active_ads_count=ad.active_ads_count,
                body_text=ad.body_text,
                link_url=ad.link_url,
                eu_total_reach=ad.eu_total_reach,
                snapshot_delta=delta,
            )
            score = breakdown.total
            breakdown_json = json.dumps(breakdown.to_dict(), ensure_ascii=False)

            conn.execute(
                """
                INSERT INTO ads (
                    ad_archive_id, page_id, page_name, page_url, country,
                    start_date, days_active, body_text, link_url,
                    media_type, media_url, active_ads_count, eu_total_reach,
                    search_keyword, ad_library_url, raw_cache_file,
                    score, score_breakdown_json, first_seen_at, last_seen_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(ad_archive_id) DO UPDATE SET
                    page_name = excluded.page_name,
                    page_url = COALESCE(excluded.page_url, ads.page_url),
                    country = excluded.country,
                    start_date = COALESCE(excluded.start_date, ads.start_date),
                    days_active = excluded.days_active,
                    body_text = COALESCE(excluded.body_text, ads.body_text),
                    link_url = COALESCE(excluded.link_url, ads.link_url),
                    media_type = CASE
                        WHEN excluded.media_type != 'unknown' THEN excluded.media_type
                        ELSE ads.media_type
                    END,
                    media_url = COALESCE(excluded.media_url, ads.media_url),
                    active_ads_count = excluded.active_ads_count,
                    eu_total_reach = COALESCE(excluded.eu_total_reach, ads.eu_total_reach),
                    search_keyword = COALESCE(excluded.search_keyword, ads.search_keyword),
                    ad_library_url = COALESCE(excluded.ad_library_url, ads.ad_library_url),
                    raw_cache_file = COALESCE(excluded.raw_cache_file, ads.raw_cache_file),
                    score = excluded.score,
                    score_breakdown_json = excluded.score_breakdown_json,
                    last_seen_at = excluded.last_seen_at
                """,
                (
                    ad.ad_archive_id,
                    ad.page_id,
                    ad.page_name,
                    ad.page_url,
                    ad.country,
                    ad.start_date,
                    ad.days_active,
                    ad.body_text,
                    ad.link_url,
                    ad.media_type,
                    ad.media_url,
                    ad.active_ads_count,
                    ad.eu_total_reach,
                    ad.search_keyword,
                    ad.ad_library_url,
                    ad.raw_cache_file,
                    score,
                    breakdown_json,
                    now_iso,
                    now_iso,
                ),
            )
            return score

    def recalculate_scores_for_page(self, page_id: str) -> int:
        """Recalcula os scores de todos os anúncios de uma página após novo snapshot."""
        updated = 0
        with db_session(self.db_path) as conn:
            delta = self._get_snapshot_delta(conn, page_id)
            rows = conn.execute(
                """
                SELECT ad_archive_id, days_active, active_ads_count,
                       body_text, link_url, eu_total_reach
                FROM ads
                WHERE page_id = ?
                """,
                (page_id,),
            ).fetchall()
            for row in rows:
                breakdown = calculate_offer_score(
                    days_active=int(row["days_active"]),
                    active_ads_count=int(row["active_ads_count"]),
                    body_text=row["body_text"],
                    link_url=row["link_url"],
                    eu_total_reach=row["eu_total_reach"],
                    snapshot_delta=delta,
                )
                conn.execute(
                    "UPDATE ads SET score = ?, score_breakdown_json = ? WHERE ad_archive_id = ?",
                    (
                        breakdown.total,
                        json.dumps(breakdown.to_dict(), ensure_ascii=False),
                        row["ad_archive_id"],
                    ),
                )
                updated += 1
        return updated

    def get_ad(self, ad_archive_id: str) -> dict[str, Any] | None:
        """Retorna um anúncio completo com seus dados de funil, copy e vídeo."""
        with db_session(self.db_path) as conn:
            row = conn.execute(
                """
                SELECT
                    a.*,
                    c.niche, c.subniche, c.main_pain, c.promise_and_mechanism, c.hook,
                    c.status AS copy_status, c.analyzed_at AS copy_analyzed_at,
                    f.sales_page_url, f.checkout_url, f.checkout_platform,
                    f.main_product_name, f.main_price, f.currency,
                    f.order_bumps_json, f.total_ticket_potential,
                    f.status AS funnel_status, f.error_message AS funnel_error, f.spied_at,
                    v.original_language, v.full_transcript, v.translated_transcript_pt,
                    v.hook_0_3s, v.script_structure_json, v.creative_format,
                    v.adaptation_ideas_br, v.status AS video_status,
                    v.error_message AS video_error, v.analyzed_at AS video_analyzed_at
                FROM ads a
                LEFT JOIN copy_analyses c ON c.ad_archive_id = a.ad_archive_id
                LEFT JOIN funnel_details f ON f.ad_archive_id = a.ad_archive_id
                LEFT JOIN video_analyses v ON v.ad_archive_id = a.ad_archive_id
                WHERE a.ad_archive_id = ?
                """,
                (ad_archive_id,),
            ).fetchone()
            return dict(row) if row else None

    def query_offers(
        self,
        *,
        countries: list[str] | None = None,
        keyword: str | None = None,
        min_score: int = 0,
        min_days_active: int = 0,
        min_eu_reach: int = 0,
        checkout_platform: str | None = None,
        niche: str | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        """Consulta ofertas combinando dados de anúncios, funil, copy e vídeo."""
        clauses: list[str] = ["a.score >= ?", "a.days_active >= ?"]
        params: list[Any] = [min_score, min_days_active]

        if countries:
            placeholders = ",".join("?" for _ in countries)
            clauses.append(f"a.country IN ({placeholders})")
            params.extend(countries)

        if keyword:
            like_kw = f"%{keyword.strip()}%"
            clauses.append(
                "(LOWER(COALESCE(a.body_text, '')) LIKE LOWER(?) "
                "OR LOWER(COALESCE(a.page_name, '')) LIKE LOWER(?) "
                "OR LOWER(COALESCE(a.search_keyword, '')) LIKE LOWER(?))"
            )
            params.extend([like_kw, like_kw, like_kw])

        if min_eu_reach > 0:
            clauses.append("COALESCE(a.eu_total_reach, 0) >= ?")
            params.append(min_eu_reach)

        if checkout_platform:
            clauses.append("LOWER(COALESCE(f.checkout_platform, '')) = LOWER(?)")
            params.append(checkout_platform.strip())

        if niche:
            clauses.append("LOWER(COALESCE(c.niche, '')) LIKE LOWER(?)")
            params.append(f"%{niche.strip()}%")

        where_sql = " AND ".join(clauses)
        params.append(limit)

        sql = f"""
        SELECT
            a.*,
            c.niche, c.subniche, c.main_pain, c.promise_and_mechanism, c.hook,
            c.status AS copy_status,
            f.sales_page_url, f.checkout_url, f.checkout_platform,
            f.main_product_name, f.main_price, f.currency,
            f.order_bumps_json, f.total_ticket_potential,
            f.status AS funnel_status, f.spied_at,
            v.original_language, v.full_transcript, v.translated_transcript_pt,
            v.hook_0_3s, v.script_structure_json, v.creative_format,
            v.adaptation_ideas_br, v.status AS video_status
        FROM ads a
        LEFT JOIN copy_analyses c ON c.ad_archive_id = a.ad_archive_id
        LEFT JOIN funnel_details f ON f.ad_archive_id = a.ad_archive_id
        LEFT JOIN video_analyses v ON v.ad_archive_id = a.ad_archive_id
        WHERE {where_sql}
        ORDER BY a.score DESC, a.days_active DESC, a.last_seen_at DESC
        LIMIT ?
        """
        with db_session(self.db_path) as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def save_copy_analysis(self, result: CopyAnalysisResult) -> None:
        now_iso = utc_now_iso()
        with db_session(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO copy_analyses (
                    ad_archive_id, niche, subniche, main_pain,
                    promise_and_mechanism, hook, status, error_message, analyzed_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(ad_archive_id) DO UPDATE SET
                    niche = excluded.niche,
                    subniche = excluded.subniche,
                    main_pain = excluded.main_pain,
                    promise_and_mechanism = excluded.promise_and_mechanism,
                    hook = excluded.hook,
                    status = excluded.status,
                    error_message = excluded.error_message,
                    analyzed_at = excluded.analyzed_at
                """,
                (
                    result.ad_archive_id,
                    result.niche,
                    result.subniche,
                    result.main_pain,
                    result.promise_and_mechanism,
                    result.hook,
                    result.status,
                    result.error_message,
                    now_iso,
                ),
            )

    def save_funnel_details(self, result: FunnelDetailsResult) -> None:
        now_iso = utc_now_iso()
        bumps_json = json.dumps(
            [item.model_dump() for item in result.order_bumps],
            ensure_ascii=False,
        )
        with db_session(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO funnel_details (
                    ad_archive_id, sales_page_url, checkout_url, checkout_platform,
                    main_product_name, main_price, currency, order_bumps_json,
                    total_ticket_potential, status, error_message, spied_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(ad_archive_id) DO UPDATE SET
                    sales_page_url = excluded.sales_page_url,
                    checkout_url = excluded.checkout_url,
                    checkout_platform = excluded.checkout_platform,
                    main_product_name = excluded.main_product_name,
                    main_price = excluded.main_price,
                    currency = excluded.currency,
                    order_bumps_json = excluded.order_bumps_json,
                    total_ticket_potential = excluded.total_ticket_potential,
                    status = excluded.status,
                    error_message = excluded.error_message,
                    spied_at = excluded.spied_at
                """,
                (
                    result.ad_archive_id,
                    result.sales_page_url,
                    result.checkout_url,
                    result.checkout_platform,
                    result.main_product_name,
                    result.main_price,
                    result.currency,
                    bumps_json,
                    result.total_ticket_potential,
                    result.status,
                    result.error_message,
                    now_iso,
                ),
            )

    def save_video_analysis(self, result: VideoAnalysisResult) -> None:
        now_iso = utc_now_iso()
        script_json = (
            json.dumps(result.script_structure.model_dump(), ensure_ascii=False)
            if result.script_structure is not None
            else None
        )
        ideas_text = (
            "\n".join(f"- {item}" for item in result.adaptation_ideas_br)
            if isinstance(result.adaptation_ideas_br, list)
            else result.adaptation_ideas_br
        )
        with db_session(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO video_analyses (
                    ad_archive_id, original_language, full_transcript,
                    translated_transcript_pt, hook_0_3s, script_structure_json,
                    creative_format, adaptation_ideas_br, status, error_message, analyzed_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(ad_archive_id) DO UPDATE SET
                    original_language = excluded.original_language,
                    full_transcript = excluded.full_transcript,
                    translated_transcript_pt = excluded.translated_transcript_pt,
                    hook_0_3s = excluded.hook_0_3s,
                    script_structure_json = excluded.script_structure_json,
                    creative_format = excluded.creative_format,
                    adaptation_ideas_br = excluded.adaptation_ideas_br,
                    status = excluded.status,
                    error_message = excluded.error_message,
                    analyzed_at = excluded.analyzed_at
                """,
                (
                    result.ad_archive_id,
                    result.original_language,
                    result.full_transcript,
                    result.translated_transcript_pt,
                    result.hook_0_3s,
                    script_json,
                    result.creative_format,
                    ideas_text,
                    result.status,
                    result.error_message,
                    now_iso,
                ),
            )

    # --- Páginas Favoritas & Snapshots ---

    def add_favorite_page(
        self,
        *,
        page_id: str,
        page_name: str,
        country: str,
        page_url: str | None = None,
    ) -> None:
        now_iso = utc_now_iso()
        with db_session(self.db_path) as conn:
            conn.execute(
                """
                INSERT INTO favorite_pages (page_id, page_name, page_url, country, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(page_id) DO UPDATE SET
                    page_name = excluded.page_name,
                    page_url = COALESCE(excluded.page_url, favorite_pages.page_url),
                    country = excluded.country
                """,
                (page_id, page_name, page_url, country, now_iso),
            )

    def remove_favorite_page(self, page_id: str) -> None:
        with db_session(self.db_path) as conn:
            conn.execute("DELETE FROM favorite_pages WHERE page_id = ?", (page_id,))

    def list_favorite_pages(self) -> list[dict[str, Any]]:
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT f.*,
                       (SELECT active_ads_count FROM page_snapshots s
                        WHERE s.page_id = f.page_id
                        ORDER BY s.timestamp DESC, s.id DESC LIMIT 1) AS latest_active_ads,
                       (SELECT timestamp FROM page_snapshots s
                        WHERE s.page_id = f.page_id
                        ORDER BY s.timestamp DESC, s.id DESC LIMIT 1) AS latest_snapshot_at
                FROM favorite_pages f
                ORDER BY f.created_at DESC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def get_page_snapshots(self, page_id: str) -> list[dict[str, Any]]:
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT page_id, page_name, country, active_ads_count, timestamp
                FROM page_snapshots
                WHERE page_id = ?
                ORDER BY timestamp ASC, id ASC
                """,
                (page_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def list_known_pages(self) -> list[dict[str, Any]]:
        """Lista páginas distintas presentes na tabela ads ordenadas por maior volume de anúncios."""
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT page_id, MAX(page_name) AS page_name,
                       MAX(page_url) AS page_url,
                       MAX(country) AS country,
                       MAX(active_ads_count) AS max_active_ads
                FROM ads
                GROUP BY page_id
                ORDER BY max_active_ads DESC, page_name ASC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def list_checkout_platforms(self) -> list[str]:
        """Lista plataformas de checkout distintas já extraídas."""
        with db_session(self.db_path) as conn:
            rows = conn.execute(
                """
                SELECT DISTINCT checkout_platform
                FROM funnel_details
                WHERE checkout_platform IS NOT NULL AND checkout_platform != ''
                ORDER BY checkout_platform ASC
                """
            ).fetchall()
            return [str(r["checkout_platform"]) for r in rows]

    def get_dashboard_stats(self, min_scaled_score: int = 40) -> dict[str, int]:
        """Retorna métricas globais para o painel HUD de telemetria."""
        with db_session(self.db_path) as conn:
            total_ads = int(conn.execute("SELECT COUNT(*) FROM ads").fetchone()[0])
            scaled_ads = int(
                conn.execute("SELECT COUNT(*) FROM ads WHERE score >= ?", (min_scaled_score,)).fetchone()[0]
            )
            countries_count = int(
                conn.execute("SELECT COUNT(DISTINCT country) FROM ads").fetchone()[0]
            )
            spied_funnels = int(
                conn.execute("SELECT COUNT(*) FROM funnel_details WHERE status = 'success'").fetchone()[0]
            )
            video_analyses = int(
                conn.execute("SELECT COUNT(*) FROM video_analyses WHERE status = 'success'").fetchone()[0]
            )
            favorites = int(conn.execute("SELECT COUNT(*) FROM favorite_pages").fetchone()[0])
        return {
            "total_ads": total_ads,
            "scaled_ads": scaled_ads,
            "countries_count": countries_count,
            "spied_funnels": spied_funnels,
            "video_analyses": video_analyses,
            "favorites": favorites,
        }
