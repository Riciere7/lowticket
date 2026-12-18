"""Testes da Fase 4: gateways, bypass de VSL, Playwright real em servidor local e extração JSON."""

from __future__ import annotations

import functools
import json
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from core.constants import CHECKOUT_GATEWAYS
from database import AdRecord, RadarRepository, init_db
from funnel_spy import (
    CheckoutExtractionPayload,
    CheckoutOrderBumpPayload,
    FunnelSpy,
    detect_gateway_platform,
    find_checkout_urls_in_html,
    is_checkout_url,
)


def test_all_required_gateways_are_recognized() -> None:
    required = [
        "pay.kiwify",
        "pay.hotmart",
        "pay.cakto",
        "pay.kirvano",
        "lastlink",
        "checkout.perfectpay",
        "sun.eduzz",
        "ev.braip",
        "pay.ticto",
        "greenn",
        "yampi",
        "stripe",
        "thrivecart",
        "shopify",
        "systeme.io",
        "gumroad",
        "digistore24",
        "copecart",
        "kajabi",
    ]
    for pattern in required:
        assert is_checkout_url(f"https://{pattern}.com/checkout/123"), f"Não detectou {pattern}"
        assert detect_gateway_platform(f"https://{pattern}.com/checkout/123") is not None
    assert len(CHECKOUT_GATEWAYS) == len(required)


def test_vsl_bypass_extracts_hidden_delayed_and_script_links() -> None:
    html_hidden = """
    <html><body>
      <div id="vsl-player">Assistindo vídeo...</div>
      <div class="delay-wrapper" style="display: none;">
        <a id="cta-btn" href="https://pay.kiwify.com.br/oferta123">COMPRAR AGORA</a>
      </div>
    </body></html>
    """
    urls = find_checkout_urls_in_html(html_hidden, "https://vendas.exemplo.com/vsl")
    assert urls == ["https://pay.kiwify.com.br/oferta123"]

    html_script = """
    <html><body>
      <button class="btn-checkout" data-url="https://pay.cakto.com.br/xyz999">Quero</button>
      <script>
        setTimeout(function() {
          window.checkoutLink = "https:\\/\\/systeme.io\\/checkout\\/abc";
        }, 600000);
      </script>
    </body></html>
    """
    urls_script = find_checkout_urls_in_html(html_script, "https://vendas.exemplo.com/vsl2")
    assert "https://pay.cakto.com.br/xyz999" in urls_script
    assert "https://systeme.io/checkout/abc" in urls_script


class _FakeGeminiCheckoutClient:
    def generate_json(self, **kwargs):  # type: ignore[no-untyped-def]
        prompt = kwargs.get("prompt", "")
        assert "Pack Organização" in prompt
        return CheckoutExtractionPayload(
            checkout_platform="Kiwify",
            main_product_name="Pack Organização Digital",
            main_price=19.90,
            currency="BRL",
            order_bumps=[
                CheckoutOrderBumpPayload(
                    name="Planilha Financeira",
                    price=9.90,
                    description="Controle de gastos mensal",
                )
            ],
            total_ticket_potential=29.80,
        )


def test_funnel_spy_end_to_end_with_local_playwright_server(tmp_path: Path) -> None:
    # Servidor HTTP local simulando Página VSL (com botão oculto) -> Checkout local
    site_dir = tmp_path / "site"
    site_dir.mkdir()

    handler = functools.partial(SimpleHTTPRequestHandler, directory=str(site_dir))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        checkout_url = f"http://127.0.0.1:{port}/pay.kiwify/checkout.html"
        (site_dir / "pay.kiwify").mkdir()
        (site_dir / "pay.kiwify" / "checkout.html").write_text(
            """
            <html>
              <head><meta charset="utf-8"><title>Checkout Kiwify</title></head>
              <body>
                <h1>Pack Organização Digital</h1>
                <p>Valor: R$ 19,90</p>
                <div>Order Bump: Adicione Planilha Financeira por apenas R$ 9,90</div>
              </body>
            </html>
            """,
            encoding="utf-8",
        )
        (site_dir / "vsl.html").write_text(
            f"""
            <html>
              <head><meta charset="utf-8"><title>VSL Oferta</title></head>
              <body>
                <p>Assista ao vídeo até o final</p>
                <div id="delayed-cta" style="display: none;">
                  <a href="{checkout_url}">QUERO ACESSO IMEDIATO</a>
                </div>
              </body>
            </html>
            """,
            encoding="utf-8",
        )

        db_file = tmp_path / "spy.db"
        init_db(db_file)
        repo = RadarRepository(db_file)
        repo.upsert_ad(
            AdRecord(
                ad_archive_id="ad_spy_1",
                page_id="p_spy",
                page_name="Ofertas BR",
                country="BR",
                days_active=18,
                active_ads_count=25,
                body_text="Por apenas R$ 19,90",
                link_url=f"http://127.0.0.1:{port}/vsl.html",
            )
        )

        spy = FunnelSpy(
            ai_client=_FakeGeminiCheckoutClient(),  # type: ignore[arg-type]
            repository=repo,
            max_concurrency=3,
            timeout_ms=10000,
        )
        res = spy.spy_offer_sync("ad_spy_1")

        assert res.status == "success"
        assert res.checkout_platform == "Kiwify"
        assert res.main_product_name == "Pack Organização Digital"
        assert res.main_price == 19.90
        assert res.total_ticket_potential == 29.80
        assert len(res.order_bumps) == 1

        saved = repo.get_ad("ad_spy_1")
        assert saved is not None
        assert saved["funnel_status"] == "success"
        bumps = json.loads(saved["order_bumps_json"])
        assert bumps[0]["name"] == "Planilha Financeira"
    finally:
        server.shutdown()
        server.server_close()
