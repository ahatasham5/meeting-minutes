MINUTES_JSON_INSTRUCTIONS = """
Return only valid JSON with this shape:
{
  "title": "short meeting title",
  "overview": "short executive summary",
  "attendees": ["names if stated"],
  "agenda": ["agenda item"],
  "speaker_summaries": [
    {
      "speaker": "Speaker A",
      "summary": "what this speaker said",
      "decisions": ["decisions attributed to this speaker"],
      "action_items": ["actions attributed to this speaker"]
    }
  ],
  "decisions": ["decision"],
  "action_items": [
    {"task": "task", "owner": "person or null", "due_date": "date or null", "status": "open"}
  ],
  "risks": ["risk or blocker"],
  "follow_ups": ["follow-up item"]
}
Keep wording concise, preserve uncertainty, and do not invent attendees or due dates.
""".strip()


def transcript_prompt() -> str:
    return f"""
You are preparing meeting minutes from an audio recording.

First transcribe the audio with speaker labels. Use Speaker A, Speaker B, etc. when names are not explicit.
Then prepare speaker-based meeting minutes.

Return only valid JSON with this shape:
{{
  "transcript_text": "combined transcript",
  "segments": [
    {{
      "speaker": "Speaker A",
      "start": 0.0,
      "end": 3.2,
      "text": "spoken text",
      "language": "language if known",
      "emotion": "emotion if useful"
    }}
  ],
  "minutes": {{
    "title": "short meeting title",
    "overview": "short executive summary",
    "attendees": ["names if stated"],
    "agenda": ["agenda item"],
    "speaker_summaries": [
      {{
        "speaker": "Speaker A",
        "summary": "what this speaker said",
        "decisions": ["decisions attributed to this speaker"],
        "action_items": ["actions attributed to this speaker"]
      }}
    ],
    "decisions": ["decision"],
    "action_items": [
      {{"task": "task", "owner": "person or null", "due_date": "date or null", "status": "open"}}
    ],
    "risks": ["risk or blocker"],
    "follow_ups": ["follow-up item"]
  }}
}}

Rules:
- Keep each transcript segment short enough to be useful.
- Preserve timestamps when possible.
- Use null for unknown values.
- Do not invent facts.
- If audio is in Bangla or mixed Bangla/English, keep key terms as spoken and summarize in English.
""".strip()


def minutes_from_segments_prompt(transcript: str) -> str:
    return f"""
Create speaker-based meeting minutes from this diarized transcript.

{MINUTES_JSON_INSTRUCTIONS}

Transcript:
{transcript}
""".strip()

