import { useState } from "react";
import { ArrowRight, Pencil, Pill, Plus, ShieldAlert } from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import { useAsync } from "../api/useAsync";
import { useApp } from "../app/AppContext";
import { useStartConsultation } from "../app/useStartConsultation";
import { ConsentDialog } from "../components/ConsentDialog";
import { PatientFormDialog } from "../components/PatientFormDialog";
import { VoiceCommandBar } from "../components/VoiceCommandBar";
import { VoiceHint } from "../components/VoiceHint";
import { initials, languageLabel } from "../lib/status";
import type { Patient } from "../lib/api-types";
import type { VoiceAction } from "../voice/commands";

export function Patients() {
  const { search, settings, notify } = useApp();
  const [params, setParams] = useSearchParams();
  const patients = useAsync(() => api.patients(), []);
  const scripts = useAsync(() => api.demoScripts(), []);
  const start = useStartConsultation(settings.defaultScriptId);
  const [formOpen, setFormOpen] = useState(false);
  const [editingPatient, setEditingPatient] = useState<Patient | null>(null);
  const rows = patients.data ?? [];
  const filtered = rows.filter((patient) => {
    const needle = search.trim().toLowerCase();
    return !needle || patient.name.toLowerCase().includes(needle) || patient.allergies.join(" ").toLowerCase().includes(needle);
  });
  const selectedId = Number(params.get("patient"));
  const selected = rows.find((patient) => patient.id === selectedId) ?? null;
  const script = (scripts.data ?? []).find((item) => item.id === settings.defaultScriptId) ?? null;

  const openNew = () => {
    setEditingPatient(null);
    setFormOpen(true);
  };

  const openEdit = (patient: Patient) => {
    setEditingPatient(patient);
    setFormOpen(true);
  };

  const handleSaved = (patient: Patient) => {
    setFormOpen(false);
    patients.reload();
    setParams({ patient: String(patient.id) });
    notify(editingPatient ? "Patient updated" : "Patient added");
  };

  const handleCommand = (action: VoiceAction) => {
    if (action.type === "start_consultation") {
      const wantsDemo = /demo/i.test(action.utterance);
      start.requestStart(selected, wantsDemo ? (scripts.data ?? [])[0] ?? null : script);
    }
  };

  return (
    <div className="stack enter-once">
      <header className="page-head">
        <div>
          <p className="eyebrow">Patient list</p>
          <h1 style={{ marginTop: 6 }}>Patients</h1>
          <p className="lede">Add the patient before starting a consultation. Blank clinical fields stay “Not stated” — nothing is inferred.</p>
        </div>
        <div className="row">
          <span className="chip chip-synthetic">{rows.length} records</span>
          <button className="btn btn-primary" onClick={openNew}>
            <Plus size={15} aria-hidden="true" /> Add patient
          </button>
        </div>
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
              <div className="row">
                <span className="chip chip-synthetic">Local record</span>
                <button
                  className="icon-button"
                  aria-label={`Edit ${patient.name}`}
                  title="Edit patient"
                  onClick={(event) => {
                    event.stopPropagation();
                    openEdit(patient);
                  }}
                >
                  <Pencil size={14} />
                </button>
              </div>
            </div>
            <h2 className="card__title" style={{ marginTop: 16 }}>{patient.name}</h2>
            <p className="card__body">
              {patient.age_years != null ? `${patient.age_years} years` : "Age not stated"} ·{" "}
              {patient.weight_kg != null ? `${patient.weight_kg} kg` : "Weight not stated"} ·{" "}
              {languageLabel(patient.preferred_language)}
            </p>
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
              <VoiceHint command="start consultation" />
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
        <div className="card card__body">
          {rows.length === 0 ? "No patients yet — add one to begin." : "No patients match this search."}
        </div>
      )}

      <VoiceCommandBar onCommand={handleCommand} placeholder="start consultation, demo mode" />
      <ConsentDialog
        patient={start.patient}
        script={start.script}
        busy={start.busy}
        onAccept={start.accept}
        onCancel={start.cancel}
      />
      {formOpen && (
        <PatientFormDialog
          key={editingPatient?.id ?? "new"}
          patient={editingPatient}
          onClose={() => setFormOpen(false)}
          onSaved={handleSaved}
        />
      )}
    </div>
  );
}
