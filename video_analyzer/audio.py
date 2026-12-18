"""Extração de áudio leve via FFmpeg para análise econômica com Gemini."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

from core.logger import get_logger

logger = get_logger(__name__)


class FFmpegNotFoundError(Exception):
    """Binário ffmpeg não encontrado no sistema."""


class AudioExtractionError(Exception):
    """Erro ao extrair faixa de áudio do vídeo (ex: vídeo sem áudio ou corrompido)."""


def find_ffmpeg_binary() -> str:
    """Localiza o binário ffmpeg completo no PATH do sistema."""
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg

    raise FFmpegNotFoundError(
        "FFmpeg não encontrado no PATH. Instale o FFmpeg (ex: winget install Gyan.FFmpeg) "
        "e garanta que 'ffmpeg' esteja disponível no terminal."
    )


def extract_light_audio(
    video_path: Path | str,
    *,
    output_format: str = "mp3",
    bitrate: str = "48k",
) -> Path:
    """Extrai áudio mono leve (.mp3 ou .ogg) a partir de um vídeo usando ffmpeg."""
    src = Path(video_path)
    if not src.exists():
        raise AudioExtractionError(f"Vídeo de origem não encontrado: {src}")

    ext = output_format.lower().lstrip(".")
    if ext not in {"mp3", "ogg"}:
        raise ValueError("output_format deve ser 'mp3' ou 'ogg'.")

    ffmpeg_bin = find_ffmpeg_binary()
    audio_path = src.with_suffix(f".{ext}")

    codec = "libmp3lame" if ext == "mp3" else "libopus"
    cmd = [
        ffmpeg_bin,
        "-y",
        "-i",
        str(src),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-b:a",
        bitrate,
        "-c:a",
        codec,
        str(audio_path),
    ]

    logger.info("Extraindo áudio leve (%s) de %s...", ext, src.name)
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0 or not audio_path.exists() or audio_path.stat().st_size == 0:
        audio_path.unlink(missing_ok=True)
        stderr_tail = (proc.stderr or "").strip()[-400:]
        raise AudioExtractionError(
            f"Falha ao extrair áudio via ffmpeg (código {proc.returncode}): {stderr_tail}"
        )

    return audio_path
