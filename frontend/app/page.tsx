"use client";

import type { ChangeEvent, FormEvent, MutableRefObject } from "react";
import { useMemo, useRef, useState } from "react";
import { FileAudio, Loader2, Mic, RefreshCw, Send, Square, UploadCloud } from "lucide-react";

type Provider = "openai" | "google";
type Mode = "upload" | "live";

type ModelInfo = {
  id: string;
  provider: Provider;
  display_name: string;
  description?: string;
  capabilities: string[];
  created?: number;
  supported_generation_methods: string[];
};

type Segment = {
  speaker: string;
  text: string;
  start?: number | null;
  end?: number | null;
  language?: string | null;
  emotion?: string | null;
};

type Minutes = {
  title: string;
  overview: string;
  attendees: string[];
  agenda: string[];
  speaker_summaries: { speaker: string; summary: string; decisions: string[]; action_items: string[] }[];
  decisions: string[];
  action_items: { task: string; owner?: string | null; due_date?: string | null; status: string }[];
  risks: string[];
  follow_ups: string[];
};

type MinutesResponse = {
  provider: Provider;
  transcript_model: string;
  summary_model: string;
  transcript_text: string;
  segments: Segment[];
  minutes: Minutes;
};

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

export default function Home() {
  const [provider, setProvider] = useState<Provider>("openai");
  const [mode, setMode] = useState<Mode>("upload");
  const [apiKey, setApiKey] = useState("");
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [transcriptModel, setTranscriptModel] = useState("");
  const [summaryModel, setSummaryModel] = useState("");
  const [liveModel, setLiveModel] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [language, setLanguage] = useState("");
  const [loadingModels, setLoadingModels] = useState(false);
  const [processing, setProcessing] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [result, setResult] = useState<MinutesResponse | null>(null);
  const [liveConnecting, setLiveConnecting] = useState(false);
  const [liveConnected, setLiveConnected] = useState(false);
  const [liveInput, setLiveInput] = useState("");
  const [liveSegments, setLiveSegments] = useState<Segment[]>([]);
  const wsRef = useRef<WebSocket | null>(null);
  const mediaStreamRef = useRef<MediaStream | null>(null);
  const audioContextRef = useRef<AudioContext | null>(null);
  const processorRef = useRef<ScriptProcessorNode | null>(null);

  const transcriptionModels = useMemo(
    () => models.filter((model) => model.capabilities.includes("transcription") && !model.capabilities.includes("live")),
    [models]
  );
  const summaryModels = useMemo(
    () => models.filter((model) => model.capabilities.includes("summarization") && !model.capabilities.includes("live")),
    [models]
  );
  const liveModels = useMemo(() => models.filter((model) => model.capabilities.includes("live")), [models]);

  async function loadModels() {
    setLoadingModels(true);
    setMessage(null);
    try {
      const response = await fetch(`${API_BASE}/api/models`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ provider, api_key: apiKey, include_live: true })
      });
      if (!response.ok) {
        throw new Error(await response.text());
      }
      const data: { models: ModelInfo[] } = await response.json();
      setModels(data.models);
      const nextTranscript = data.models.find(
        (model) => model.capabilities.includes("diarization") && !model.capabilities.includes("live")
      ) ?? data.models.find((model) => model.capabilities.includes("transcription") && !model.capabilities.includes("live"));
      const nextSummary = data.models.find(
        (model) => model.capabilities.includes("summarization") && !model.capabilities.includes("live")
      );
      const nextLive = data.models.find((model) => model.capabilities.includes("live"));
      setTranscriptModel(nextTranscript?.id ?? "");
      setSummaryModel(nextSummary?.id ?? nextTranscript?.id ?? "");
      setLiveModel(nextLive?.id ?? "");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not load models.");
    } finally {
      setLoadingModels(false);
    }
  }

  async function processUpload(event: FormEvent) {
    event.preventDefault();
    if (!file) {
      setMessage("Choose an audio file first.");
      return;
    }
    if (!transcriptModel) {
      setMessage("Load models and choose a transcription model first.");
      return;
    }
    setProcessing(true);
    setMessage(null);
    setResult(null);
    try {
      const form = new FormData();
      form.append("provider", provider);
      form.append("api_key", apiKey);
      form.append("transcript_model", transcriptModel);
      form.append("summary_model", summaryModel || transcriptModel);
      form.append("language", language);
      form.append("audio", file);

      const response = await fetch(`${API_BASE}/api/meeting-minutes`, {
        method: "POST",
        body: form
      });
      if (!response.ok) {
        throw new Error(await response.text());
      }
      setResult(await response.json());
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not process meeting audio.");
    } finally {
      setProcessing(false);
    }
  }

  function onFileChange(event: ChangeEvent<HTMLInputElement>) {
    setFile(event.target.files?.[0] ?? null);
  }

  async function connectLive() {
    if (!liveModel) {
      setMessage("Choose a Google Live API model first.");
      return;
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      setMessage("Browser microphone access is not available.");
      return;
    }
    if (!window.AudioContext) {
      setMessage("Browser audio processing is not available.");
      return;
    }
    setMessage(null);
    setLiveConnecting(true);
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true
        }
      });
      mediaStreamRef.current = stream;
    } catch (error) {
      setLiveConnecting(false);
      setMessage(error instanceof Error ? error.message : "Microphone permission was denied.");
      return;
    }

    const socket = new WebSocket(`${API_BASE.replace(/^http/, "ws")}/api/live/google`);
    wsRef.current = socket;
    socket.onopen = () => {
      socket.send(JSON.stringify({ type: "start", apiKey, model: liveModel }));
    };
    socket.onmessage = (event) => {
      const payload = JSON.parse(event.data);
      if (payload.type === "ready") {
        setLiveConnected(true);
        setLiveConnecting(false);
        setMessage("Live microphone connected.");
        startMicrophoneStreaming(socket, stream, audioContextRef, processorRef);
      }
      if (payload.type === "input_transcription" || payload.type === "output_transcription" || payload.type === "model_text") {
        setLiveSegments((segments) => [
          ...segments,
          {
            speaker: payload.type === "input_transcription" ? "Live speaker" : "Gemini",
            text: payload.text
          }
        ]);
      }
      if (payload.type === "error") {
        setMessage(payload.message);
        socket.close();
      }
    };
    socket.onclose = () => {
      setLiveConnected(false);
      setLiveConnecting(false);
      cleanupLiveMedia(mediaStreamRef, audioContextRef, processorRef);
      wsRef.current = null;
    };
    socket.onerror = () => {
      setMessage("Live connection failed.");
      setLiveConnecting(false);
      cleanupLiveMedia(mediaStreamRef, audioContextRef, processorRef);
    };
  }

  function disconnectLive() {
    wsRef.current?.send(JSON.stringify({ type: "close" }));
    wsRef.current?.close();
    wsRef.current = null;
    cleanupLiveMedia(mediaStreamRef, audioContextRef, processorRef);
    setLiveConnected(false);
    setLiveConnecting(false);
  }

  function sendLiveText() {
    if (!liveInput.trim() || !wsRef.current) {
      return;
    }
    wsRef.current.send(JSON.stringify({ type: "text", text: liveInput.trim() }));
    setLiveSegments((segments) => [...segments, { speaker: "Live speaker", text: liveInput.trim() }]);
    setLiveInput("");
  }

  async function finalizeLive() {
    if (!summaryModel || liveSegments.length === 0) {
      setMessage("Live notes need at least one segment and a summary model.");
      return;
    }
    setProcessing(true);
    setMessage(null);
    try {
      const response = await fetch(`${API_BASE}/api/live/finalize`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ provider, api_key: apiKey, summary_model: summaryModel, segments: liveSegments })
      });
      if (!response.ok) {
        throw new Error(await response.text());
      }
      setResult(await response.json());
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not finalize live minutes.");
    } finally {
      setProcessing(false);
    }
  }

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <h1>Meeting Minutes</h1>
          <span className="status-pill">{provider === "openai" ? "OpenAI" : "Gemini"}</span>
        </div>

        <div className="mode-tabs" role="tablist" aria-label="Meeting mode">
          <button className={mode === "upload" ? "active" : ""} onClick={() => setMode("upload")} type="button">
            Upload
          </button>
          <button
            className={mode === "live" ? "active" : ""}
            onClick={() => {
              setMode("live");
              setProvider("google");
            }}
            type="button"
          >
            Live
          </button>
        </div>

        <div className="field-group">
          <div className="field">
            <label htmlFor="provider">Provider</label>
            <select
              id="provider"
              value={provider}
              disabled={mode === "live"}
              onChange={(event) => setProvider(event.target.value as Provider)}
            >
              <option value="openai">OpenAI</option>
              <option value="google">Google Gemini</option>
            </select>
          </div>

          <div className="field">
            <label htmlFor="api-key">API key</label>
            <input
              id="api-key"
              type="password"
              value={apiKey}
              onChange={(event) => setApiKey(event.target.value)}
              placeholder={provider === "openai" ? "sk-..." : "AIza..."}
            />
          </div>

          <button className="secondary-button" type="button" onClick={loadModels} disabled={loadingModels}>
            {loadingModels ? <Loader2 size={17} className="spin" /> : <RefreshCw size={17} />}
            Load latest models
          </button>

          {mode === "upload" ? (
            <>
              <div className="field">
                <label htmlFor="transcript-model">Diarization model</label>
                <select
                  id="transcript-model"
                  value={transcriptModel}
                  onChange={(event) => setTranscriptModel(event.target.value)}
                >
                  <option value="">Select model</option>
                  {transcriptionModels.map((model) => (
                    <option key={model.id} value={model.id}>
                      {model.display_name}
                    </option>
                  ))}
                </select>
              </div>

              <div className="field">
                <label htmlFor="summary-model">Minutes model</label>
                <select id="summary-model" value={summaryModel} onChange={(event) => setSummaryModel(event.target.value)}>
                  <option value="">Select model</option>
                  {summaryModels.map((model) => (
                    <option key={model.id} value={model.id}>
                      {model.display_name}
                    </option>
                  ))}
                </select>
              </div>

              <div className="field">
                <label htmlFor="language">Language hint</label>
                <input
                  id="language"
                  value={language}
                  onChange={(event) => setLanguage(event.target.value)}
                  placeholder="Optional, e.g. en or bn"
                />
              </div>
            </>
          ) : (
            <>
              <div className="field">
                <label htmlFor="live-model">Google Live API model</label>
                <select id="live-model" value={liveModel} onChange={(event) => setLiveModel(event.target.value)}>
                  <option value="">Select live model</option>
                  {liveModels.map((model) => (
                    <option key={model.id} value={model.id}>
                      {model.display_name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="field">
                <label htmlFor="live-summary-model">Final minutes model</label>
                <select
                  id="live-summary-model"
                  value={summaryModel}
                  onChange={(event) => setSummaryModel(event.target.value)}
                >
                  <option value="">Select model</option>
                  {summaryModels.map((model) => (
                    <option key={model.id} value={model.id}>
                      {model.display_name}
                    </option>
                  ))}
                </select>
              </div>
            </>
          )}
        </div>
      </aside>

      <section className="content">
        <div className="topbar">
          <div>
            <h2>{mode === "upload" ? "Recording to minutes" : "Live meeting notes"}</h2>
            <p>Models are loaded from the provider each time, so the dropdown tracks what your API key can access.</p>
          </div>
          {message ? <div className={`notice ${message.includes("error") || message.includes("Could") ? "error" : ""}`}>{message}</div> : null}
        </div>

        <div className="workspace">
          <section className="panel">
            <div className="panel-header">
              <h3>{mode === "upload" ? "Audio upload" : "Live session"}</h3>
              {processing ? <Loader2 size={18} /> : null}
            </div>
            <div className="panel-body">
              {mode === "upload" ? (
                <form onSubmit={processUpload} className="field-group">
                  <label className="drop-zone" htmlFor="audio-upload">
                    <input id="audio-upload" hidden type="file" accept="audio/*,video/*" onChange={onFileChange} />
                    <span>
                      <UploadCloud size={30} />
                      <strong>{file ? file.name : "Choose meeting audio"}</strong>
                      <span>{file ? `${Math.round(file.size / 1024 / 1024)} MB selected` : "mp3, wav, m4a, webm, mp4"}</span>
                    </span>
                  </label>
                  <button className="primary-button" type="submit" disabled={processing}>
                    {processing ? <Loader2 size={17} /> : <FileAudio size={17} />}
                    Prepare minutes
                  </button>
                </form>
              ) : (
                <div className="field-group">
                  <div className="notice">
                    Google Live API is connected through the backend WebSocket. Browser microphone PCM streaming is ready on the
                    backend protocol; this screen sends text turns and captures live transcriptions for final minutes.
                  </div>
                  <div className="button-row">
                    {!liveConnected ? (
                      <button className="primary-button" type="button" onClick={connectLive} disabled={liveConnecting}>
                        {liveConnecting ? <Loader2 size={17} className="spin" /> : <Mic size={17} />}
                        {liveConnecting ? "Connecting" : "Connect mic"}
                      </button>
                    ) : (
                      <button className="secondary-button" type="button" onClick={disconnectLive}>
                        <Square size={17} />
                        Stop
                      </button>
                    )}
                    <button className="secondary-button" type="button" onClick={finalizeLive} disabled={processing || !liveSegments.length}>
                      Prepare minutes
                    </button>
                  </div>
                  <div className="field">
                    <label htmlFor="live-input">Live note input</label>
                    <textarea id="live-input" value={liveInput} onChange={(event) => setLiveInput(event.target.value)} />
                  </div>
                  <button className="secondary-button" type="button" onClick={sendLiveText} disabled={!liveConnected}>
                    <Send size={17} />
                    Send turn
                  </button>
                </div>
              )}
            </div>
          </section>

          <section className="panel">
            <div className="panel-header">
              <h3>Transcript</h3>
              <span className="status-pill">{result?.segments.length ?? liveSegments.length} segments</span>
            </div>
            <div className="panel-body transcript">
              {(result?.segments ?? liveSegments).length ? (
                (result?.segments ?? liveSegments).map((segment, index) => (
                  <div className="segment" key={`${segment.speaker}-${index}`}>
                    <div className="segment-meta">
                      <strong>{segment.speaker}</strong>
                      {typeof segment.start === "number" ? <span>{segment.start.toFixed(1)}s</span> : null}
                      {segment.language ? <span>{segment.language}</span> : null}
                    </div>
                    <div>{segment.text}</div>
                  </div>
                ))
              ) : (
                <div className="empty-state">Transcript segments will appear here.</div>
              )}
            </div>
          </section>
        </div>

        <section className="panel">
          <div className="panel-header">
            <h3>{result?.minutes.title ?? "Meeting minutes"}</h3>
            <span className="status-pill">{result ? result.summary_model : "Not generated"}</span>
          </div>
          <div className="panel-body minutes-grid">
            {result ? <MinutesView minutes={result.minutes} /> : <div className="empty-state">Generated minutes will appear here.</div>}
          </div>
        </section>
      </section>
    </main>
  );
}

function MinutesView({ minutes }: { minutes: Minutes }) {
  return (
    <>
      <section>
        <h4 className="section-title">Overview</h4>
        <p className="summary-text">{minutes.overview}</p>
      </section>
      <ListSection title="Decisions" items={minutes.decisions} />
      <section>
        <h4 className="section-title">Action items</h4>
        {minutes.action_items.length ? (
          <ul className="list">
            {minutes.action_items.map((item, index) => (
              <li key={`${item.task}-${index}`}>
                {item.task}
                {item.owner ? ` - ${item.owner}` : ""}
                {item.due_date ? ` (${item.due_date})` : ""}
              </li>
            ))}
          </ul>
        ) : (
          <p className="summary-text">No action items detected.</p>
        )}
      </section>
      <section>
        <h4 className="section-title">Speaker summaries</h4>
        {minutes.speaker_summaries.length ? (
          minutes.speaker_summaries.map((speaker) => (
            <div className="speaker-card" key={speaker.speaker}>
              <h4>{speaker.speaker}</h4>
              <p className="summary-text">{speaker.summary}</p>
            </div>
          ))
        ) : (
          <p className="summary-text">No speaker summaries detected.</p>
        )}
      </section>
      <ListSection title="Risks" items={minutes.risks} />
      <ListSection title="Follow ups" items={minutes.follow_ups} />
    </>
  );
}

function ListSection({ title, items }: { title: string; items: string[] }) {
  if (!items.length) {
    return null;
  }
  return (
    <section>
      <h4 className="section-title">{title}</h4>
      <ul className="list">
        {items.map((item, index) => (
          <li key={`${item}-${index}`}>{item}</li>
        ))}
      </ul>
    </section>
  );
}

function startMicrophoneStreaming(
  socket: WebSocket,
  stream: MediaStream,
  audioContextRef: MutableRefObject<AudioContext | null>,
  processorRef: MutableRefObject<ScriptProcessorNode | null>
) {
  cleanupDetachedAudioNodes(audioContextRef, processorRef);
  const AudioContextConstructor = window.AudioContext;
  const audioContext = new AudioContextConstructor();
  const source = audioContext.createMediaStreamSource(stream);
  const processor = audioContext.createScriptProcessor(4096, 1, 1);
  const mute = audioContext.createGain();
  mute.gain.value = 0;

  audioContextRef.current = audioContext;
  processorRef.current = processor;

  processor.onaudioprocess = (event) => {
    if (socket.readyState !== WebSocket.OPEN) {
      return;
    }
    const input = event.inputBuffer.getChannelData(0);
    const pcm16 = downsampleTo16BitPcm(input, audioContext.sampleRate, 16000);
    if (pcm16.length === 0) {
      return;
    }
    socket.send(
      JSON.stringify({
        type: "audio",
        mimeType: "audio/pcm;rate=16000",
        data: int16ToBase64(pcm16)
      })
    );
  };

  source.connect(processor);
  processor.connect(mute);
  mute.connect(audioContext.destination);
}

function cleanupLiveMedia(
  mediaStreamRef: MutableRefObject<MediaStream | null>,
  audioContextRef: MutableRefObject<AudioContext | null>,
  processorRef: MutableRefObject<ScriptProcessorNode | null>
) {
  cleanupDetachedAudioNodes(audioContextRef, processorRef);
  mediaStreamRef.current?.getTracks().forEach((track) => track.stop());
  mediaStreamRef.current = null;
}

function cleanupDetachedAudioNodes(
  audioContextRef: MutableRefObject<AudioContext | null>,
  processorRef: MutableRefObject<ScriptProcessorNode | null>
) {
  processorRef.current?.disconnect();
  processorRef.current = null;
  void audioContextRef.current?.close();
  audioContextRef.current = null;
}

function downsampleTo16BitPcm(input: Float32Array, inputRate: number, outputRate: number) {
  if (inputRate === outputRate) {
    return floatTo16BitPcm(input);
  }
  const ratio = inputRate / outputRate;
  const outputLength = Math.floor(input.length / ratio);
  const output = new Float32Array(outputLength);

  for (let outputIndex = 0; outputIndex < outputLength; outputIndex += 1) {
    const start = Math.floor(outputIndex * ratio);
    const end = Math.min(Math.floor((outputIndex + 1) * ratio), input.length);
    let sum = 0;
    for (let inputIndex = start; inputIndex < end; inputIndex += 1) {
      sum += input[inputIndex];
    }
    output[outputIndex] = sum / Math.max(end - start, 1);
  }

  return floatTo16BitPcm(output);
}

function floatTo16BitPcm(input: Float32Array) {
  const output = new Int16Array(input.length);
  for (let index = 0; index < input.length; index += 1) {
    const sample = Math.max(-1, Math.min(1, input[index]));
    output[index] = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
  }
  return output;
}

function int16ToBase64(input: Int16Array) {
  const bytes = new Uint8Array(input.buffer);
  let binary = "";
  const chunkSize = 0x8000;
  for (let index = 0; index < bytes.length; index += chunkSize) {
    binary += String.fromCharCode(...bytes.subarray(index, index + chunkSize));
  }
  return btoa(binary);
}
