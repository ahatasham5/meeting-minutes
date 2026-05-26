import asyncio
import base64
from contextlib import suppress
from typing import Any

from fastapi import WebSocket

from app.providers.errors import ProviderError


async def run_google_live_proxy(websocket: WebSocket, api_key: str, model: str) -> None:
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise ProviderError("Install google-genai to use the Google Live API proxy.") from exc

    client = genai.Client(api_key=api_key)
    config = _live_config_for_model(model)

    async with client.aio.live.connect(model=model, config=config) as session:
        await websocket.send_json({"type": "ready", "model": model})
        receiver = asyncio.create_task(_receive_from_google(session, websocket))
        sender = asyncio.create_task(_send_to_google(session, websocket, types))
        done, pending = await asyncio.wait({receiver, sender}, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        for task in done:
            task.result()


async def _send_to_google(session: Any, websocket: WebSocket, types: Any) -> None:
    while True:
        message = await websocket.receive_json()
        message_type = message.get("type")
        if message_type == "text":
            await session.send_realtime_input(text=message.get("text", ""))
        elif message_type == "audio":
            audio = base64.b64decode(message.get("data", ""))
            mime_type = message.get("mimeType") or "audio/pcm;rate=16000"
            await session.send_realtime_input(audio=types.Blob(data=audio, mime_type=mime_type))
        elif message_type == "close":
            break
        else:
            await websocket.send_json({"type": "warning", "message": f"Unsupported live message type: {message_type}"})


async def _receive_from_google(session: Any, websocket: WebSocket) -> None:
    async for response in session.receive():
        content = getattr(response, "server_content", None)
        if content:
            input_transcription = getattr(content, "input_transcription", None)
            output_transcription = getattr(content, "output_transcription", None)
            if input_transcription:
                await websocket.send_json({"type": "input_transcription", "text": input_transcription.text})
            if output_transcription:
                await websocket.send_json({"type": "output_transcription", "text": output_transcription.text})

            model_turn = getattr(content, "model_turn", None)
            if model_turn:
                for part in getattr(model_turn, "parts", []) or []:
                    text = getattr(part, "text", None)
                    if text:
                        await websocket.send_json({"type": "model_text", "text": text})

        if getattr(response, "tool_call", None):
            await websocket.send_json({"type": "tool_call", "payload": response.tool_call.model_dump()})


def _live_config_for_model(model: str) -> dict[str, Any]:
    config: dict[str, Any] = {
        "system_instruction": (
            "You are listening to a meeting. Transcribe and summarize the user's speech as concise meeting notes. "
            "When audio is unclear, say that it was unclear instead of guessing."
        ),
    }
    if "native-audio" in model.lower() or "native_audio" in model.lower():
        config["response_modalities"] = ["AUDIO"]
        config["output_audio_transcription"] = {}
    else:
        config["response_modalities"] = ["TEXT"]
    return config


async def safe_close(websocket: WebSocket) -> None:
    with suppress(RuntimeError):
        await websocket.close()
