"""Testes da Fase 5: download de vídeo, extração ffmpeg, fallback, cleanup e persistência."""

from __future__ import annotations

import functools
import json
import subprocess
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from database import AdRecord, RadarRepository, init_db
from video_analyzer import (
    FFmpegNotFoundError,
    ScriptStructurePayload,
    VideoAnalysisPayload,
    VideoAnalyzer,
    extract_light_audio,
)


class _FakeGeminiVideoClient:
    def __init__(self) -> None:
        self.received_mime: str | None = None
        self.received_file_size: int = 0

    def analyze_media_json(self, **kwargs):  # type: ignore[no-untyped-def]
        file_path = Path(kwargs["file_path"])
        self.received_mime = kwargs.get("mime_type")
        self.received_file_size = file_path.stat().st_size
        return VideoAnalysisPayload(
            original_language="en",
            full_transcript="Stop wasting time on spreadsheets.",
            translated_transcript_pt="Pare de perder tempo com planilhas.",
            hook_0_3s="Stop wasting time... (interrompe padrão com dor imediata)",
            script_structure=ScriptStructurePayload(
                problem_agitation="Planilhas confusas e lentas",
                unique_mechanism="Template automático em 1 clique",
                offer_and_price="Apenas £9 hoje",
                cta="Clique no botão abaixo",
            ),
            creative_format="UGC com legenda dinâmica",
            adaptation_ideas_br=[
                "Abrir com tela de planilha bagunçada no celular e preço R$ 19,90",
                "Usar narração rápida com legenda amarela estilo TikTok",
            ],
        )


def test_extract_light_audio_command_and_missing_ffmpeg(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    video_file = tmp_path / "demo.mp4"
    video_file.write_bytes(b"fake_mp4_bytes")

    monkeypatch.setattr("video_analyzer.audio.shutil.which", lambda _: None)
    with pytest.raises(FFmpegNotFoundError):
        extract_light_audio(video_file)

    captured_cmd: list[str] = []

    def _fake_run(cmd, **kwargs):  # type: ignore[no-untyped-def]
        captured_cmd.extend(cmd)
        Path(cmd[-1]).write_bytes(b"ID3_FAKE_MP3")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr("video_analyzer.audio.shutil.which", lambda _: "ffmpeg")
    monkeypatch.setattr("video_analyzer.audio.subprocess.run", _fake_run)

    audio_out = extract_light_audio(video_file, output_format="mp3")
    assert audio_out.name == "demo.mp3"
    assert audio_out.exists()
    assert "-vn" in captured_cmd
    assert "libmp3lame" in captured_cmd


def test_video_analyzer_pipeline_with_http_download_and_cleanup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    media_dir = tmp_path / "media_server"
    media_dir.mkdir()
    sample_mp4 = media_dir / "sample.mp4"
    sample_mp4.write_bytes(b"\x00\x00\x00\x18ftypmp42_fake_video_content")

    handler = functools.partial(SimpleHTTPRequestHandler, directory=str(media_dir))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    try:
        db_file = tmp_path / "video.db"
        init_db(db_file)
        repo = RadarRepository(db_file)
        repo.upsert_ad(
            AdRecord(
                ad_archive_id="vid_100",
                page_id="p_uk",
                page_name="UK Templates",
                country="GB",
                days_active=20,
                active_ads_count=22,
                body_text="Instant access only £9",
                media_type="video",
                media_url=f"http://127.0.0.1:{port}/sample.mp4",
            )
        )

        # Simula extração de áudio via ffmpeg
        def _fake_extract(video_path: Path, output_format: str = "mp3") -> Path:
            out = Path(video_path).with_suffix(f".{output_format}")
            out.write_bytes(b"FAKE_AUDIO_DATA")
            return out

        monkeypatch.setattr("video_analyzer.analyzer.extract_light_audio", _fake_extract)

        fake_ai = _FakeGeminiVideoClient()
        videos_cache = tmp_path / "videos_cache"
        analyzer = VideoAnalyzer(
            ai_client=fake_ai,  # type: ignore[arg-type]
            repository=repo,
            delete_video_after=True,
        )
        analyzer.videos_dir = videos_cache

        res = analyzer.analyze_ad("vid_100")
        assert res.status == "success"
        assert fake_ai.received_mime == "audio/mpeg"
        assert fake_ai.received_file_size > 0

        # Cleanup automático do vídeo e áudio após análise
        assert not (videos_cache / "vid_100.mp4").exists()
        assert not (videos_cache / "vid_100.mp3").exists()

        saved = repo.get_ad("vid_100")
        assert saved is not None
        assert saved["video_status"] == "success"
        assert saved["original_language"] == "en"
        script = json.loads(saved["script_structure_json"])
        assert script["cta"] == "Clique no botão abaixo"
    finally:
        server.shutdown()
        server.server_close()


def test_video_analyzer_handles_expired_url(tmp_path: Path) -> None:
    db_file = tmp_path / "video_err.db"
    init_db(db_file)
    repo = RadarRepository(db_file)
    repo.upsert_ad(
        AdRecord(
            ad_archive_id="vid_404",
            page_id="p_err",
            page_name="Expirado",
            country="BR",
            media_type="video",
            media_url="http://127.0.0.1:9/expired.mp4",
        )
    )

    analyzer = VideoAnalyzer(
        ai_client=_FakeGeminiVideoClient(),  # type: ignore[arg-type]
        repository=repo,
        delete_video_after=True,
    )
    analyzer.videos_dir = tmp_path / "videos_err_cache"
    res = analyzer.analyze_ad("vid_404")
    assert res.status == "failed"
    assert res.error_message
