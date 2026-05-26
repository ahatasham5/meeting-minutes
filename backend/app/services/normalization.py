from typing import Any

from app.schemas import ActionItem, MeetingMinutes, SpeakerSummary, TranscriptSegment
from app.services.json_tools import normalize_seconds


def normalize_segments(raw_segments: list[dict[str, Any]] | None, fallback_text: str = "") -> list[TranscriptSegment]:
    if not raw_segments:
        return [TranscriptSegment(speaker="Speaker A", text=fallback_text)] if fallback_text else []

    segments: list[TranscriptSegment] = []
    for index, item in enumerate(raw_segments):
        speaker = item.get("speaker") or item.get("speaker_label") or f"Speaker {chr(65 + index)}"
        if len(speaker) == 1 and speaker.isalpha():
            speaker = f"Speaker {speaker.upper()}"
        text = (item.get("text") or item.get("content") or "").strip()
        if not text:
            continue
        segments.append(
            TranscriptSegment(
                speaker=speaker,
                text=text,
                start=normalize_seconds(item.get("start") or item.get("start_time") or item.get("timestamp")),
                end=normalize_seconds(item.get("end") or item.get("end_time")),
                language=item.get("language") or item.get("language_code"),
                emotion=item.get("emotion"),
                confidence=item.get("confidence"),
            )
        )
    return segments


def transcript_text_from_segments(segments: list[TranscriptSegment]) -> str:
    lines: list[str] = []
    for segment in segments:
        stamp = ""
        if segment.start is not None:
            stamp = f"[{segment.start:0.1f}s] "
        lines.append(f"{stamp}{segment.speaker}: {segment.text}")
    return "\n".join(lines)


def normalize_minutes(raw: dict[str, Any]) -> MeetingMinutes:
    speaker_summaries = [
        SpeakerSummary(
            speaker=item.get("speaker", "Speaker"),
            summary=item.get("summary", ""),
            decisions=_string_list(item.get("decisions")),
            action_items=_string_list(item.get("action_items")),
        )
        for item in _dict_list(raw.get("speaker_summaries"))
    ]
    action_items = [
        ActionItem(
            task=item.get("task", ""),
            owner=item.get("owner"),
            due_date=item.get("due_date"),
            status=item.get("status") or "open",
        )
        for item in _dict_list(raw.get("action_items"))
        if item.get("task")
    ]
    return MeetingMinutes(
        title=raw.get("title") or "Meeting minutes",
        overview=raw.get("overview") or raw.get("summary") or "",
        attendees=_string_list(raw.get("attendees")),
        agenda=_string_list(raw.get("agenda")),
        speaker_summaries=speaker_summaries,
        decisions=_string_list(raw.get("decisions")),
        action_items=action_items,
        risks=_string_list(raw.get("risks")),
        follow_ups=_string_list(raw.get("follow_ups")),
    )


def _string_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    return [str(value)]


def _dict_list(value: Any) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, dict)]

