import re
from typing import Any

import httpx

from app.providers.errors import ProviderError
from app.schemas import Capability, MeetingMinutes, ModelInfo, Provider, TranscriptSegment
from app.services.json_tools import extract_json_object
from app.services.normalization import normalize_minutes, normalize_segments, transcript_text_from_segments
from app.services.prompts import minutes_from_segments_prompt, transcript_prompt

GOOGLE_API_BASE = "https://generativelanguage.googleapis.com/v1beta"
GOOGLE_UPLOAD_BASE = "https://generativelanguage.googleapis.com/upload/v1beta"


async def list_models(api_key: str, include_live: bool = True) -> list[ModelInfo]:
    params = {"key": api_key, "pageSize": "1000"}
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(f"{GOOGLE_API_BASE}/models", params=params)
    if response.status_code >= 400:
        raise ProviderError(_provider_error_message(response))

    models = []
    for item in response.json().get("models", []):
        model_id = _model_id(item.get("name") or item.get("baseModelId"))
        if not model_id:
            continue
        methods = item.get("supportedGenerationMethods") or []
        capabilities = _capabilities_for_model(model_id, methods)
        if Capability.live in capabilities and not include_live:
            continue
        if not capabilities:
            continue
        models.append(
            ModelInfo(
                id=model_id,
                provider=Provider.google,
                display_name=item.get("displayName") or model_id,
                description=item.get("description"),
                capabilities=capabilities,
                input_token_limit=item.get("inputTokenLimit"),
                output_token_limit=item.get("outputTokenLimit"),
                supported_generation_methods=methods,
                is_latest_alias="latest" in model_id.lower(),
            )
        )
    return sorted(models, key=lambda model: _model_sort_key(model.id), reverse=True)


async def process_audio(
    api_key: str,
    model: str,
    filename: str,
    content_type: str,
    audio_bytes: bytes,
) -> tuple[list[TranscriptSegment], str, MeetingMinutes, dict[str, Any]]:
    if _is_live_model(model):
        raise ProviderError(
            "Google Live API models use a streaming WebSocket session. For uploaded recordings, choose a Gemini audio model that supports generateContent."
        )

    file_info = await _upload_file(api_key, filename, content_type, audio_bytes)
    try:
        raw = await _generate_content_with_file(
            api_key=api_key,
            model=model,
            file_uri=file_info["file"]["uri"],
            mime_type=content_type,
            prompt=transcript_prompt(),
        )
    finally:
        await _delete_file(api_key, file_info.get("file", {}).get("name"))

    output_text = _extract_candidate_text(raw)
    payload = extract_json_object(output_text)
    segments = normalize_segments(payload.get("segments"), fallback_text=payload.get("transcript_text", ""))
    transcript_text = payload.get("transcript_text") or transcript_text_from_segments(segments)
    minutes = normalize_minutes(payload.get("minutes", {}))
    return segments, transcript_text, minutes, raw


async def summarize_segments(api_key: str, model: str, segments: list[TranscriptSegment]) -> MeetingMinutes:
    if _is_live_model(model):
        raise ProviderError("Use a non-live Gemini model for final meeting-minute generation.")
    prompt = minutes_from_segments_prompt(transcript_text_from_segments(segments))
    raw = await _generate_text(api_key=api_key, model=model, prompt=prompt)
    return normalize_minutes(extract_json_object(_extract_candidate_text(raw)))


async def _upload_file(api_key: str, filename: str, content_type: str, audio_bytes: bytes) -> dict[str, Any]:
    start_headers = {
        "x-goog-api-key": api_key,
        "X-Goog-Upload-Protocol": "resumable",
        "X-Goog-Upload-Command": "start",
        "X-Goog-Upload-Header-Content-Length": str(len(audio_bytes)),
        "X-Goog-Upload-Header-Content-Type": content_type,
        "Content-Type": "application/json",
    }
    metadata = {"file": {"display_name": filename}}
    async with httpx.AsyncClient(timeout=60.0) as client:
        start_response = await client.post(f"{GOOGLE_UPLOAD_BASE}/files", headers=start_headers, json=metadata)
        if start_response.status_code >= 400:
            raise ProviderError(_provider_error_message(start_response))
        upload_url = start_response.headers.get("x-goog-upload-url")
        if not upload_url:
            raise ProviderError("Google Files API did not return an upload URL.")

        upload_headers = {
            "Content-Length": str(len(audio_bytes)),
            "X-Goog-Upload-Offset": "0",
            "X-Goog-Upload-Command": "upload, finalize",
        }
        upload_response = await client.post(upload_url, headers=upload_headers, content=audio_bytes)
        if upload_response.status_code >= 400:
            raise ProviderError(_provider_error_message(upload_response))
        return upload_response.json()


async def _delete_file(api_key: str, name: str | None) -> None:
    if not name:
        return
    async with httpx.AsyncClient(timeout=15.0) as client:
        await client.delete(f"{GOOGLE_API_BASE}/{name}", params={"key": api_key})


async def _generate_content_with_file(
    api_key: str,
    model: str,
    file_uri: str,
    mime_type: str,
    prompt: str,
) -> dict[str, Any]:
    payload = {
        "contents": [
            {
                "parts": [
                    {"file_data": {"mime_type": mime_type, "file_uri": file_uri}},
                    {"text": prompt},
                ]
            }
        ],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.2,
        },
    }
    return await _post_generate(api_key, model, payload)


async def _generate_text(api_key: str, model: str, prompt: str) -> dict[str, Any]:
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.2,
        },
    }
    return await _post_generate(api_key, model, payload)


async def _post_generate(api_key: str, model: str, payload: dict[str, Any]) -> dict[str, Any]:
    model_id = _model_id(model)
    async with httpx.AsyncClient(timeout=180.0) as client:
        response = await client.post(
            f"{GOOGLE_API_BASE}/models/{model_id}:generateContent",
            headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
            json=payload,
        )
    if response.status_code >= 400:
        raise ProviderError(_provider_error_message(response))
    return response.json()


def _extract_candidate_text(raw: dict[str, Any]) -> str:
    for candidate in raw.get("candidates", []):
        for part in candidate.get("content", {}).get("parts", []):
            text = part.get("text")
            if text:
                return text
    raise ProviderError("Gemini response did not include text output.")


def _model_id(name: str | None) -> str:
    if not name:
        return ""
    return name.split("/", 1)[1] if name.startswith("models/") else name


def _capabilities_for_model(model_id: str, methods: list[str]) -> list[Capability]:
    capabilities: list[Capability] = []
    lower = model_id.lower()
    normalized_methods = {method.lower() for method in methods}

    if "generatecontent" in normalized_methods:
        capabilities.extend([Capability.summarization, Capability.audio_upload, Capability.transcription, Capability.diarization])
    if _is_live_model(model_id) or "bidigeneratecontent" in normalized_methods:
        capabilities.append(Capability.live)

    return capabilities


def _is_live_model(model_id: str) -> bool:
    lower = model_id.lower()
    return "live" in lower or "native-audio" in lower


def _model_sort_key(model_id: str) -> tuple[int, int, int, str]:
    numbers = [int(match) for match in re.findall(r"\d+", model_id)]
    padded = (numbers + [0, 0, 0])[:3]
    return (padded[0], padded[1], padded[2], model_id)


def _provider_error_message(response: httpx.Response) -> str:
    try:
        detail = response.json()
    except ValueError:
        detail = response.text
    return f"Google API error {response.status_code}: {detail}"
