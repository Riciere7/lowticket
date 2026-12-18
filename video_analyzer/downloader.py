"""Download de criativos em vídeo para cache local (requests + fallback yt-dlp)."""

from __future__ import annotations

from pathlib import Path
import requests

from core.config import get_settings
from core.logger import get_logger

logger = get_logger(__name__)

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


class VideoDownloadError(Exception):
    """Falha ao baixar o arquivo de vídeo do criativo (ex: URL expirada ou bloqueada)."""


def _download_via_requests(url: str, dest_path: Path, timeout_s: int = 45) -> Path:
    headers = {"User-Agent": _USER_AGENT}
    with requests.get(url, headers=headers, stream=True, timeout=timeout_s) as resp:
        if resp.status_code in (401, 403, 404, 410):
            raise VideoDownloadError(
                f"URL de vídeo expirada ou inacessível (HTTP {resp.status_code})."
            )
        resp.raise_for_status()

        content_type = (resp.headers.get("Content-Type") or "").lower()
        if "text/html" in content_type:
            raise VideoDownloadError(
                "A URL retornou HTML em vez de fluxo de vídeo; tentando fallback yt-dlp."
            )

        with dest_path.open("wb") as fh:
            for chunk in resp.iter_content(chunk_size=1024 * 64):
                if chunk:
                    fh.write(chunk)

    if dest_path.stat().st_size == 0:
        dest_path.unlink(missing_ok=True)
        raise VideoDownloadError("Arquivo de vídeo baixado está vazio.")
    return dest_path


def _download_via_ytdlp(url: str, dest_path: Path) -> Path:
    try:
        import yt_dlp
    except ImportError as exc:
        raise VideoDownloadError(
            "yt-dlp não instalado para fallback de download."
        ) from exc

    outtmpl = str(dest_path.with_suffix(".%(ext)s"))
    ydl_opts = {
        "format": "mp4/best[ext=mp4]/best",
        "outtmpl": outtmpl,
        "quiet": True,
        "no_warnings": True,
        "merge_output_format": "mp4",
    }
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([url])
    except Exception as exc:
        raise VideoDownloadError(f"Falha no download via yt-dlp: {exc}") from exc

    if dest_path.exists() and dest_path.stat().st_size > 0:
        return dest_path

    # Caso yt-dlp tenha salvo com outra extensão antes do merge
    candidates = sorted(dest_path.parent.glob(f"{dest_path.stem}.*"))
    for cand in candidates:
        if cand.suffix.lower() in {".mp4", ".webm", ".mkv", ".mov"} and cand.stat().st_size > 0:
            if cand != dest_path:
                cand.replace(dest_path)
            return dest_path

    raise VideoDownloadError("yt-dlp concluiu sem gerar arquivo de vídeo válido.")


def download_ad_video(
    media_url: str,
    ad_archive_id: str,
    *,
    output_dir: Path | None = None,
) -> Path:
    """Baixa o criativo em cache/videos/{ad_archive_id}.mp4 usando requests ou yt-dlp."""
    if not media_url or not media_url.strip():
        raise VideoDownloadError("Anúncio não possui media_url para download.")

    target_dir = output_dir or get_settings().cache_videos_dir
    target_dir.mkdir(parents=True, exist_ok=True)
    dest_path = target_dir / f"{ad_archive_id}.mp4"

    if dest_path.exists() and dest_path.stat().st_size > 0:
        logger.info("[%s] Reutilizando vídeo em cache: %s", ad_archive_id, dest_path)
        return dest_path

    logger.info("[%s] Baixando vídeo de %s", ad_archive_id, media_url)
    try:
        return _download_via_requests(media_url, dest_path)
    except Exception as req_exc:
        logger.warning("[%s] Download direto falhou (%s). Tentando yt-dlp...", ad_archive_id, req_exc)
        dest_path.unlink(missing_ok=True)
        try:
            return _download_via_ytdlp(media_url, dest_path)
        except Exception as ytdlp_exc:
            raise VideoDownloadError(
                f"Não foi possível baixar o vídeo (direto: {req_exc} | yt-dlp: {ytdlp_exc})"
            ) from ytdlp_exc
