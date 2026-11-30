import { ArrowRight } from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { useAsync } from "../api/useAsync";
import { useApp } from "../app/AppContext";
import { StatusChip } from "../components/StatusChip";
import type { Consultation, Patient } from "../lib/api-types";
import { formatDateTime, initials, languageLabel } from "../lib/status";

function nextAction(consultation: Consultation) {
  if (consultation.status === "consent_pending" || consultation.status === "recording") {
    return { label: "Continue", to: `/consult/${consultation.id}` };
  }
  if (consultation.status === "approved") {
    return { label: "View approved card", to: `/review/${consultation.id}` };
  }
  return { label: "Review", to: `/review/${consultation.id}` };
}

function patientFor(consultation: Consultation, patients: Patient[]): Patient | null {
  return patients.find((patient) => patient.id === consultation.patient_id) ?? null;
}

export function Consultations() {
  const { search } = useApp();
  const consultations = useAsync(() => api.consultations(), []);
  const patients = useAsync(() => api.patients(), []);
  const rows = consultations.data ?? [];
  const patientList = patients.data ?? [];
  const needle = search.trim().toLowerCase();
  const filtered = rows.filter((row) => {
    const patient = patientFor(row, patientList);
    return !needle || patient?.name.toLowerCase().includes(needle) || String(row.id).includes(needle);
  });

  return (
    <div className="stack enter-once">
      <header className="page-head">
        <div>
          <p className="eyebrow">Consultation queue</p>
          <h1 style={{ marginTop: 6 }}>Consultations</h1>
          <p className="lede">Resume a session, review a draft or open an approved card.</p>
        </div>
        <span className="chip chip-neutral">{rows.length} stored</span>
      </header>

      {consultations.loading && <div className="card skeleton" style={{ height: 220 }} />}
      {consultations.error && <p className="alert alert-error">{consultations.error}</p>}

      <section className="card">
        <div className="list">
          {filtered.map((row) => {
            const patient = patientFor(row, patientList);
            const action = nextAction(row);
            return (
              <div className="list-row" key={row.id}>
                <span className="avatar">{patient ? initials(patient.name) : `#${row.id}`}</span>
                <div className="list-row__main">
                  <div className="list-row__title">{patient?.name ?? `Patient ${row.patient_id}`}</div>
                  <div className="list-row__meta">
                    Consultation {row.id} · started {formatDateTime(row.started_at ?? row.consent_given_at)}
                    {row.ended_at ? ` · ended ${formatDateTime(row.ended_at)}` : ""}
                    {row.approved_at ? ` · approved ${formatDateTime(row.approved_at)}` : ""}
                  </div>
                  <div className="row" style={{ marginTop: 6, flexWrap: "wrap" }}>
                    <StatusChip status={row.status} />
                    <span className="chip chip-neutral">{languageLabel(row.care_card_language ?? row.detected_language)}</span>
                    {row.demo_script_id && <span className="chip chip-synthetic">Demo: {row.demo_script_id}</span>}
                  </div>
                </div>
                <Link className="btn btn-secondary" to={action.to}>
                  {action.label} <ArrowRight size={14} aria-hidden="true" />
                </Link>
              </div>
            );
          })}
          {!consultations.loading && rows.length === 0 && (
            <p className="card__body">No consultations yet — start one from Overview.</p>
          )}
          {!consultations.loading && rows.length > 0 && filtered.length === 0 && (
            <p className="card__body">No consultations match this search.</p>
          )}
        </div>
      </section>
    </div>
  );
}
