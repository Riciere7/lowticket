"""Logging padronizado para todos os módulos do LowTicket Radar."""

import logging
import sys
from core.config import get_settings

_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def get_logger(name: str) -> logging.Logger:
    """Cria ou retorna um logger configurado com saída para stdout."""
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter(_LOG_FORMAT, datefmt=_DATE_FORMAT))
        logger.addHandler(handler)
        logger.propagate = False

    level_name = get_settings().log_level.upper()
    level = getattr(logging, level_name, logging.INFO)
    logger.setLevel(level)
    return logger
