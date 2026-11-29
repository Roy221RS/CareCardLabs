import { useEffect, useState } from "react";
import { ArrowRight, Mic, ShieldCheck } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import { useAsync } from "../api/useAsync";
import { useApp } from "../app/AppContext";
import { useStartConsultation } from "../app/useStartConsultation";
import { ConsentDialog } from "../components/ConsentDialog";
import { LanguagePicker, type CardLanguage } from "../components/LanguagePicker";
import { StatusChip } from "../components/StatusChip";
import { VoiceCommandBar } from "../components/VoiceCommandBar";
import { VoiceHint } from "../components/VoiceHint";
import type { DemoScript } from "../lib/api-types";
import { formatDateTime } from "../lib/status";
import type { VoiceCommand } from "../voice/commands";

export function Overview() {
  const { settings, updateSettings, notify } = useApp();
  const [params] = useSearchParams();
  const patients = useAsync(() => api.patients(), []);
  const consultations = useAsync(() => api.consultations(), []);
  const notes = useAsync(() => api.clinicalNotes(), []);
  const scripts = useAsync(() => api.demoScripts(), []);
  const start = useStartConsultation(settings.defaultScriptId);

  const [patientId, setPatientId] = useState<number | null>(null);
  const [demoMode, setDemoMode] = useState(Boolean(settings.defaultScriptId));
  const [scriptId, setScriptId] = useState(settings.defaultScriptId ?? "");
  const [language, setLanguage] = useState<CardLanguage>(settings.defaultLanguage);

  useEffect(() => {
    if (params.get("demo") === "1") setDemoMode(true);
  }, [params]);

  useEffect(() => {
    const script = document.createElement("script");
    script.type = "module";
    script.src = "/assets/moments/moments.js";
    document.head.appendChild(script);
    return () => script.remove();
  }, []);

  const patientList = patients.data ?? [];
  const selectedPatient = patientList.find((item) => item.id === patientId) ?? patientList[0] ?? null;
  const scriptList = scripts.data ?? [];
  const selectedScript = scriptList.find((item) => item.id === scriptId) ?? null;
  const effectiveScript = demoMode ? selectedScript : null;
  const draftNote = (notes.data ?? []).find((row) => row.note_status === "draft");
  const consultationRows = consultations.data ?? [];
  const approvedCount = consultationRows.filter((row) => row.status === "approved").length;
  const pendingCount = (notes.data ?? []).filter((row) => row.note_status === "draft").length;

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (target && ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return;
      if (event.key.toLowerCase() !== "d" || event.metaKey || event.ctrlKey || event.altKey) return;
      if (!demoMode || !selectedScript) {
        notify("No demo script loaded — add one or use live recording");
        return;
      }
      const scriptPatient = patientList.find((item) => item.name === selectedScript.patient_name) ?? selectedPatient;
      start.requestStart(scriptPatient, selectedScript);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [demoMode, selectedScript, selectedPatient, patientList, notify, start]);

  const handleCommand = (command: VoiceCommand) => {
    if (command.kind === "start_consultation") {
      const match = patientList.find((item) => item.name.toLowerCase() === command.patientName?.toLowerCase());
      start.requestStart(match ?? selectedPatient, effectiveScript);
      return;
    }
    if (command.kind === "demo_mode") {
      setDemoMode(true);
      notify("Demo mode on");
      return;
    }
    notify("Use this command on the consultation or review screen");
  };

  return (
    <div className="stack enter-once">
      <div className="workspace-ground" data-fx aria-hidden="true" />
      <header className="page-head">
        <div>
          <p className="eyebrow">OPD workspace</p>
          <h1 style={{ marginTop: 6 }}>Bilingual OPD Voice Co-Pilot</h1>
          <p className="lede">Capture a consented consultation, review the note, then share the care card.</p>
          <button
            className="btn btn-primary"
            style={{ marginTop: 16 }}
            onClick={() => start.requestStart(selectedPatient, effectiveScript)}
          >
            Start consultation
          </button>
        </div>
        <div className="hero-preview" data-ui aria-hidden="true">
          <div className="hero-preview__bar">
            <span className="chip chip-active"><ShieldCheck size={12} aria-hidden="true" /> Consent first</span>
            <span className="chip chip-synthetic">Bilingual</span>
          </div>
          <div className="hero-preview__line"><Mic size={14} aria-hidden="true" /> Transcript with source</div>
          <div className="hero-preview__line"><span className="hero-preview__dot" /> Review before share</div>
        </div>
      </header>

      <div className="grid grid-3">
        <section className="card card--mint card--link">
          <span className="avatar" style={{ background: "rgba(255,255,255,.7)" }}>
            <Mic size={18} aria-hidden="true" />
          </span>
          <h2 className="card__title" style={{ marginTop: 16 }}>Start consultation</h2>
          <p className="card__body">Capture a consultation, generate notes and build a care card.</p>
          <div className="card__footer">
            <div>
              <p className="eyebrow">Next step</p>
              <button
                className="btn btn-quiet"
                style={{ minHeight: 28, padding: 0 }}
                onClick={() => start.requestStart(selectedPatient, effectiveScript)}
              >
                {selectedPatient ? `For ${selectedPatient.name}` : "Pick a patient"}
              </button>
              <VoiceHint command="start consultation" />
            </div>
            <button
              className="arrow-disc"
              aria-label="Start consultation"
              onClick={() => start.requestStart(selectedPatient, effectiveScript)}
            >
              <ArrowRight size={18} />
            </button>
          </div>
        </section>

        <section className="card card--cream card--link">
          <span className="avatar">CC</span>
          <h2 className="card__title" style={{ marginTop: 16 }}>
            {draftNote ? "Continue review" : "No note waiting"}
          </h2>
          <p className="card__body">
            {draftNote
              ? `Note ${draftNote.note_id} is ready for review on consultation ${draftNote.consultation_id}.`
              : "Finish a consultation to generate a draft note."}
          </p>
          <div className="card__footer">
            <div>
              <p className="eyebrow">Clinical notes</p>
              {draftNote && <Link className="btn btn-quiet" style={{ minHeight: 28, padding: 0 }} to={`/review/${draftNote.consultation_id}`}>Open review</Link>}
            </div>
            <Link className="arrow-disc" aria-label="Open clinical notes" to="/clinical-notes">
              <ArrowRight size={18} />
            </Link>
          </div>
        </section>

        <section className="card" data-moment="counter-rolls">
          <p className="eyebrow">Today</p>
          <div className="row" style={{ alignItems: "flex-end", gap: 24, marginTop: 12 }}>
            <div>
              <p className="metric" data-count>{consultationRows.length}</p>
              <p className="metric-label">consultations stored</p>
            </div>
            <div>
              <p className="metric" data-count>{pendingCount}</p>
              <p className="metric-label">notes to review</p>
            </div>
          </div>
          <div className="card__footer">
            <div>
              <p className="eyebrow">Approved cards</p>
              <p style={{ fontWeight: 700 }}>{approvedCount}</p>
            </div>
          </div>
        </section>
      </div>

      <section className="card">
        <div className="row-between">
          <div>
            <p className="eyebrow">Stored records</p>
            <h2 style={{ marginTop: 4 }}>Consultation activity</h2>
          </div>
          <p className="field__hint">No trend history is stored, so no chart is drawn.</p>
        </div>
        <div className="list" style={{ marginTop: 12 }}>
          {consultationRows.slice(0, 4).map((row) => (
            <div className="list-row" key={row.id}>
              <span className="avatar">#{row.id}</span>
              <div className="list-row__main">
                <div className="list-row__title">Consultation {row.id}</div>
                <div className="list-row__meta">Patient {row.patient_id} · {formatDateTime(row.started_at ?? row.consent_given_at)}</div>
              </div>
              <StatusChip status={row.status} />
            </div>
          ))}
          {consultationRows.length === 0 && <p className="card__body">No consultations stored yet.</p>}
        </div>
      </section>

      <section className="card">
        <div className="row-between">
          <div>
            <p className="eyebrow">Demo controls</p>
            <h2 style={{ marginTop: 4 }}>Choose how to capture</h2>
          </div>
          <span className="chip chip-synthetic">Local setting</span>
        </div>
        <div className="grid grid-3" style={{ marginTop: 16 }}>
          <div className="stack">
            <div className="field">
              <label htmlFor="demo-patient">Patient</label>
              <select id="demo-patient" value={selectedPatient?.id ?? ""} onChange={(event) => setPatientId(Number(event.target.value))}>
                {patientList.map((item) => <option value={item.id} key={item.id}>{item.name}</option>)}
                {patientList.length === 0 && <option value="">No synthetic patients loaded</option>}
              </select>
            </div>
            <label className="toggle">
              <input
                type="checkbox"
                checked={demoMode}
                onChange={(event) => setDemoMode(event.target.checked)}
              />
              Demo mode
            </label>
          </div>
          <div className="field">
            <label htmlFor="demo-script">Demo script</label>
            <select
              id="demo-script"
              value={scriptId}
              onChange={(event) => {
                setScriptId(event.target.value);
                updateSettings({ defaultScriptId: event.target.value || null });
              }}
              disabled={!demoMode}
            >
              <option value="">No script selected</option>
              {scriptList.map((item: DemoScript) => (
                <option value={item.id} key={item.id}>{item.id} · {item.segment_count} segments</option>
              ))}
            </select>
            <span className="field__hint">{scriptList.length === 0 ? "No demo scripts are loaded in this build." : "Press D to open consent for this script."}</span>
          </div>
          <div className="stack">
            <LanguagePicker
              value={language}
              onChange={(value) => {
                setLanguage(value);
                updateSettings({ defaultLanguage: value });
              }}
              label="Intended card language"
            />
            <p className="field__hint">Use Start consultation above; consent opens first.</p>
          </div>
        </div>
      </section>

      <VoiceCommandBar onCommand={handleCommand} placeholder="start consultation for Ramesh, demo mode" />
      <ConsentDialog
        patient={start.patient}
        script={start.script}
        busy={start.busy}
        onAccept={start.accept}
        onCancel={start.cancel}
      />
    </div>
  );
}
