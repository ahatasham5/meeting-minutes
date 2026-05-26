from contextlib import suppress

from fastapi import FastAPI, File, Form, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.providers import google_provider, openai_provider
from app.providers.errors import ProviderError
from app.providers.google_live import run_google_live_proxy, safe_close
from app.schemas import (
    LiveFinalizeRequest,
    MeetingMinutesResponse,
    ModelListRequest,
    ModelListResponse,
    Provider,
)
from app.settings import get_settings

settings = get_settings()

app = FastAPI(title=settings.app_name)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/models", response_model=ModelListResponse)
async def list_models(request: ModelListRequest) -> ModelListResponse:
    api_key = _resolve_api_key(request.provider, request.api_key)
    try:
        if request.provider is Provider.openai:
            models = await openai_provider.list_models(api_key)
        else:
            models = await google_provider.list_models(api_key, include_live=request.include_live)
    except ProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return ModelListResponse(provider=request.provider, models=models)


@app.post("/api/meeting-minutes", response_model=MeetingMinutesResponse)
async def create_meeting_minutes(
    provider: Provider = Form(...),
    api_key: str | None = Form(default=None),
    transcript_model: str = Form(...),
    summary_model: str | None = Form(default=None),
    language: str | None = Form(default=None),
    audio: UploadFile = File(...),
) -> MeetingMinutesResponse:
    resolved_key = _resolve_api_key(provider, api_key)
    audio_bytes = await audio.read()
    _validate_audio(audio, audio_bytes)

    try:
        if provider is Provider.openai:
            if not summary_model:
                raise HTTPException(status_code=400, detail="summary_model is required for OpenAI meeting-minute generation.")
            segments, transcript_text, raw = await openai_provider.transcribe_audio(
                api_key=resolved_key,
                model=transcript_model,
                filename=audio.filename or "meeting-audio",
                content_type=audio.content_type or "application/octet-stream",
                audio_bytes=audio_bytes,
                language=language,
            )
            minutes = await openai_provider.summarize_minutes(
                api_key=resolved_key,
                model=summary_model,
                segments=segments,
            )
            raw_payload = {"transcription": raw}
        else:
            segments, transcript_text, minutes, raw_payload = await google_provider.process_audio(
                api_key=resolved_key,
                model=transcript_model,
                filename=audio.filename or "meeting-audio",
                content_type=audio.content_type or "application/octet-stream",
                audio_bytes=audio_bytes,
            )
    except ProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return MeetingMinutesResponse(
        provider=provider,
        transcript_model=transcript_model,
        summary_model=summary_model or transcript_model,
        transcript_text=transcript_text,
        segments=segments,
        minutes=minutes,
        raw=raw_payload,
    )


@app.post("/api/live/finalize", response_model=MeetingMinutesResponse)
async def finalize_live_minutes(request: LiveFinalizeRequest) -> MeetingMinutesResponse:
    resolved_key = _resolve_api_key(request.provider, request.api_key)
    try:
        if request.provider is Provider.google:
            minutes = await google_provider.summarize_segments(resolved_key, request.summary_model, request.segments)
        else:
            minutes = await openai_provider.summarize_minutes(resolved_key, request.summary_model, request.segments)
    except ProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    transcript_text = "\n".join(f"{segment.speaker}: {segment.text}" for segment in request.segments)
    return MeetingMinutesResponse(
        provider=request.provider,
        transcript_model="live-session",
        summary_model=request.summary_model,
        transcript_text=transcript_text,
        segments=request.segments,
        minutes=minutes,
    )


@app.websocket("/api/live/google")
async def google_live_websocket(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        start = await websocket.receive_json()
        if start.get("type") != "start":
            await websocket.send_json({"type": "error", "message": "First message must be a start payload."})
            await safe_close(websocket)
            return

        api_key = _resolve_api_key(Provider.google, start.get("apiKey"))
        model = start.get("model")
        if not model:
            await websocket.send_json({"type": "error", "message": "A Google Live API model is required."})
            await safe_close(websocket)
            return

        await run_google_live_proxy(websocket, api_key=api_key, model=model)
    except WebSocketDisconnect:
        return
    except HTTPException as exc:
        with suppress(RuntimeError):
            await websocket.send_json({"type": "error", "message": str(exc.detail)})
        await safe_close(websocket)
    except ProviderError as exc:
        await websocket.send_json({"type": "error", "message": str(exc)})
        await safe_close(websocket)
    except Exception as exc:
        with suppress(RuntimeError):
            await websocket.send_json({"type": "error", "message": f"Google Live API error: {exc}"})
        await safe_close(websocket)


def _resolve_api_key(provider: Provider, api_key: str | None) -> str:
    value = (api_key or "").strip()
    if value:
        return value

    env_value = settings.openai_api_key if provider is Provider.openai else settings.gemini_api_key
    if env_value:
        return env_value
    raise HTTPException(status_code=400, detail=f"{provider.value} API key is required.")


def _validate_audio(upload: UploadFile, audio_bytes: bytes) -> None:
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Upload an audio file.")
    if upload.content_type and not (upload.content_type.startswith("audio/") or upload.content_type.startswith("video/")):
        raise HTTPException(status_code=400, detail="Upload must be an audio or video file.")
