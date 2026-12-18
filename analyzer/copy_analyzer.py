"""Análise de copy de anúncios via Gemini retornando estrutura JSON padronizada."""

from __future__ import annotations

from pydantic import BaseModel, Field

from core.ai_client import AIClientError, GeminiClient
from core.logger import get_logger
from database.models import CopyAnalysisResult
from database.repository import RadarRepository

logger = get_logger(__name__)


class CopyAnalysisPayload(BaseModel):
    """Schema estrito esperado do Gemini para análise de copy."""

    niche: str = Field(..., description="Nicho principal da oferta em português")
    subniche: str = Field(..., description="Subnicho específico em português")
    main_pain: str = Field(..., description="Principal dor ou desejo explorado na copy")
    promise_and_mechanism: str = Field(
        ...,
        description="Promessa central e mecanismo único apresentado",
    )
    hook: str = Field(..., description="Gancho de abertura usado para prender atenção")


_SYSTEM_INSTRUCTION = (
    "Você é um copywriter sênior especialista em resposta direta e ofertas low ticket no Brasil e Europa. "
    "Responda SEMPRE em português do Brasil (PT-BR), mesmo quando o anúncio estiver em outro idioma. "
    "Retorne estritamente um objeto JSON válido conforme o schema."
)


class CopyAnalyzer:
    """Disseca a copy de anúncios minerados usando Gemini."""

    def __init__(
        self,
        *,
        ai_client: GeminiClient | None = None,
        repository: RadarRepository | None = None,
    ) -> None:
        self.ai_client = ai_client or GeminiClient()
        self.repository = repository or RadarRepository()

    def analyze_ad(self, ad_archive_id: str) -> CopyAnalysisResult:
        """Analisa a copy de um anúncio específico e persiste em copy_analyses."""
        ad = self.repository.get_ad(ad_archive_id)
        if not ad:
            raise ValueError(f"Anúncio {ad_archive_id} não encontrado no banco de dados.")

        body_text = (ad.get("body_text") or "").strip()
        if not body_text:
            result = CopyAnalysisResult(
                ad_archive_id=ad_archive_id,
                status="failed",
                error_message="Anúncio não possui texto de copy (body_text vazio).",
            )
            self.repository.save_copy_analysis(result)
            return result

        prompt = (
            f"País do anúncio: {ad.get('country')}\n"
            f"Página anunciante: {ad.get('page_name')}\n"
            f"URL de destino: {ad.get('link_url') or 'N/A'}\n\n"
            f"TEXTO DA COPY:\n{body_text}\n\n"
            "Extraia: niche, subniche, main_pain, promise_and_mechanism e hook."
        )

        try:
            payload = self.ai_client.generate_json(
                prompt=prompt,
                response_schema=CopyAnalysisPayload,
                system_instruction=_SYSTEM_INSTRUCTION,
            )
            assert isinstance(payload, CopyAnalysisPayload)
            result = CopyAnalysisResult(
                ad_archive_id=ad_archive_id,
                niche=payload.niche,
                subniche=payload.subniche,
                main_pain=payload.main_pain,
                promise_and_mechanism=payload.promise_and_mechanism,
                hook=payload.hook,
                status="success",
            )
            logger.info("Copy analisada para %s | Nicho: %s", ad_archive_id, payload.niche)
        except AIClientError as exc:
            logger.error("Erro de IA ao analisar copy de %s: %s", ad_archive_id, exc)
            result = CopyAnalysisResult(
                ad_archive_id=ad_archive_id,
                status="failed",
                error_message=str(exc),
            )
        except Exception as exc:
            logger.exception("Erro inesperado ao analisar copy de %s", ad_archive_id)
            result = CopyAnalysisResult(
                ad_archive_id=ad_archive_id,
                status="failed",
                error_message=str(exc),
            )

        self.repository.save_copy_analysis(result)
        return result

    def analyze_pending(self, *, min_score: int = 0, limit: int = 10) -> list[CopyAnalysisResult]:
        """Analisa anúncios ordenados por score que ainda não possuem análise bem-sucedida."""
        offers = self.repository.query_offers(min_score=min_score, limit=500)
        pending = [
            o for o in offers
            if o.get("copy_status") != "success" and (o.get("body_text") or "").strip()
        ][:limit]

        results: list[CopyAnalysisResult] = []
        for offer in pending:
            results.append(self.analyze_ad(offer["ad_archive_id"]))
        return results
