import { ArrowRight, Pill, ShieldAlert } from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import { useAsync } from "../api/useAsync";
import { useApp } from "../app/AppContext";
import { useStartConsultation } from "../app/useStartConsultation";
import { ConsentDialog } from "../components/ConsentDialog";
import { VoiceCommandBar } from "../components/VoiceCommandBar";
import { VoiceHint } from "../components/VoiceHint";
import { initials, languageLabel } from "../lib/status";
import type { VoiceCommand } from "../voice/commands";

export function Patients() {
  const { search, settings } = useApp();
  const [params, setParams] = useSearchParams();
  const patients = useAsync(() => api.patients(), []);
  const scripts = useAsync(() => api.demoScripts(), []);
  const start = useStartConsultation(settings.defaultScriptId);
  const rows = patients.data ?? [];
  const filtered = rows.filter((patient) => {
    const needle = search.trim().toLowerCase();
    return !needle || patient.name.toLowerCase().includes(needle) || patient.allergies.join(" ").toLowerCase().includes(needle);
  });
  const selectedId = Number(params.get("patient"));
  const selected = rows.find((patient) => patient.id === selectedId) ?? null;
  const script = (scripts.data ?? []).find((item) => item.id === settings.defaultScriptId) ?? null;

  const handleCommand = (command: VoiceCommand) => {
    if (command.kind === "start_consultation") {
      const match = rows.find((item) => item.name.toLowerCase() === command.patientName?.toLowerCase());
      start.requestStart(match ?? selected, script);
      return;
    }
    if (command.kind === "demo_mode") {
      start.requestStart(selected, (scripts.data ?? [])[0] ?? null);
      return;
    }
    return;
  };

  return (
    <div className="stack enter-once">
      <header className="page-head">
        <div>
          <p className="eyebrow">Patient list</p>
          <h1 style={{ marginTop: 6 }}>Synthetic patients</h1>
          <p className="lede">Every record here is generated for the demo. Pick a patient to see their summary.</p>
        </div>
        <span className="chip chip-synthetic">{rows.length} records</span>
      </header>

      {patients.loading && (
        <div className="grid grid-2">
          <div className="card skeleton" style={{ height: 180 }} />
          <div className="card skeleton" style={{ height: 180 }} />
        </div>
      )}
      {patients.error && <p className="alert alert-error">{patients.error}</p>}

      <div className="grid grid-2">
        {filtered.map((patient) => (
          <article
            className={`card card--link${selected?.id === patient.id ? " card--active" : ""}`}
            key={patient.id}
            onClick={() => setParams({ patient: String(patient.id) })}
          >
            <div className="row-between">
              <span className="avatar">{initials(patient.name)}</span>
              <span className="chip chip-synthetic">Synthetic patient</span>
            </div>
            <h2 className="card__title" style={{ marginTop: 16 }}>{patient.name}</h2>
            <p className="card__body">{patient.age_years} years · {patient.weight_kg} kg · {languageLabel(patient.preferred_language)}</p>
            <div className="row" style={{ marginTop: 12, flexWrap: "wrap" }}>
              <span className="chip chip-review">
                <ShieldAlert size={12} aria-hidden="true" />
                {patient.allergies.length ? `Allergy: ${patient.allergies.join(", ")}` : "No allergies stated"}
              </span>
              <span className="chip">
                <Pill size={12} aria-hidden="true" />
                {patient.active_medicines.length ? patient.active_medicines.join(", ") : "No active medicines"}
              </span>
            </div>
            <div className="card__footer">
              <VoiceHint command={`start consultation for ${patient.name}`} />
              <button
                className="arrow-disc"
                aria-label={`Start consultation for ${patient.name}`}
                onClick={(event) => {
                  event.stopPropagation();
                  setParams({ patient: String(patient.id) });
                  start.requestStart(patient, script);
                }}
              >
                <ArrowRight size={18} />
              </button>
            </div>
          </article>
        ))}
      </div>
      {!patients.loading && filtered.length === 0 && (
        <p className="card card__body">{rows.length === 0 ? "No synthetic patients loaded." : "No patients match this search."}</p>
      )}

      <VoiceCommandBar onCommand={handleCommand} placeholder="start consultation for Ramesh" />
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
