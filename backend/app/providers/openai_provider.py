from typing import Any

import httpx

from app.providers.errors import ProviderError
from app.schemas import Capability, MeetingMinutes, ModelInfo, Provider, TranscriptSegment
from app.services.json_tools import extract_json_object
from app.services.normalization import normalize_minutes, normalize_segments, transcript_text_from_segments
from app.services.prompts import minutes_from_segments_prompt

OPENAI_BASE_URL = "https://api.openai.com/v1"


async def list_models(api_key: str) -> list[ModelInfo]:
    data = await _request_json(
        "GET",
        f"{OPENAI_BASE_URL}/models",
        api_key=api_key,
    )

    models = []
    for item in data.get("data", []):
        model_id = item.get("id")
        if not model_id:
            continue
        capabilities = _capabilities_for_model(model_id)
        if not capabilities:
            continue
        models.append(
            ModelInfo(
                id=model_id,
                provider=Provider.openai,
                display_name=model_id,
                capabilities=capabilities,
                created=item.get("created"),
                is_latest_alias=model_id.endswith("-latest"),
            )
        )

    return sorted(models, key=lambda model: (model.created or 0, model.id), reverse=True)


async def transcribe_audio(
    api_key: str,
    model: str,
    filename: str,
    content_type: str,
    audio_bytes: bytes,
    language: str | None = None,
) -> tuple[list[TranscriptSegment], str, dict[str, Any]]:
    is_diarize_model = "diarize" in model.lower()
    data: dict[str, str] = {
        "model": model,
        "response_format": "diarized_json" if is_diarize_model else "json",
    }
    if is_diarize_model:
        data["chunking_strategy"] = "auto"
    if language and not is_diarize_model:
        data["language"] = language

    files = {"file": (filename, audio_bytes, content_type or "application/octet-stream")}
    raw = await _request_json(
        "POST",
        f"{OPENAI_BASE_URL}/audio/transcriptions",
        api_key=api_key,
        data=data,
        files=files,
        timeout=180.0,
    )

    segments = normalize_segments(raw.get("segments"), fallback_text=raw.get("text", ""))
    transcript_text = raw.get("text") or transcript_text_from_segments(segments)
    return segments, transcript_text, raw


async def summarize_minutes(api_key: str, model: str, segments: list[TranscriptSegment]) -> MeetingMinutes:
    transcript = transcript_text_from_segments(segments)
    payload = {
        "model": model,
        "input": [
            {
                "role": "system",
                "content": "You create accurate meeting minutes from diarized transcripts. Return JSON only.",
            },
            {"role": "user", "content": minutes_from_segments_prompt(transcript)},
        ],
    }
    raw = await _request_json(
        "POST",
        f"{OPENAI_BASE_URL}/responses",
        api_key=api_key,
        json=payload,
        timeout=180.0,
    )
    output_text = _extract_response_text(raw)
    return normalize_minutes(extract_json_object(output_text))


def _capabilities_for_model(model_id: str) -> list[Capability]:
    lower = model_id.lower()
    capabilities: list[Capability] = []

    if "transcribe" in lower or lower == "whisper-1":
        capabilities.append(Capability.transcription)
        capabilities.append(Capability.audio_upload)
    if "diarize" in lower:
        capabilities.append(Capability.diarization)
    if "realtime" in lower:
        capabilities.append(Capability.live)

    excluded = ("embedding", "moderation", "tts", "image", "sora", "transcribe", "whisper", "realtime")
    if not any(token in lower for token in excluded) and (
        lower.startswith("gpt-") or lower.startswith("o") or lower.startswith("chatgpt-")
    ):
        capabilities.append(Capability.summarization)

    return capabilities


async def _request_json(
    method: str,
    url: str,
    api_key: str,
    timeout: float = 30.0,
    **kwargs: Any,
) -> dict[str, Any]:
    headers = kwargs.pop("headers", {})
    headers["Authorization"] = f"Bearer {api_key}"
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await client.request(method, url, headers=headers, **kwargs)
    if response.status_code >= 400:
        raise ProviderError(_provider_error_message(response))
    return response.json()


def _provider_error_message(response: httpx.Response) -> str:
    try:
        detail = response.json()
    except ValueError:
        detail = response.text
    return f"OpenAI API error {response.status_code}: {detail}"


def _extract_response_text(raw: dict[str, Any]) -> str:
    if raw.get("output_text"):
        return str(raw["output_text"])

    chunks: list[str] = []
    for item in raw.get("output", []):
        if item.get("type") == "message":
            for content in item.get("content", []):
                text = content.get("text")
                if text:
                    chunks.append(text)
    if chunks:
        return "\n".join(chunks)
    raise ProviderError("OpenAI response did not include output text.")
