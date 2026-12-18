"""Análise e transcrição de criativos em vídeo via Gemini Flash."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

from core.ai_client import AIClientError, GeminiClient
from core.config import get_settings
from core.logger import get_logger
from database.models import ScriptStructure, VideoAnalysisResult
from database.repository import RadarRepository
from video_analyzer.audio import (
    AudioExtractionError,
    FFmpegNotFoundError,
    extract_light_audio,
)
from video_analyzer.downloader import VideoDownloadError, download_ad_video

logger = get_logger(__name__)


class ScriptStructurePayload(BaseModel):
    problem_agitation: str = Field(..., description="Como o problema e a dor são agitados")
    unique_mechanism: str = Field(..., description="Qual o mecanismo único ou solução apresentada")
    offer_and_price: str = Field(..., description="Como a oferta, preço e bônus são ancorados")
    cta: str = Field(..., description="Chamada para ação final")


class VideoAnalysisPayload(BaseModel):
    """Schema estrito esperado do Gemini para dissecação de criativo em vídeo."""

    original_language: str = Field(..., description="Idioma falado/original do criativo")
    full_transcript: str = Field(..., description="Transcrição fiel no idioma original")
    translated_transcript_pt: str = Field(
        ...,
        description="Transcrição traduzida para português do Brasil (PT-BR)",
    )
    hook_0_3s: str = Field(
        ...,
        description="Transcrição dos primeiros 3-5s + explicação de por que prende atenção",
    )
    script_structure: ScriptStructurePayload
    creative_format: str = Field(
        ...,
        description="Formato do criativo (ex: UGC, VSL com legenda dinâmica, demonstração de tela, narração IA)",
    )
    adaptation_ideas_br: list[str] = Field(
        ...,
        min_length=2,
        description="2 sugestões práticas de como modelar o gancho/oferta para o Brasil ou vice-versa",
    )


_VIDEO_SYSTEM_INSTRUCTION = (
    "Você é um estrategista de criativos de tráfego pago especialista em ofertas low ticket no Brasil e Europa. "
    "Mantenha a 'full_transcript' no idioma original e escreva TODA a análise, tradução e adaptações em "
    "português do Brasil (PT-BR). Retorne estritamente um objeto JSON válido conforme o schema."
)


class VideoAnalyzer:
    """Pipeline de download -> extração de áudio -> análise no Gemini -> limpeza de disco."""

    def __init__(
        self,
        *,
        ai_client: GeminiClient | None = None,
        repository: RadarRepository | None = None,
        delete_video_after: bool | None = None,
    ) -> None:
        settings = get_settings()
        self.ai_client = ai_client or GeminiClient()
        self.repository = repository or RadarRepository()
        self.delete_video_after = (
            delete_video_after
            if delete_video_after is not None
            else settings.delete_video_after_analysis
        )
        self.videos_dir = settings.cache_videos_dir

    def analyze_ad(self, ad_archive_id: str) -> VideoAnalysisResult:
        """Executa download, extração de áudio e análise completa no Gemini."""
        ad = self.repository.get_ad(ad_archive_id)
        if not ad:
            raise ValueError(f"Anúncio {ad_archive_id} não encontrado no banco de dados.")

        media_url = (ad.get("media_url") or "").strip()
        if not media_url:
            res = VideoAnalysisResult(
                ad_archive_id=ad_archive_id,
                status="failed",
                error_message="Anúncio não possui media_url para análise de vídeo.",
            )
            self.repository.save_video_analysis(res)
            return res

        video_path: Path | None = None
        audio_path: Path | None = None

        try:
            video_path = download_ad_video(
                media_url,
                ad_archive_id,
                output_dir=self.videos_dir,
            )

            media_to_send: Path = video_path
            mime_to_send = "video/mp4"
            try:
                audio_path = extract_light_audio(video_path, output_format="mp3")
                media_to_send = audio_path
                mime_to_send = "audio/mpeg"
            except (AudioExtractionError, FFmpegNotFoundError) as audio_exc:
                logger.warning(
                    "[%s] Não foi possível extrair áudio leve (%s). Enviando vídeo direto ao Gemini.",
                    ad_archive_id,
                    audio_exc,
                )

            prompt = (
                f"País do anúncio: {ad.get('country')}\n"
                f"Copy de apoio do anúncio: {ad.get('body_text') or 'N/A'}\n\n"
                "Analise o criativo anexo e retorne em JSON: "
                "original_language, full_transcript, translated_transcript_pt, "
                "hook_0_3s (primeiros 3-5s + por que prende atenção), "
                "script_structure (problem_agitation, unique_mechanism, offer_and_price, cta), "
                "creative_format e adaptation_ideas_br (2 ideias práticas)."
            )

            payload = self.ai_client.analyze_media_json(
                file_path=media_to_send,
                prompt=prompt,
                mime_type=mime_to_send,
                response_schema=VideoAnalysisPayload,
                system_instruction=_VIDEO_SYSTEM_INSTRUCTION,
            )
            assert isinstance(payload, VideoAnalysisPayload)

            res = VideoAnalysisResult(
                ad_archive_id=ad_archive_id,
                original_language=payload.original_language,
                full_transcript=payload.full_transcript,
                translated_transcript_pt=payload.translated_transcript_pt,
                hook_0_3s=payload.hook_0_3s,
                script_structure=ScriptStructure(
                    problem_agitation=payload.script_structure.problem_agitation,
                    unique_mechanism=payload.script_structure.unique_mechanism,
                    offer_and_price=payload.script_structure.offer_and_price,
                    cta=payload.script_structure.cta,
                ),
                creative_format=payload.creative_format,
                adaptation_ideas_br=payload.adaptation_ideas_br,
                status="success",
            )
            self.repository.save_video_analysis(res)
            logger.info(
                "[%s] Vídeo analisado (%s | formato: %s)",
                ad_archive_id,
                res.original_language,
                res.creative_format,
            )
            return res

        except (VideoDownloadError, AIClientError) as exc:
            logger.error("[%s] Erro na análise de vídeo: %s", ad_archive_id, exc)
            res = VideoAnalysisResult(
                ad_archive_id=ad_archive_id,
                status="failed",
                error_message=str(exc),
            )
            self.repository.save_video_analysis(res)
            return res
        except Exception as exc:
            logger.exception("[%s] Erro inesperado na análise de vídeo", ad_archive_id)
            res = VideoAnalysisResult(
                ad_archive_id=ad_archive_id,
                status="failed",
                error_message=str(exc),
            )
            self.repository.save_video_analysis(res)
            return res
        finally:
            if self.delete_video_after:
                if video_path and video_path.exists():
                    video_path.unlink(missing_ok=True)
                    logger.debug("[%s] Vídeo removido após análise: %s", ad_archive_id, video_path.name)
                if audio_path and audio_path.exists():
                    audio_path.unlink(missing_ok=True)

    def analyze_pending(
        self,
        *,
        min_score: int | None = None,
        limit: int = 10,
    ) -> list[VideoAnalysisResult]:
        """Analisa criativos em vídeo elegíveis por score ainda sem análise bem-sucedida."""
        threshold = min_score if min_score is not None else get_settings().min_score_for_video
        offers = self.repository.query_offers(min_score=threshold, limit=500)
        pending = [
            o for o in offers
            if o.get("media_type") == "video"
            and (o.get("media_url") or "").strip()
            and o.get("video_status") != "success"
        ][:limit]
        return [self.analyze_ad(o["ad_archive_id"]) for o in pending]
