"""Módulo de banco de dados SQLite e motor de validação de escala."""

from database.connection import db_session, get_connection, init_db
from database.models import (
    AdRecord,
    CopyAnalysisResult,
    FunnelDetailsResult,
    OrderBumpItem,
    PageSnapshot,
    ScriptStructure,
    VideoAnalysisResult,
)
from database.repository import RadarRepository
from database.scorer import (
    ScoreBreakdown,
    calculate_offer_score,
    has_known_checkout_domain,
    has_low_ticket_price_anchor,
)

__all__ = [
    "AdRecord",
    "CopyAnalysisResult",
    "FunnelDetailsResult",
    "OrderBumpItem",
    "PageSnapshot",
    "RadarRepository",
    "ScoreBreakdown",
    "ScriptStructure",
    "VideoAnalysisResult",
    "calculate_offer_score",
    "db_session",
    "get_connection",
    "has_known_checkout_domain",
    "has_low_ticket_price_anchor",
    "init_db",
]
