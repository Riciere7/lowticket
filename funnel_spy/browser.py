"""Navegador Playwright otimizado para espionagem de páginas de vendas e checkouts."""

from __future__ import annotations

import re
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from core.config import get_settings
from core.logger import get_logger

logger = get_logger(__name__)

_BLOCKED_RESOURCE_TYPES = {"image", "media", "font"}
_DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class PlaywrightBrowserError(Exception):
    """Erro ao operar o navegador Chromium via Playwright."""


def clean_visible_text(raw_text: str, max_chars: int = 12000) -> str:
    """Normaliza espaços e limita tamanho do texto visível enviado à IA."""
    lines = [re.sub(r"\s+", " ", line).strip() for line in raw_text.splitlines()]
    non_empty = [line for line in lines if line]
    joined = "\n".join(non_empty)
    return joined[:max_chars]


@asynccontextmanager
async def create_spy_context(timeout_ms: int | None = None) -> AsyncIterator[Any]:
    """Abre um BrowserContext Chromium headless bloqueando mídia/imagens/fontes pesadas."""
    try:
        from playwright.async_api import async_playwright
    except ImportError as exc:
        raise PlaywrightBrowserError(
            "Pacote 'playwright' não instalado. Execute: python -m pip install -r requirements.txt"
        ) from exc

    resolved_timeout = timeout_ms or get_settings().funnel_spy_timeout_ms

    async with async_playwright() as p:
        try:
            browser = await p.chromium.launch(headless=True)
        except Exception as exc:
            raise PlaywrightBrowserError(
                f"Falha ao iniciar Chromium (rode 'python -m playwright install chromium'): {exc}"
            ) from exc

        context = await browser.new_context(
            user_agent=_DEFAULT_USER_AGENT,
            locale="pt-BR",
            ignore_https_errors=True,
        )
        context.set_default_timeout(resolved_timeout)

        async def _route_handler(route: Any) -> None:
            if route.request.resource_type in _BLOCKED_RESOURCE_TYPES:
                await route.abort()
            else:
                await route.continue_()

        await context.route("**/*", _route_handler)
        try:
            yield context
        finally:
            await context.close()
            await browser.close()


async def fetch_sales_page_html(
    context: Any,
    url: str,
    *,
    timeout_ms: int | None = None,
) -> tuple[str, str]:
    """Carrega a página de vendas bloqueando mídia pesada e retorna (final_url, html_bruto)."""
    resolved_timeout = timeout_ms or get_settings().funnel_spy_timeout_ms
    page = await context.new_page()
    try:
        await page.goto(url, wait_until="domcontentloaded", timeout=resolved_timeout)
        # Pequena espera para redirects client-side iniciais sem aguardar vídeo
        await page.wait_for_timeout(1200)
        final_url = page.url
        html = await page.content()
        return final_url, html
    finally:
        await page.close()


async def fetch_checkout_visible_text(
    context: Any,
    checkout_url: str,
    *,
    timeout_ms: int | None = None,
) -> tuple[str, str]:
    """Acessa o checkout, aguarda networkidle e extrai texto visível limpo."""
    resolved_timeout = timeout_ms or get_settings().funnel_spy_timeout_ms
    page = await context.new_page()
    try:
        await page.goto(checkout_url, wait_until="domcontentloaded", timeout=resolved_timeout)
        try:
            await page.wait_for_load_state("networkidle", timeout=min(resolved_timeout, 10000))
        except Exception:
            logger.debug("Timeout parcial em networkidle para %s; prosseguindo com DOM atual.", checkout_url)
            await page.wait_for_timeout(1000)

        title = (await page.title()) or ""
        body_text = await page.inner_text("body")
        combined = f"TÍTULO DA PÁGINA: {title}\n\n{body_text}" if title else body_text
        return page.url, clean_visible_text(combined)
    finally:
        await page.close()
