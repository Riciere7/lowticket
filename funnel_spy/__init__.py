"""Módulo de espionagem de funil, bypass de VSL e extração de checkouts/order bumps."""

from funnel_spy.gateways import detect_gateway_platform, is_checkout_url
from funnel_spy.spy import CheckoutExtractionPayload, CheckoutOrderBumpPayload, FunnelSpy
from funnel_spy.vsl_bypass import find_checkout_urls_in_html

__all__ = [
    "CheckoutExtractionPayload",
    "CheckoutOrderBumpPayload",
    "FunnelSpy",
    "detect_gateway_platform",
    "find_checkout_urls_in_html",
    "is_checkout_url",
]
