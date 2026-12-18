"""Gerenciamento de conexão e schema SQLite do LowTicket Radar."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from core.config import get_settings
from core.logger import get_logger

logger = get_logger(__name__)

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS ads (
    ad_archive_id TEXT PRIMARY KEY,
    page_id TEXT NOT NULL,
    page_name TEXT NOT NULL,
    page_url TEXT,
    country TEXT NOT NULL,
    start_date TEXT,
    days_active INTEGER NOT NULL DEFAULT 0,
    body_text TEXT,
    link_url TEXT,
    media_type TEXT NOT NULL DEFAULT 'unknown',
    media_url TEXT,
    active_ads_count INTEGER NOT NULL DEFAULT 1,
    eu_total_reach INTEGER,
    search_keyword TEXT,
    ad_library_url TEXT,
    raw_cache_file TEXT,
    score INTEGER NOT NULL DEFAULT 0,
    score_breakdown_json TEXT,
    first_seen_at TEXT NOT NULL,
    last_seen_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_ads_country ON ads(country);
CREATE INDEX IF NOT EXISTS idx_ads_page_id ON ads(page_id);
CREATE INDEX IF NOT EXISTS idx_ads_score ON ads(score DESC);

CREATE TABLE IF NOT EXISTS page_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    page_id TEXT NOT NULL,
    page_name TEXT,
    country TEXT,
    active_ads_count INTEGER NOT NULL,
    timestamp TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_snapshots_page_ts
    ON page_snapshots(page_id, timestamp DESC);

CREATE TABLE IF NOT EXISTS favorite_pages (
    page_id TEXT PRIMARY KEY,
    page_name TEXT NOT NULL,
    page_url TEXT,
    country TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS copy_analyses (
    ad_archive_id TEXT PRIMARY KEY,
    niche TEXT,
    subniche TEXT,
    main_pain TEXT,
    promise_and_mechanism TEXT,
    hook TEXT,
    status TEXT NOT NULL DEFAULT 'success',
    error_message TEXT,
    analyzed_at TEXT NOT NULL,
    FOREIGN KEY (ad_archive_id) REFERENCES ads(ad_archive_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS funnel_details (
    ad_archive_id TEXT PRIMARY KEY,
    sales_page_url TEXT,
    checkout_url TEXT,
    checkout_platform TEXT,
    main_product_name TEXT,
    main_price REAL,
    currency TEXT,
    order_bumps_json TEXT,
    total_ticket_potential REAL,
    status TEXT NOT NULL DEFAULT 'success',
    error_message TEXT,
    spied_at TEXT NOT NULL,
    FOREIGN KEY (ad_archive_id) REFERENCES ads(ad_archive_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS video_analyses (
    ad_archive_id TEXT PRIMARY KEY,
    original_language TEXT,
    full_transcript TEXT,
    translated_transcript_pt TEXT,
    hook_0_3s TEXT,
    script_structure_json TEXT,
    creative_format TEXT,
    adaptation_ideas_br TEXT,
    status TEXT NOT NULL DEFAULT 'success',
    error_message TEXT,
    analyzed_at TEXT NOT NULL,
    FOREIGN KEY (ad_archive_id) REFERENCES ads(ad_archive_id) ON DELETE CASCADE
);
"""


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Abre conexão SQLite com foreign keys e Row factory habilitados."""
    resolved = Path(db_path) if db_path is not None else get_settings().resolved_database_path
    resolved.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(resolved), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn


@contextmanager
def db_session(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    """Context manager transacional para operações no SQLite."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | str | None = None) -> Path:
    """Inicializa todas as tabelas e índices no SQLite."""
    resolved = Path(db_path) if db_path is not None else get_settings().resolved_database_path
    with db_session(resolved) as conn:
        conn.executescript(SCHEMA_SQL)
    logger.info("Banco SQLite inicializado em: %s", resolved)
    return resolved
