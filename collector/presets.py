"""Presets de países e palavras-chave por idioma/região para mineração."""

from __future__ import annotations

from core.constants import SUPPORTED_COUNTRIES

KEYWORD_PRESETS: dict[str, list[str]] = {
    "PT-BR / PT": [
        "por apenas 19,90",
        "R$ 27",
        "acesso imediato",
        "pack de atividades",
        "pay.kiwify",
        "pay.cakto",
        "€ 9",
        "€ 19",
    ],
    "ES": [
        "solo hoy",
        "acceso inmediato",
        "por solo 9€",
        "19€",
        "guía práctica",
        "plantilla",
    ],
    "ES-LATAM": [
        "solo hoy",
        "acceso inmediato",
        "por solo $9",
        "por solo $19",
        "guía práctica",
        "plantilla",
        "pay.hotmart",
    ],
    "EN (UK/EU)": [
        "instant access",
        "only £9",
        "only €19",
        "digital guide",
        "bundle",
    ],
    "EN (US/Tier-1)": [
        "instant access",
        "only $9",
        "only $17",
        "only $27",
        "digital guide",
        "template bundle",
    ],
    "FR": [
        "accès immédiat",
        "seulement 19€",
        "guide pratique",
    ],
    "DE": [
        "sofortiger Zugang",
        "nur 19€",
        "digitaler Leitfaden",
        "Vorlage",
        "Bundle",
    ],
    "IT": [
        "accesso immediato",
        "solo oggi",
        "solo 19€",
        "guida pratica",
        "modello",
    ],
    "NL": [
        "direct toegang",
        "slechts €19",
        "digitale gids",
        "sjabloon",
    ],
}

COUNTRY_DEFAULT_PRESET: dict[str, str] = {
    "BR": "PT-BR / PT",
    "PT": "PT-BR / PT",
    "ES": "ES",
    "FR": "FR",
    "BE": "FR",
    "DE": "DE",
    "AT": "DE",
    "CH": "DE",
    "IT": "IT",
    "NL": "NL",
    "GB": "EN (UK/EU)",
    "IE": "EN (UK/EU)",
    "PL": "EN (UK/EU)",
    "SE": "EN (UK/EU)",
    "DK": "EN (UK/EU)",
    "NO": "EN (UK/EU)",
    "FI": "EN (UK/EU)",
    "RO": "EN (UK/EU)",
    "GR": "EN (UK/EU)",
    "CZ": "EN (UK/EU)",
    "MX": "ES-LATAM",
    "CO": "ES-LATAM",
    "AR": "ES-LATAM",
    "CL": "ES-LATAM",
    "PE": "ES-LATAM",
    "UY": "ES-LATAM",
    "US": "EN (US/Tier-1)",
    "CA": "EN (US/Tier-1)",
    "AU": "EN (US/Tier-1)",
    "NZ": "EN (US/Tier-1)",
}


def get_presets_for_countries(countries: list[str]) -> list[str]:
    """Retorna lista deduplicada de keywords sugeridas para os países informados."""
    seen: set[str] = set()
    result: list[str] = []
    for country in countries:
        group = COUNTRY_DEFAULT_PRESET.get(country.upper())
        if not group:
            continue
        for kw in KEYWORD_PRESETS.get(group, []):
            if kw not in seen:
                seen.add(kw)
                result.append(kw)
    return result


def validate_countries(countries: list[str]) -> list[str]:
    """Normaliza e valida códigos de países suportados."""
    normalized = [c.strip().upper() for c in countries if c.strip()]
    invalid = [c for c in normalized if c not in SUPPORTED_COUNTRIES]
    if invalid:
        raise ValueError(
            f"Países não suportados: {', '.join(invalid)}. "
            f"Suportados: {', '.join(SUPPORTED_COUNTRIES)}"
        )
    return list(dict.fromkeys(normalized))
