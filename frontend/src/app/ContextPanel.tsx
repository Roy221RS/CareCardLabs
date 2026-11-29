import { useEffect, useState } from "react";
import { useLocation } from "react-router-dom";
import { api } from "../api/client";
import { useAsync } from "../api/useAsync";
import type { ClinicalNoteSummary, Consultation, Patient, ReviewResponse } from "../lib/api-types";
import { consultationStatus, formatDateTime, initials, languageLabel } from "../lib/status";

function StatusPill({ status }: { status: string }) {
  const { label, tone } = consultationStatus(status);
  return <span className={`chip chip-${tone}`}>{label}</span>;
}

function Queue({ consultations, notes }: { consultations: Consultation[]; notes: ClinicalNoteSummary[] }) {
  return (
    <div className="stack">
      <section>
        <p className="eyebrow">Today’s queue</p>
        <h2 style={{ marginTop: 6 }}>Consultations</h2>
        <div className="list" style={{ marginTop: 12 }}>
          {consultations.slice(0, 5).map((item) => (
            <div className="list-row" key={item.id}>
              <span className="avatar">#{item.id}</span>
              <div className="list-row__main">
                <div className="list-row__title">Consultation {item.id}</div>
                <div className="list-row__meta">{formatDateTime(item.started_at ?? item.consent_given_at)}</div>
              </div>
              <StatusPill status={item.status} />
            </div>
          ))}
          {consultations.length === 0 && <p className="card__body">No consultations yet.</p>}
        </div>
      </section>
      <section>
        <p className="eyebrow">Approval queue</p>
        <h2 style={{ marginTop: 6 }}>Pending reviews</h2>
        <div className="list" style={{ marginTop: 12 }}>
          {notes.filter((note) => note.note_status === "draft").slice(0, 5).map((note) => (
            <div className="list-row" key={note.consultation_id}>
              <span className="avatar">N{note.note_id}</span>
              <div className="list-row__main">
                <div className="list-row__title">Note {note.note_id}</div>
                <div className="list-row__meta">{languageLabel(note.care_card_language)} · v{note.note_version}</div>
              </div>
              <a className="btn btn-secondary" href={`/review/${note.consultation_id}`}>Review</a>
            </div>
          ))}
          {notes.every((note) => note.note_status !== "draft") && <p className="card__body">No notes waiting.</p>}
        </div>
      </section>
    </div>
  );
}

function PatientDetail({ patient }: { patient: Patient | null }) {
  if (!patient) return <p className="card__body">Pick a patient to see their summary.</p>;
  return (
    <div className="stack">
      <div className="row">
        <span className="avatar">{initials(patient.name)}</span>
        <div>
          <h2>{patient.name}</h2>
          <p className="list-row__meta">{patient.age_years} years · {patient.weight_kg} kg · {languageLabel(patient.preferred_language)}</p>
        </div>
      </div>
      <div>
        <p className="eyebrow">Allergies</p>
        <p style={{ marginTop: 8 }}>{patient.allergies.length ? patient.allergies.join(", ") : "None stated"}</p>
      </div>
      <div>
        <p className="eyebrow">Active medicines</p>
        <p style={{ marginTop: 8 }}>{patient.active_medicines.length ? patient.active_medicines.join(", ") : "None stated"}</p>
      </div>
      <span className="chip chip-synthetic">Synthetic patient</span>
    </div>
  );
}

function ReviewContext({ review }: { review: ReviewResponse | null }) {
  if (!review) return <p className="card__body">No review loaded yet.</p>;
  const open = review.flags.filter((flag) => flag.status === "open");
  return (
    <div className="stack">
      <div>
        <p className="eyebrow">Patient</p>
        <h2 style={{ marginTop: 6 }}>{review.patient.name}</h2>
        <p className="card__body">{review.patient.age_years} years · {review.patient.weight_kg} kg</p>
      </div>
      <div>
        <p className="eyebrow">Card language</p>
        <p style={{ marginTop: 6 }}>{languageLabel(review.consultation.care_card_language ?? review.consultation.detected_language)}</p>
      </div>
      <div>
        <p className="eyebrow">Safety flags</p>
        <div className="stack" style={{ marginTop: 10 }}>
          {review.flags.slice(0, 6).map((flag) => (
            <div className={`flag ${flag.status !== "open" ? "flag--resolved" : ""}`} key={flag.id}>
              <div className="flag__title">{flag.type.replaceAll("_", " ")}</div>
              <div className="flag__meta">{flag.severity} · {flag.status}</div>
            </div>
          ))}
          {review.flags.length === 0 && <p className="card__body">No safety flags recorded.</p>}
        </div>
      </div>
      <p className="alert alert-info">{open.length ? `${open.length} issue${open.length === 1 ? "" : "s"} to resolve before approval.` : "No open issues."}</p>
    </div>
  );
}

export function ContextPanel() {
  const location = useLocation();
  const [selectedPatient, setSelectedPatient] = useState<Patient | null>(null);
  const consultations = useAsync(() => api.consultations(), []);
  const notes = useAsync(() => api.clinicalNotes(), []);

  const patientId = new URLSearchParams(location.search).get("patient");
  const consultationMatch = /^\/(?:consult|review)\/(\d+)/.exec(location.pathname);
  const review = useAsync(
    () => (consultationMatch ? api.review(Number(consultationMatch[1])) : Promise.resolve(null)),
    [consultationMatch?.[1] ?? ""],
  );

  useEffect(() => {
    if (!patientId || location.pathname !== "/patients") {
      setSelectedPatient(null);
      return;
    }
    let active = true;
    api.patient(Number(patientId)).then((patient) => active && setSelectedPatient(patient)).catch(() => undefined);
    return () => {
      active = false;
    };
  }, [patientId, location.pathname]);

  let body: React.ReactNode;
  if (location.pathname === "/patients") {
    body = <PatientDetail patient={selectedPatient} />;
  } else if (consultationMatch) {
    body = <ReviewContext review={review.data ?? null} />;
  } else if (location.pathname === "/consultations") {
    body = <Queue consultations={consultations.data ?? []} notes={notes.data ?? []} />;
  } else if (location.pathname === "/clinical-notes") {
    body = <Queue consultations={consultations.data ?? []} notes={notes.data ?? []} />;
  } else {
    body = <Queue consultations={consultations.data ?? []} notes={notes.data ?? []} />;
  }

  return (
    <section aria-label="Context panel">
      <p className="eyebrow">CareCardLabs</p>
      <h2 style={{ marginTop: 6, marginBottom: 24 }}>
        {location.pathname === "/patients" ? "Patient detail" : consultationMatch ? "Consultation context" : "OPD context"}
      </h2>
      {body}
    </section>
  );
}
