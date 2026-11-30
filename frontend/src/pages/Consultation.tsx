import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { AlertTriangle, Mic, MicOff, Square } from "lucide-react";
import { api, ApiError, transcriptSocketUrl } from "../api/client";
import { useAsync } from "../api/useAsync";
import { ConsentDialog } from "../components/ConsentDialog";
import { LanguagePicker, type CardLanguage } from "../components/LanguagePicker";
import { LiveTranscript } from "../components/LiveTranscript";
import { StatusChip } from "../components/StatusChip";
import { TagSidePanel, type TranscriptTag } from "../components/TagSidePanel";
import { normalizeAudioMime } from "../audio/mime";
import { clearChunks, enqueueChunk, flushChunks, purgeStaleChunks } from "../audio/offlineQueue";
import { startRecorder, type RecorderHandle } from "../audio/recorder";
import { startDemoWaveform, startWaveform as drawWaveform } from "../audio/waveform";
import type { Consultation, Segment } from "../lib/api-types";
import { languageLabel } from "../lib/status";
import { useApp } from "../app/AppContext";

const NO_STT = "No speech provider configured — use demo mode or paste transcript";

function parseSocketMessage(raw: string): { type?: string; status?: string; message?: string; segment?: Segment; tags?: TranscriptTag[] } {
  try {
    return JSON.parse(raw) as { type?: string; status?: string; message?: string; segment?: Segment; tags?: TranscriptTag[] };
  } catch {
    return {};
  }
}

export function Consultation() {
  const { id } = useParams();
  const consultationId = Number(id);
  const navigate = useNavigate();
  const { settings, notify } = useApp();
  const [consultation, setConsultation] = useState<Consultation | null>(null);
  const [segments, setSegments] = useState<Segment[]>([]);
  const [tags, setTags] = useState<TranscriptTag[]>([]);
  const [consentOpen, setConsentOpen] = useState(false);
  const [consentBusy, setConsentBusy] = useState(false);
  const [socketStatus, setSocketStatus] = useState<string>("connecting");
  const [banner, setBanner] = useState<string | null>(null);
  const [recording, setRecording] = useState(false);
  const [recorder, setRecorder] = useState<RecorderHandle | null>(null);
  const [dictate, setDictate] = useState("");
  const [language, setLanguage] = useState<CardLanguage>(settings.defaultLanguage);
  const [generating, setGenerating] = useState(false);
  const [generationError, setGenerationError] = useState<string | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const stopWaveform = useRef<(() => void) | null>(null);
  const nextChunkSeq = useRef(1);
  const review = useAsync(() => api.review(consultationId), [consultationId]);
  const scripts = useAsync(() => api.demoScripts(), []);
  const script = (scripts.data ?? []).find((item) => item.id === consultation?.demo_script_id) ?? null;

  useEffect(() => {
    if (!review.data) return;
    setConsultation(review.data.consultation);
    setSegments(review.data.segments);
    setLanguage((review.data.consultation.care_card_language as CardLanguage) ?? settings.defaultLanguage);
    if (review.data.consultation.status === "consent_pending") setConsentOpen(true);
  }, [review.data, settings.defaultLanguage]);

  useEffect(() => {
    if (!Number.isFinite(consultationId)) return;
    nextChunkSeq.current = 1;
    void purgeStaleChunks(consultationId);
  }, [consultationId]);

  useEffect(() => {
    if (!consultation || consultation.status !== "recording") return;
    let socket: WebSocket | null = null;
    try {
      socket = new WebSocket(transcriptSocketUrl(consultationId));
      socket.onopen = () => setSocketStatus("connected");
      socket.onclose = () => setSocketStatus("closed");
      socket.onmessage = (event) => {
        const message = parseSocketMessage(event.data);
        if (message.type === "segment" && message.segment) {
          const segment = message.segment;
          setSegments((current) => current.some((item) => item.id === segment.id) ? current : [...current, segment]);
          setTags((current) => [...current, ...(message.tags ?? [])]);
        } else if (message.type === "status" && message.status) {
          setSocketStatus(message.status);
        } else if (message.type === "error" && message.message) {
          setBanner(message.message);
        }
      };
    } catch {
      setSocketStatus("unavailable");
    }
    return () => {
      socket?.close();
    };
  }, [consultationId, consultation?.status]);

  useEffect(() => {
    stopWaveform.current?.();
    const canvas = canvasRef.current;
    if (!canvas) return;
    if (recording && recorder) stopWaveform.current = drawWaveform(recorder.stream, canvas);
    else if (consultation?.demo_script_id && consultation.status === "recording") stopWaveform.current = startDemoWaveform(canvas);
    return () => stopWaveform.current?.();
  }, [recording, recorder, consultation?.status, consultation?.demo_script_id]);

  const uploadChunk = useCallback(async (seq: number, blob: Blob, mime: string) => {
    try {
      await api.uploadAudio(consultationId, seq, blob, mime);
    } catch (reason) {
      if (reason instanceof ApiError && reason.status === 503 && reason.message.includes("No speech provider")) {
        setBanner(NO_STT);
        return;
      }
      await enqueueChunk({ consultationId, seq, blob, mime });
      setBanner("Offline – recording saved");
    }
  }, [consultationId]);

  const flush = useCallback(async () => {
    if (!navigator.onLine) return;
    try {
      await purgeStaleChunks(consultationId);
      const sent = await flushChunks(consultationId, (seq, blob, mime) => api.uploadAudio(consultationId, seq, blob, mime));
      if (sent > 0) setBanner(`${sent} saved audio chunk${sent === 1 ? "" : "s"} uploaded`);
    } catch {
      setBanner("Offline – recording saved");
    }
  }, [consultationId]);

  useEffect(() => {
    window.addEventListener("online", flush);
    return () => window.removeEventListener("online", flush);
  }, [flush]);

  const acceptConsent = async () => {
    if (!consultation || consentBusy) return;
    setConsentBusy(true);
    try {
      const updated = await api.consent(consultationId);
      setConsultation(updated);
      setConsentOpen(false);
      setBanner(null);
    } catch (reason) {
      setBanner(reason instanceof Error ? reason.message : "Could not start recording");
    } finally {
      setConsentBusy(false);
    }
  };

  const startMic = async () => {
    if (recording) return;
    try {
      await flush();
      const handle = await startRecorder((blob, seq) => {
        nextChunkSeq.current = Math.max(nextChunkSeq.current, seq + 1);
        return uploadChunk(seq, blob, normalizeAudioMime(blob.type));
      }, 5000, nextChunkSeq.current);
      setRecorder(handle);
      setRecording(true);
      setBanner(null);
    } catch {
      setBanner("Microphone unavailable — check browser permissions and use the dictation pane below.");
    }
  };

  const stopMic = async () => {
    const current = recorder;
    setRecorder(null);
    setRecording(false);
    stopWaveform.current?.();
    await current?.stop();
  };

  const endConsultation = async () => {
    await stopMic();
    try {
      const updated = await api.end(consultationId, { diarize: true });
      setConsultation(updated);
      setBanner(null);
    } catch (reason) {
      setBanner(reason instanceof Error ? reason.message : "Could not end the consultation");
    }
  };

  const relabel = async (segment: Segment) => {
    const order = ["unknown", "doctor", "patient"];
    const next = order[(order.indexOf(segment.speaker) + 1) % order.length];
    try {
      const updated = await api.patchSegment(segment.id, { speaker: next, doctor_fixed: true });
      setSegments((current) => current.map((item) => item.id === updated.id ? updated : item));
    } catch (reason) {
      notify(reason instanceof Error ? reason.message : "Could not relabel this segment");
    }
  };

  const useDictation = async () => {
    if (!dictate.trim()) return;
    try {
      const rows = await api.pasteTranscript(consultationId, dictate);
      setSegments((current) => {
        const merged = [...current];
        for (const row of rows) {
          if (!merged.some((item) => item.id === row.id)) merged.push(row);
        }
        return merged.sort((a, b) => a.seq - b.seq);
      });
      setDictate("");
      setBanner(null);
    } catch (reason) {
      setBanner(reason instanceof Error ? reason.message : "Could not save the transcript");
    }
  };

  const generate = async () => {
    setGenerating(true);
    setGenerationError(null);
    try {
      await api.generate(consultationId, language);
      await clearChunks(consultationId);
      navigate(`/review/${consultationId}`);
    } catch (reason) {
      setGenerationError(reason instanceof Error && reason.message !== "Extraction provider unavailable" ? reason.message : "Could not generate notes — retry");
    } finally {
      setGenerating(false);
    }
  };

  const patient = review.data?.patient ?? null;
  const status = consultation?.status ?? "loading";
  const ended = status === "ended" || status === "generated" || status === "approved";

  if (!Number.isFinite(consultationId)) {
    return <p className="card alert alert-error">Open a consultation from the queue.</p>;
  }

  return (
    <div className="stack enter-once">
      <header className="page-head">
        <div>
          <p className="eyebrow">Consultation {consultationId}</p>
          <h1 style={{ marginTop: 6 }}>{patient ? patient.name : "Loading consultation…"}</h1>
          <p className="lede">
            {ended ? "Consultation ended — choose a language and generate notes." : "Recording starts only after consent."}
          </p>
        </div>
        <StatusChip status={status} />
      </header>

      {banner && <p className={`alert ${banner.includes("Offline") ? "alert-warn" : "alert-info"}`}>{banner}</p>}
      {consultation?.demo_script_id && (
        <p className="alert alert-info">
          Demo script {consultation.demo_script_id} · {script?.segment_count ?? "?"} segments · label: Demo
        </p>
      )}

      <section className="card">
        <div className="row-between">
          <div>
            <p className="eyebrow">Audio</p>
            <h2 style={{ marginTop: 4 }}>
              {ended ? "Capture complete" : consultation?.demo_script_id ? "Demo replay" : recording ? "Listening to consultation…" : "Ready to listen"}
            </h2>
          </div>
          <span className="chip chip-neutral">Socket: {socketStatus}</span>
        </div>
        <canvas className="equalizer" ref={canvasRef} style={{ marginTop: 16 }} aria-label={recording ? "Live audio equalizer" : "Demo audio equalizer"} />
        <div className="btn-row" style={{ marginTop: 16 }}>
          {!ended && !consultation?.demo_script_id && !recording && (
            <button className="btn btn-primary" onClick={startMic}>
              <Mic size={15} aria-hidden="true" /> Start microphone
            </button>
          )}
          {recording && (
            <button className="btn btn-secondary" onClick={stopMic}>
              <MicOff size={15} aria-hidden="true" /> Pause microphone
            </button>
          )}
          {!ended && (
            <button className="btn btn-danger" onClick={endConsultation}>
              <Square size={14} aria-hidden="true" /> End Consultation
            </button>
          )}
        </div>
        <p className="field__hint" style={{ marginTop: 8 }}>End Consultation is a button only. Voice commands are off during recording.</p>
      </section>

      <div className="review-grid">
        <section className="card">
          <div className="row-between">
            <div>
              <p className="eyebrow">Transcript</p>
              <h2 style={{ marginTop: 4 }}>Live capture</h2>
            </div>
            <span className="chip chip-neutral">{segments.length} segments</span>
          </div>
          <div style={{ marginTop: 12 }}>
            <LiveTranscript segments={segments} highlighted={[]} onRelabel={relabel} />
          </div>
        </section>
        <section className="card">
          <div className="row-between">
            <div>
              <p className="eyebrow">Tags</p>
              <h2 style={{ marginTop: 4 }}>Spoken values</h2>
            </div>
            <span className="chip chip-neutral">{languageLabel(consultation?.detected_language)}</span>
          </div>
          <div style={{ marginTop: 12 }}>
            <TagSidePanel tags={tags} text={segments.map((segment) => segment.clean_text).join(" ")} />
          </div>
        </section>
      </div>

      {!ended && (
        <section className="card">
          <p className="eyebrow">Dictation pane</p>
          <h2 style={{ marginTop: 4 }}>Paste dictated transcript</h2>
          <p className="card__body" style={{ marginTop: 4 }}>
            Works with OS dictation tools. Lines starting Doctor:, Patient:, D: or P: set the speaker.
          </p>
          <textarea
            value={dictate}
            onChange={(event) => setDictate(event.target.value)}
            aria-label="Dictate transcript"
            placeholder={"Doctor: ...\nPatient: ..."}
            style={{ width: "100%", marginTop: 12 }}
          />
          <div className="btn-row" style={{ marginTop: 12 }}>
            <button className="btn btn-primary" onClick={useDictation} disabled={!dictate.trim()}>Use this transcript</button>
          </div>
        </section>
      )}

      {ended && (
        <section className="card">
          <div className="row-between" style={{ flexWrap: "wrap" }}>
            <div style={{ minWidth: 220 }}>
              <LanguagePicker value={language} onChange={setLanguage} label="Language for the care card" />
              <p className="field__hint" style={{ marginTop: 6 }}>
                {languageLabel(consultation?.detected_language)} detected or mixed — choose explicitly.
              </p>
            </div>
            <div className="stack">
              <button className="btn btn-primary" onClick={generate} disabled={generating}>
                {generating ? "Generating…" : "Generate Notes"}
              </button>
              {status === "generated" && <Link className="btn btn-secondary" to={`/review/${consultationId}`}>Open review</Link>}
            </div>
          </div>
          {generating && <div className="card skeleton" style={{ height: 120, marginTop: 16 }} />}
          {generationError && (
            <div className="alert alert-error" style={{ marginTop: 12 }}>
              <span className="row" style={{ gap: 8 }}>
                <AlertTriangle size={14} aria-hidden="true" /> {generationError}
                <button className="btn btn-quiet" style={{ minHeight: 28 }} onClick={generate}>Retry</button>
              </span>
            </div>
          )}
        </section>
      )}

      {consentOpen && (
        <ConsentDialog
          patient={patient}
          script={script}
          busy={consentBusy}
          onAccept={acceptConsent}
          onCancel={() => setConsentOpen(false)}
        />
      )}
      {consentOpen && !patient && <p className="alert alert-warn">Loading patient record…</p>}
    </div>
  );
}
