"""Motor determinístico de pontuação (Score) para validação de escala de ofertas."""

from __future__ import annotations

import re
from dataclasses import dataclass

from core.constants import CHECKOUT_GATEWAYS

_BRL_PATTERN = re.compile(
    r"(?:R\$\s*|BRL\s*)(\d{1,4}(?:[.,]\d{1,2})?)|(\d{1,4}(?:[.,]\d{1,2})?)\s*(?:reais|BRL)(?!\w)",
    re.IGNORECASE,
)
_EUR_GBP_USD_PATTERN = re.compile(
    r"(?:[€£]\s*|(?<![A-Za-z])(?:USD|US\$|\$)\s*|(?:EUR|GBP)\s*)(\d{1,4}(?:[.,]\d{1,2})?)"
    r"|(\d{1,4}(?:[.,]\d{1,2})?)\s*(?:[€£]|(?:EUR|GBP|USD)(?!\w))",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ScoreBreakdown:
    """Detalhamento dos pontos atribuídos a uma oferta."""

    longevity_points: int = 0
    active_ads_points: int = 0
    snapshot_growth_points: int = 0
    low_ticket_anchor_points: int = 0
    checkout_domain_points: int = 0
    eu_reach_points: int = 0

    @property
    def total(self) -> int:
        return (
            self.longevity_points
            + self.active_ads_points
            + self.snapshot_growth_points
            + self.low_ticket_anchor_points
            + self.checkout_domain_points
            + self.eu_reach_points
        )

    def to_dict(self) -> dict[str, int]:
        return {
            "longevity_points": self.longevity_points,
            "active_ads_points": self.active_ads_points,
            "snapshot_growth_points": self.snapshot_growth_points,
            "low_ticket_anchor_points": self.low_ticket_anchor_points,
            "checkout_domain_points": self.checkout_domain_points,
            "eu_reach_points": self.eu_reach_points,
            "total": self.total,
        }


def _parse_number(raw: str) -> float | None:
    normalized = raw.replace(",", ".").strip()
    try:
        return float(normalized)
    except ValueError:
        return None


def has_low_ticket_price_anchor(text: str | None) -> bool:
    """Detecta menção de preço low ticket (até R$ 97 ou até 47 EUR/GBP/USD)."""
    if not text:
        return False

    for match in _BRL_PATTERN.finditer(text):
        raw_val = match.group(1) or match.group(2)
        if raw_val:
            val = _parse_number(raw_val)
            if val is not None and 0 < val <= 97.0:
                return True

    for match in _EUR_GBP_USD_PATTERN.finditer(text):
        raw_val = match.group(1) or match.group(2)
        if raw_val:
            val = _parse_number(raw_val)
            if val is not None and 0 < val <= 47.0:
                return True

    return False


def has_known_checkout_domain(url: str | None) -> bool:
    """Verifica se a URL de destino pertence a um gateway de checkout conhecido."""
    if not url:
        return False
    lowered = url.lower()
    return any(pattern in lowered for pattern, _ in CHECKOUT_GATEWAYS)


def calculate_offer_score(
    *,
    days_active: int,
    active_ads_count: int,
    body_text: str | None = None,
    link_url: str | None = None,
    eu_total_reach: int | None = None,
    snapshot_delta: int = 0,
) -> ScoreBreakdown:
    """
    Calcula o score de escala da oferta conforme regras de negócio:
    - Ativo > 7 dias (+15), > 15 dias (+25), > 30 dias (+40)
    - Página com > 20 anúncios ativos (+20)
    - Crescimento positivo entre dois snapshots (+15)
    - Âncora de preço low ticket (+15) e/ou domínio de checkout conhecido (+10)
    - Alto alcance na UE: >= 10.000 (+10), >= 50.000 (+20)
    """
    longevity = 0
    if days_active > 30:
        longevity = 40
    elif days_active > 15:
        longevity = 25
    elif days_active > 7:
        longevity = 15

    active_ads_pts = 20 if active_ads_count > 20 else 0
    growth_pts = 15 if snapshot_delta > 0 else 0

    price_pts = 15 if has_low_ticket_price_anchor(body_text) else 0
    domain_pts = 10 if has_known_checkout_domain(link_url) else 0

    eu_pts = 0
    if eu_total_reach is not None:
        if eu_total_reach >= 50_000:
            eu_pts = 20
        elif eu_total_reach >= 10_000:
            eu_pts = 10

    return ScoreBreakdown(
        longevity_points=longevity,
        active_ads_points=active_ads_pts,
        snapshot_growth_points=growth_pts,
        low_ticket_anchor_points=price_pts,
        checkout_domain_points=domain_pts,
        eu_reach_points=eu_pts,
    )
