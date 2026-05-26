from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class Provider(str, Enum):
    openai = "openai"
    google = "google"


class Capability(str, Enum):
    transcription = "transcription"
    diarization = "diarization"
    summarization = "summarization"
    audio_upload = "audio_upload"
    live = "live"


class ModelListRequest(BaseModel):
    provider: Provider
    api_key: str | None = Field(default=None, repr=False)
    include_live: bool = True


class ModelInfo(BaseModel):
    id: str
    provider: Provider
    display_name: str
    description: str | None = None
    capabilities: list[Capability] = Field(default_factory=list)
    created: int | None = None
    input_token_limit: int | None = None
    output_token_limit: int | None = None
    supported_generation_methods: list[str] = Field(default_factory=list)
    is_latest_alias: bool = False


class ModelListResponse(BaseModel):
    provider: Provider
    models: list[ModelInfo]


class TranscriptSegment(BaseModel):
    speaker: str = "Speaker A"
    text: str
    start: float | None = None
    end: float | None = None
    language: str | None = None
    emotion: str | None = None
    confidence: float | None = None


class SpeakerSummary(BaseModel):
    speaker: str
    summary: str
    decisions: list[str] = Field(default_factory=list)
    action_items: list[str] = Field(default_factory=list)


class ActionItem(BaseModel):
    task: str
    owner: str | None = None
    due_date: str | None = None
    status: str = "open"


class MeetingMinutes(BaseModel):
    title: str = "Meeting minutes"
    overview: str
    attendees: list[str] = Field(default_factory=list)
    agenda: list[str] = Field(default_factory=list)
    speaker_summaries: list[SpeakerSummary] = Field(default_factory=list)
    decisions: list[str] = Field(default_factory=list)
    action_items: list[ActionItem] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    follow_ups: list[str] = Field(default_factory=list)


class MeetingMinutesResponse(BaseModel):
    provider: Provider
    transcript_model: str
    summary_model: str
    transcript_text: str
    segments: list[TranscriptSegment]
    minutes: MeetingMinutes
    raw: dict[str, Any] = Field(default_factory=dict)


class LiveFinalizeRequest(BaseModel):
    provider: Provider = Provider.google
    api_key: str | None = Field(default=None, repr=False)
    summary_model: str
    segments: list[TranscriptSegment]

