"""Bypass de delay em VSL: inspeção de HTML bruto, elementos ocultos e scripts."""

from __future__ import annotations

import re
from bs4 import BeautifulSoup, Tag

from funnel_spy.gateways import (
    extract_gateway_urls_from_text,
    is_checkout_url,
    normalize_candidate_url,
)

_DELAY_CLASS_ID_RE = re.compile(r"(delay|hidden|btn|cta|checkout)", re.IGNORECASE)
_HIDDEN_STYLE_RE = re.compile(
    r"(display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0)",
    re.IGNORECASE,
)
_URL_ATTRS = ("href", "data-href", "data-url", "data-checkout", "data-link", "action")
_ONCLICK_URL_RE = re.compile(r"(https?://[^\s'\"`)]+)", re.IGNORECASE)


def _is_hidden_or_delayed_element(tag: Tag) -> bool:
    if tag.has_attr("hidden"):
        return True
    style = str(tag.get("style") or "")
    if _HIDDEN_STYLE_RE.search(style):
        return True
    tag_id = str(tag.get("id") or "")
    classes = " ".join(tag.get("class") or []) if isinstance(tag.get("class"), list) else str(tag.get("class") or "")
    return bool(_DELAY_CLASS_ID_RE.search(f"{tag_id} {classes}"))


def _extract_urls_from_tag(tag: Tag, base_url: str) -> list[str]:
    urls: list[str] = []
    for attr in _URL_ATTRS:
        val = tag.get(attr)
        if isinstance(val, str):
            norm = normalize_candidate_url(val, base_url)
            if norm:
                urls.append(norm)

    onclick = tag.get("onclick")
    if isinstance(onclick, str):
        for match in _ONCLICK_URL_RE.finditer(onclick.replace("\\/", "/")):
            norm = normalize_candidate_url(match.group(1), base_url)
            if norm:
                urls.append(norm)

    return urls


def find_checkout_urls_in_html(html: str, base_url: str) -> list[str]:
    """
    Localiza URLs de checkout no HTML bruto com prioridade para elementos com delay/ocultos:
    1. Links em elementos ocultos ou com classes/IDs de delay/btn/cta/checkout
    2. Qualquer link/botão/form visível apontando para gateway conhecido
    3. URLs de gateway embutidas em tags <script> ou texto bruto (timers JS / JSON)
    """
    candidates: list[str] = []
    seen: set[str] = set()

    def _add(url: str) -> None:
        if is_checkout_url(url) and url not in seen:
            seen.add(url)
            candidates.append(url)

    if is_checkout_url(base_url):
        _add(base_url)

    soup = BeautifulSoup(html, "lxml")

    # 1. Elementos ocultos ou marcados com delay/btn/cta/checkout
    for tag in soup.find_all(True):
        if not isinstance(tag, Tag):
            continue
        if _is_hidden_or_delayed_element(tag):
            for url in _extract_urls_from_tag(tag, base_url):
                _add(url)
            # Verifica descendentes dentro de containers ocultos (ex: <div class="delay"><a href="...">)
            for child in tag.find_all(["a", "button", "form"]):
                if isinstance(child, Tag):
                    for url in _extract_urls_from_tag(child, base_url):
                        _add(url)

    # 2. Todos os links/botões/forms restantes
    for tag in soup.find_all(["a", "button", "form"]):
        if isinstance(tag, Tag):
            for url in _extract_urls_from_tag(tag, base_url):
                _add(url)

    # 3. Scripts inline e HTML bruto (ex.: setTimeout com window.location ou JSON config)
    for script in soup.find_all("script"):
        script_text = script.string or script.get_text() or ""
        for url in extract_gateway_urls_from_text(script_text, base_url):
            _add(url)

    for url in extract_gateway_urls_from_text(html, base_url):
        _add(url)

    return candidates
