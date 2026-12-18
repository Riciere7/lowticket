"""Módulo de download, extração de áudio e análise de criativos em vídeo."""

from video_analyzer.analyzer import (
    ScriptStructurePayload,
    VideoAnalysisPayload,
    VideoAnalyzer,
)
from video_analyzer.audio import (
    AudioExtractionError,
    FFmpegNotFoundError,
    extract_light_audio,
    find_ffmpeg_binary,
)
from video_analyzer.downloader import VideoDownloadError, download_ad_video

__all__ = [
    "AudioExtractionError",
    "FFmpegNotFoundError",
    "ScriptStructurePayload",
    "VideoAnalysisPayload",
    "VideoAnalyzer",
    "VideoDownloadError",
    "download_ad_video",
    "extract_light_audio",
    "find_ffmpeg_binary",
]
