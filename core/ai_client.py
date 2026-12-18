"""Cliente modular do Gemini (google-genai) com suporte a texto, áudio, vídeo e JSON estrito."""

from __future__ import annotations

import json
import mimetypes
import re
import time
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from core.config import get_settings
from core.logger import get_logger

logger = get_logger(__name__)
T = TypeVar("T", bound=BaseModel)


class AIClientError(Exception):
    """Erro base para operações de IA."""


class AIConfigurationError(AIClientError):
    """Token/configuração ausente ou inválida para a API do Gemini."""


class AIRateLimitError(AIClientError):
    """Limite de requisições ou cota atingida na API do Gemini."""


class AIResponseError(AIClientError):
    """Resposta vazia, inválida ou incompatível com o schema JSON esperado."""


def _strip_json_fences(raw_text: str) -> str:
    """Remove cercas markdown ```json ... ``` caso o modelo retorne texto envolvido."""
    cleaned = raw_text.strip()
    match = re.match(r"^```(?:json)?\s*(.*?)\s*```$", cleaned, flags=re.DOTALL | re.IGNORECASE)
    return match.group(1).strip() if match else cleaned


def _translate_api_error(exc: Exception) -> AIClientError:
    """Converte exceções do SDK google-genai em erros de domínio legíveis."""
    msg = str(exc)
    lower = msg.lower()
    if any(tok in lower for tok in ("api key", "api_key", "unauthorized", "permission denied", "401", "403")):
        return AIConfigurationError(f"Chave GEMINI_API_KEY inválida ou sem permissão: {msg}")
    if any(tok in lower for tok in ("429", "quota", "rate limit", "resource exhausted")):
        return AIRateLimitError(f"Limite de cota/requisições do Gemini atingido: {msg}")
    return AIResponseError(f"Falha na comunicação com o Gemini: {msg}")


class GeminiClient:
    """Wrapper reutilizável do SDK google-genai configurável via .env."""

    def __init__(self, api_key: str | None = None, model: str | None = None) -> None:
        settings = get_settings()
        self.api_key = (api_key if api_key is not None else settings.gemini_api_key).strip()
        self.model = (model if model is not None else settings.gemini_model).strip()
        self._client: Any = None

    def _ensure_client(self) -> Any:
        if not self.api_key or self.api_key == "your_gemini_api_key_here":
            raise AIConfigurationError(
                "GEMINI_API_KEY não configurada. Defina uma chave válida no arquivo .env."
            )
        if self._client is None:
            try:
                from google import genai
            except ImportError as exc:
                raise AIConfigurationError(
                    "Pacote 'google-genai' não instalado. Execute: pip install -r requirements.txt"
                ) from exc
            self._client = genai.Client(api_key=self.api_key)
        return self._client

    def _build_config(
        self,
        response_schema: type[BaseModel] | None = None,
        system_instruction: str | None = None,
        temperature: float = 0.2,
    ) -> Any:
        from google.genai import types

        kwargs: dict[str, Any] = {
            "response_mime_type": "application/json",
            "temperature": temperature,
        }
        if response_schema is not None:
            kwargs["response_schema"] = response_schema
        if system_instruction:
            kwargs["system_instruction"] = system_instruction
        return types.GenerateContentConfig(**kwargs)

    def _parse_response(self, response: Any, response_schema: type[T] | None) -> dict[str, Any] | T:
        raw_text = getattr(response, "text", None)
        if not raw_text:
            raise AIResponseError("O Gemini retornou resposta vazia.")

        cleaned = _strip_json_fences(raw_text)
        try:
            data = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            raise AIResponseError(f"Resposta do Gemini não é um JSON válido: {exc}") from exc

        if response_schema is not None:
            try:
                return response_schema.model_validate(data)
            except ValidationError as exc:
                raise AIResponseError(
                    f"JSON retornado não atende ao schema {response_schema.__name__}: {exc}"
                ) from exc

        if not isinstance(data, dict):
            raise AIResponseError("Esperado objeto JSON na resposta do Gemini.")
        return data

    def generate_json(
        self,
        prompt: str,
        response_schema: type[T] | None = None,
        system_instruction: str | None = None,
        temperature: float = 0.2,
    ) -> dict[str, Any] | T:
        """Executa geração textual exigindo resposta estrita em JSON."""
        client = self._ensure_client()
        config = self._build_config(
            response_schema=response_schema,
            system_instruction=system_instruction,
            temperature=temperature,
        )
        try:
            logger.debug("Enviando prompt textual para modelo %s", self.model)
            response = client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=config,
            )
        except AIClientError:
            raise
        except Exception as exc:
            raise _translate_api_error(exc) from exc

        return self._parse_response(response, response_schema)

    def analyze_media_json(
        self,
        file_path: Path | str,
        prompt: str,
        mime_type: str | None = None,
        response_schema: type[T] | None = None,
        system_instruction: str | None = None,
        temperature: float = 0.2,
        processing_timeout_s: int = 120,
    ) -> dict[str, Any] | T:
        """Envia arquivo de áudio/vídeo ao Gemini e exige retorno estrito em JSON."""
        path = Path(file_path)
        if not path.exists() or not path.is_file():
            raise AIResponseError(f"Arquivo de mídia não encontrado: {path}")

        resolved_mime = mime_type or mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        client = self._ensure_client()
        config = self._build_config(
            response_schema=response_schema,
            system_instruction=system_instruction,
            temperature=temperature,
        )

        uploaded_file: Any = None
        try:
            logger.info("Fazendo upload de mídia (%s, %s) para Gemini...", path.name, resolved_mime)
            uploaded_file = client.files.upload(
                file=str(path),
                config={"mime_type": resolved_mime},
            )

            deadline = time.monotonic() + processing_timeout_s
            while getattr(getattr(uploaded_file, "state", None), "name", None) == "PROCESSING":
                if time.monotonic() > deadline:
                    raise AIResponseError(
                        f"Timeout aguardando processamento da mídia {path.name} no Gemini."
                    )
                time.sleep(2)
                uploaded_file = client.files.get(name=uploaded_file.name)

            state_name = getattr(getattr(uploaded_file, "state", None), "name", None)
            if state_name == "FAILED":
                raise AIResponseError(f"Processamento da mídia {path.name} falhou no Gemini.")

            response = client.models.generate_content(
                model=self.model,
                contents=[uploaded_file, prompt],
                config=config,
            )
            return self._parse_response(response, response_schema)
        except AIClientError:
            raise
        except Exception as exc:
            raise _translate_api_error(exc) from exc
        finally:
            if uploaded_file is not None and getattr(uploaded_file, "name", None):
                try:
                    client.files.delete(name=uploaded_file.name)
                except Exception as cleanup_exc:
                    logger.debug("Falha ao remover arquivo remoto no Gemini: %s", cleanup_exc)
