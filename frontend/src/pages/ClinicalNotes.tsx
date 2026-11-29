import { FileDown, MessageCircle } from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import { useAsync } from "../api/useAsync";
import { useApp } from "../app/AppContext";
import { StatusChip } from "../components/StatusChip";
import type { Patient } from "../lib/api-types";
import { formatDateTime, initials, languageLabel } from "../lib/status";

export function ClinicalNotes() {
  const { search } = useApp();
  const notes = useAsync(() => api.clinicalNotes(), []);
  const patients = useAsync(() => api.patients(), []);
  const rows = notes.data ?? [];
  const patientList = patients.data ?? [];
  const needle = search.trim().toLowerCase();
  const filtered = rows.filter((row) => {
    const patient = patientList.find((item) => item.id === row.patient_id);
    return !needle || patient?.name.toLowerCase().includes(needle) || String(row.note_id).includes(needle);
  });
  const patientFor = (id: number): Patient | null => patientList.find((item) => item.id === id) ?? null;

  return (
    <div className="stack enter-once">
      <header className="page-head">
        <div>
          <p className="eyebrow">Clinical notes</p>
          <h1 style={{ marginTop: 6 }}>Notes and care cards</h1>
          <p className="lede">Open drafts to review. Print and share become available after approval.</p>
        </div>
        <span className="chip chip-neutral">{rows.length} notes</span>
      </header>

      {notes.loading && <div className="card skeleton" style={{ height: 220 }} />}
      {notes.error && <p className="alert alert-error">{notes.error}</p>}

      <section className="card">
        <div className="list">
          {filtered.map((row) => {
            const patient = patientFor(row.patient_id);
            const approved = Boolean(row.approved_at);
            return (
              <div className="list-row" key={row.consultation_id}>
                <span className="avatar">{patient ? initials(patient.name) : `N${row.note_id}`}</span>
                <div className="list-row__main">
                  <div className="list-row__title">{patient?.name ?? `Patient ${row.patient_id}`}</div>
                  <div className="list-row__meta">
                    Note {row.note_id} · v{row.note_version} · updated {formatDateTime(row.note_updated_at)}
                    {row.approved_at ? ` · approved ${formatDateTime(row.approved_at)}` : ""}
                  </div>
                  <div className="row" style={{ marginTop: 6, flexWrap: "wrap" }}>
                    <StatusChip status={row.note_status} />
                    {row.care_card_id && (
                      <span className="chip chip-neutral">
                        Card {row.care_card_id} · {languageLabel(row.care_card_language)} · v{row.care_card_version ?? "—"}
                      </span>
                    )}
                  </div>
                </div>
                <div className="btn-row">
                  <Link className="btn btn-secondary" to={`/review/${row.consultation_id}`}>
                    {approved ? "Open approved card" : "Open review"}
                  </Link>
                  {approved && (
                    <>
                      <Link className="btn btn-secondary" to={`/review/${row.consultation_id}?print=card`}>
                        <FileDown size={14} aria-hidden="true" /> Print
                      </Link>
                      <Link className="btn btn-primary" to={`/review/${row.consultation_id}?share=1`}>
                        <MessageCircle size={14} aria-hidden="true" /> Share
                      </Link>
                    </>
                  )}
                </div>
              </div>
            );
          })}
          {!notes.loading && rows.length === 0 && (
            <p className="card__body">No notes generated yet — finish a consultation first.</p>
          )}
          {!notes.loading && rows.length > 0 && filtered.length === 0 && (
            <p className="card__body">No notes match this search.</p>
          )}
        </div>
      </section>
    </div>
  );
}
