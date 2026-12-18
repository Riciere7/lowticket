"""Detecção de domínios e plataformas de checkout BR e Europa."""

from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse

from core.constants import CHECKOUT_GATEWAYS

_URL_REGEX = re.compile(r"https?://[^\s\"'<>`\\]+", re.IGNORECASE)


def detect_gateway_platform(url: str | None) -> str | None:
    """Retorna o nome da plataforma de checkout se a URL corresponder a um gateway conhecido."""
    if not url:
        return None
    lowered = url.lower()
    for pattern, platform in CHECKOUT_GATEWAYS:
        if pattern in lowered:
            return platform
    return None


def is_checkout_url(url: str | None) -> bool:
    """Indica se a URL pertence a um gateway de checkout reconhecido."""
    return detect_gateway_platform(url) is not None


def normalize_candidate_url(raw_url: str, base_url: str) -> str | None:
    """Limpa escapes comuns de HTML/JS e resolve URLs relativas contra base_url."""
    cleaned = raw_url.strip().rstrip(".,;)\"'")
    cleaned = cleaned.replace("\\/", "/")
    if not cleaned or cleaned.startswith(("javascript:", "mailto:", "tel:", "#")):
        return None
    resolved = urljoin(base_url, cleaned)
    parsed = urlparse(resolved)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None
    return resolved


def extract_gateway_urls_from_text(text: str, base_url: str) -> list[str]:
    """Extrai URLs de gateways conhecidos presentes em strings HTML/JS brutas."""
    found: list[str] = []
    seen: set[str] = set()
    for match in _URL_REGEX.finditer(text.replace("\\/", "/")):
        candidate = normalize_candidate_url(match.group(0), base_url)
        if candidate and is_checkout_url(candidate) and candidate not in seen:
            seen.add(candidate)
            found.append(candidate)
    return found
