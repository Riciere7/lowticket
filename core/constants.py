"""Constantes compartilhadas entre coleta, score e espionagem de funil."""

# Gateways de pagamento BR, LATAM, EUA e Europa reconhecidos no score e no Funnel Spy
CHECKOUT_GATEWAYS: tuple[tuple[str, str], ...] = (
    ("pay.kiwify", "Kiwify"),
    ("pay.hotmart", "Hotmart"),
    ("pay.cakto", "Cakto"),
    ("pay.kirvano", "Kirvano"),
    ("lastlink", "Lastlink"),
    ("checkout.perfectpay", "PerfectPay"),
    ("sun.eduzz", "Eduzz"),
    ("ev.braip", "Braip"),
    ("pay.ticto", "Ticto"),
    ("greenn", "Greenn"),
    ("yampi", "Yampi"),
    ("stripe", "Stripe"),
    ("thrivecart", "ThriveCart"),
    ("shopify", "Shopify"),
    ("systeme.io", "Systeme.io"),
    ("gumroad", "Gumroad"),
    ("digistore24", "Digistore24"),
    ("copecart", "CopeCart"),
    ("kajabi", "Kajabi"),
)

# Países suportados na Meta Ad Library (BR, Europa, LATAM, América do Norte e Oceania)
SUPPORTED_COUNTRIES: dict[str, str] = {
    # Originais (BR + Europa principal)
    "BR": "Brasil",
    "PT": "Portugal",
    "ES": "Espanha",
    "FR": "França",
    "DE": "Alemanha",
    "IT": "Itália",
    "GB": "Reino Unido",
    "NL": "Países Baixos",
    # Europa adicional
    "AT": "Áustria",
    "BE": "Bélgica",
    "CH": "Suíça",
    "IE": "Irlanda",
    "PL": "Polônia",
    "SE": "Suécia",
    "DK": "Dinamarca",
    "NO": "Noruega",
    "FI": "Finlândia",
    "RO": "Romênia",
    "GR": "Grécia",
    "CZ": "República Tcheca",
    # LATAM
    "MX": "México",
    "CO": "Colômbia",
    "AR": "Argentina",
    "CL": "Chile",
    "PE": "Peru",
    "UY": "Uruguai",
    # América do Norte & Oceania (Tier-1)
    "US": "Estados Unidos",
    "CA": "Canadá",
    "AU": "Austrália",
    "NZ": "Nova Zelândia",
}
