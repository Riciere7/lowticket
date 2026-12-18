"""Orquestrador do Funnel Spy (Etapa A: achar checkout + Etapa B: extrair oferta/bumps)."""

from __future__ import annotations

import asyncio
import concurrent.futures
import sys
from typing import Any, Coroutine, TypeVar

from pydantic import BaseModel, Field

from core.ai_client import AIClientError, GeminiClient
from core.config import get_settings
from core.logger import get_logger
from database.models import FunnelDetailsResult, OrderBumpItem
from database.repository import RadarRepository
from funnel_spy.browser import (
    PlaywrightBrowserError,
    create_spy_context,
    fetch_checkout_visible_text,
    fetch_sales_page_html,
)
from funnel_spy.gateways import detect_gateway_platform, is_checkout_url
from funnel_spy.vsl_bypass import find_checkout_urls_in_html

logger = get_logger(__name__)


class CheckoutOrderBumpPayload(BaseModel):
    name: str = Field(..., description="Nome do order bump")
    price: float | None = Field(default=None, description="Preço numérico do order bump")
    description: str | None = Field(default=None, description="Resumo breve da proposta do order bump")


class CheckoutExtractionPayload(BaseModel):
    """Schema estrito esperado do Gemini para dados do checkout."""

    checkout_platform: str = Field(..., description="Plataforma de checkout identificada")
    main_product_name: str = Field(..., description="Nome do produto principal")
    main_price: float | None = Field(default=None, description="Preço numérico do produto principal")
    currency: str | None = Field(default=None, description="Moeda (BRL, EUR, GBP, USD)")
    order_bumps: list[CheckoutOrderBumpPayload] = Field(
        default_factory=list,
        description="Lista de order bumps encontrados no checkout",
    )
    total_ticket_potential: float | None = Field(
        default=None,
        description="Soma do preço principal + todos os order bumps",
    )


_CHECKOUT_SYSTEM_INSTRUCTION = (
    "Você é um analista sênior de funis e checkouts low ticket (Brasil e Europa). "
    "Extraia com precisão o produto principal, preço, moeda e TODOS os order bumps exibidos no texto do checkout. "
    "Não invente valores que não existam no texto. Retorne estritamente JSON válido conforme o schema."
)


class FunnelSpy:
    """Espião assíncrono de páginas de vendas, VSLs com delay e checkouts."""

    def __init__(
        self,
        *,
        ai_client: GeminiClient | None = None,
        repository: RadarRepository | None = None,
        max_concurrency: int | None = None,
        timeout_ms: int | None = None,
    ) -> None:
        settings = get_settings()
        self.ai_client = ai_client or GeminiClient()
        self.repository = repository or RadarRepository()
        self.max_concurrency = min(max_concurrency or settings.funnel_spy_concurrency, 3)
        self.timeout_ms = timeout_ms or settings.funnel_spy_timeout_ms

    async def _spy_single_with_context(self, context: Any, ad: dict[str, Any]) -> FunnelDetailsResult:
        ad_id = ad["ad_archive_id"]
        link_url = (ad.get("link_url") or "").strip()
        if not link_url:
            res = FunnelDetailsResult(
                ad_archive_id=ad_id,
                status="failed",
                error_message="Anúncio não possui link_url para espionagem.",
            )
            self.repository.save_funnel_details(res)
            return res

        sales_page_url = link_url
        checkout_url: str | None = None

        try:
            # Etapa A: localizar URL de checkout
            if is_checkout_url(link_url):
                checkout_url = link_url
                logger.info("[%s] link_url já é checkout direto: %s", ad_id, checkout_url)
            else:
                final_url, html = await fetch_sales_page_html(
                    context,
                    link_url,
                    timeout_ms=self.timeout_ms,
                )
                sales_page_url = final_url
                if is_checkout_url(final_url):
                    checkout_url = final_url
                else:
                    candidates = find_checkout_urls_in_html(html, final_url)
                    checkout_url = candidates[0] if candidates else None

            if not checkout_url:
                res = FunnelDetailsResult(
                    ad_archive_id=ad_id,
                    sales_page_url=sales_page_url,
                    status="no_checkout_found",
                    error_message="Nenhum gateway de checkout conhecido encontrado na página/HTML.",
                )
                self.repository.save_funnel_details(res)
                logger.warning("[%s] Checkout não localizado em %s", ad_id, sales_page_url)
                return res

            # Etapa B: abrir checkout e extrair dados via IA
            final_checkout_url, visible_text = await fetch_checkout_visible_text(
                context,
                checkout_url,
                timeout_ms=self.timeout_ms,
            )
            detected_platform = detect_gateway_platform(final_checkout_url) or detect_gateway_platform(checkout_url)

            prompt = (
                f"URL do Checkout: {final_checkout_url}\n"
                f"Plataforma detectada pela URL: {detected_platform or 'Desconhecida'}\n\n"
                f"TEXTO VISÍVEL DO CHECKOUT:\n{visible_text}\n\n"
                "Extraia checkout_platform, main_product_name, main_price, currency, "
                "order_bumps (name, price, description) e total_ticket_potential."
            )

            extracted = await asyncio.to_thread(
                self.ai_client.generate_json,
                prompt=prompt,
                response_schema=CheckoutExtractionPayload,
                system_instruction=_CHECKOUT_SYSTEM_INSTRUCTION,
            )
            assert isinstance(extracted, CheckoutExtractionPayload)

            bumps = [
                OrderBumpItem(name=b.name, price=b.price, description=b.description)
                for b in extracted.order_bumps
            ]
            computed_total = extracted.total_ticket_potential
            if computed_total is None and extracted.main_price is not None:
                computed_total = round(
                    extracted.main_price + sum(b.price or 0.0 for b in bumps),
                    2,
                )

            res = FunnelDetailsResult(
                ad_archive_id=ad_id,
                sales_page_url=sales_page_url,
                checkout_url=final_checkout_url,
                checkout_platform=detected_platform or extracted.checkout_platform,
                main_product_name=extracted.main_product_name,
                main_price=extracted.main_price,
                currency=extracted.currency,
                order_bumps=bumps,
                total_ticket_potential=computed_total,
                status="success",
            )
            self.repository.save_funnel_details(res)
            logger.info(
                "[%s] Checkout extraído (%s): %s | Ticket potencial: %s %s",
                ad_id,
                res.checkout_platform,
                res.main_product_name,
                res.currency or "",
                res.total_ticket_potential,
            )
            return res

        except (AIClientError, PlaywrightBrowserError) as exc:
            logger.error("[%s] Erro no Funnel Spy: %s", ad_id, exc)
            res = FunnelDetailsResult(
                ad_archive_id=ad_id,
                sales_page_url=sales_page_url,
                checkout_url=checkout_url,
                checkout_platform=detect_gateway_platform(checkout_url),
                status="failed",
                error_message=str(exc),
            )
            self.repository.save_funnel_details(res)
            return res
        except Exception as exc:
            logger.error("[%s] Falha ao espionar funil (%s): %s", ad_id, link_url, exc)
            res = FunnelDetailsResult(
                ad_archive_id=ad_id,
                sales_page_url=sales_page_url,
                checkout_url=checkout_url,
                checkout_platform=detect_gateway_platform(checkout_url),
                status="failed",
                error_message=str(exc),
            )
            self.repository.save_funnel_details(res)
            return res

    async def spy_batch(self, ad_archive_ids: list[str]) -> list[FunnelDetailsResult]:
        """Espiona uma lista de ofertas respeitando concorrência máxima de 3 páginas."""
        ads: list[dict[str, Any]] = []
        for ad_id in ad_archive_ids:
            ad = self.repository.get_ad(ad_id)
            if ad:
                ads.append(ad)
            else:
                logger.warning("Anúncio %s não encontrado para Funnel Spy.", ad_id)

        if not ads:
            return []

        semaphore = asyncio.Semaphore(self.max_concurrency)
        async with create_spy_context(timeout_ms=self.timeout_ms) as context:
            async def _worker(ad_row: dict[str, Any]) -> FunnelDetailsResult:
                async with semaphore:
                    return await self._spy_single_with_context(context, ad_row)

            results = await asyncio.gather(*(_worker(row) for row in ads))
            return list(results)

    async def spy_offer(self, ad_archive_id: str) -> FunnelDetailsResult:
        """Espiona uma única oferta por ad_archive_id."""
        results = await self.spy_batch([ad_archive_id])
        if not results:
            raise ValueError(f"Anúncio {ad_archive_id} não encontrado no banco de dados.")
        return results[0]

    def spy_offer_sync(self, ad_archive_id: str) -> FunnelDetailsResult:
        """Wrapper síncrono seguro para uso no Streamlit, CLI ou scripts."""
        return _run_coro_safely(self.spy_offer(ad_archive_id))

    def spy_batch_sync(self, ad_archive_ids: list[str]) -> list[FunnelDetailsResult]:
        """Wrapper síncrono em lote seguro para uso no Streamlit, CLI ou scripts."""
        return _run_coro_safely(self.spy_batch(ad_archive_ids))


_T = TypeVar("_T")


def _run_coro_safely(coro: Coroutine[Any, Any, _T]) -> _T:
    """Executa corrotina Playwright com ProactorEventLoop no Windows mesmo dentro de loops ativos (Streamlit)."""
    def _runner() -> _T:
        if sys.platform == "win32":
            return asyncio.run(coro, loop_factory=asyncio.ProactorEventLoop)
        return asyncio.run(coro)

    try:
        asyncio.get_running_loop()
        in_running_loop = True
    except RuntimeError:
        in_running_loop = False

    if in_running_loop or sys.platform == "win32":
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(_runner).result()
    return _runner()

    def spy_pending_offers_sync(self, *, min_score: int | None = None, limit: int = 20) -> list[FunnelDetailsResult]:
        """Espiona ofertas elegíveis por score que ainda não tiveram checkout extraído."""
        threshold = min_score if min_score is not None else get_settings().min_score_for_spy
        offers = self.repository.query_offers(min_score=threshold, limit=500)
        pending_ids = [
            o["ad_archive_id"]
            for o in offers
            if o.get("funnel_status") != "success" and (o.get("link_url") or "").strip()
        ][:limit]
        return self.spy_batch_sync(pending_ids)
