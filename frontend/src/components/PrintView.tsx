import type { CareCard, Patient, SoapNote } from "../lib/api-types";
import { formatDateTime, languageLabel } from "../lib/status";

export type PrintMode = "emr" | "card";

function valueOrNotStated(value: string | number | null | undefined): string {
  return value === null || value === undefined || value === "" ? "Not stated" : String(value);
}

function provenanceLabel(source: string | null | undefined, ids: number[]): string {
  if (source === "doctor_manual") return "Doctor entered";
  if (source === "doctor_command") return "Doctor added";
  if (ids.length > 0) return `Source segments ${ids.join(", ")}`;
  return "Unsourced";
}

function enteredPaths(paths: string[]): string {
  return paths.length > 0 ? paths.map((path) => path.replaceAll("_", " ")).join(", ") : "None";
}

export function PrintView({
  mode,
  patient,
  note,
  card,
  approvedAt,
}: {
  mode: PrintMode;
  patient: Patient;
  note: SoapNote | null;
  card: CareCard | null;
  approvedAt: string | null;
}) {
  const careLines = [...(card?.diet ?? []), card?.rest, card?.hydration].filter(
    (line): line is string => Boolean(line),
  );
  return (
    <>
      <article className="print-view" data-active={mode === "emr" ? "true" : "false"} aria-hidden={mode !== "emr"}>
        <p className="eyebrow">CareCardLabs · EMR export</p>
        <h1>Patient consultation record</h1>
        <p style={{ marginTop: 8 }}>
          {patient.name} · {valueOrNotStated(patient.age_years)} years · {valueOrNotStated(patient.weight_kg)} kg · {languageLabel(patient.preferred_language)}
        </p>
        <p className="field__hint">Approved by Dr. Demo{approvedAt ? ` at ${formatDateTime(approvedAt)}` : ""}</p>
        {note ? (
          <>
            <h2>Subjective</h2>
            <p>{valueOrNotStated(note.subjective.chief_complaint)}</p>
            <p>{valueOrNotStated(note.subjective.history_notes)}</p>
            <ul>
              {note.subjective.symptoms.length > 0
                ? note.subjective.symptoms.map((symptom) => (
                    <li key={symptom.id}>
                      {symptom.name}{symptom.duration ? ` — ${symptom.duration}` : ""}
                      {" · "}{provenanceLabel(symptom.source, symptom.source_segment_ids)}
                    </li>
                  ))
                : <li>Not stated</li>}
            </ul>
            <h2>Objective</h2>
            <ul>
              {note.objective.vitals.length > 0
                ? note.objective.vitals.map((vital) => (
                    <li key={vital.id}>
                      {vital.name}: {vital.value} {vital.unit ?? ""}
                      {" · "}{provenanceLabel(vital.source, vital.source_segment_ids)}
                    </li>
                  ))
                : <li>Not stated</li>}
            </ul>
            <h2>Assessment</h2>
            <p>{valueOrNotStated(note.assessment.provisional_diagnosis)}</p>
            {note.assessment.icd10_suggested && (
              <p className="field__hint">
                ICD-10 suggested: {note.assessment.icd10_suggested.code} {note.assessment.icd10_suggested.label}
              </p>
            )}
            <p className="field__hint">Source: {provenanceLabel(undefined, note.assessment.source_segment_ids)}</p>
            <h2>Plan</h2>
            <table>
              <thead>
                <tr><th>Medicine</th><th>Frequency</th><th>Timing</th><th>Duration</th><th>Source</th></tr>
              </thead>
              <tbody>
                {note.plan.medicines.length > 0
                  ? note.plan.medicines.map((medicine) => (
                      <tr key={medicine.id}>
                        <td>{medicine.brand}</td>
                        <td>{[medicine.dose, medicine.frequency].filter(Boolean).join(" · ") || "Not stated"}</td>
                        <td>{valueOrNotStated(medicine.timing)}</td>
                        <td>{valueOrNotStated(medicine.duration)}</td>
                        <td>{provenanceLabel(medicine.source, medicine.source_segment_ids)}</td>
                      </tr>
                    ))
                  : <tr><td colSpan={5}>Not stated</td></tr>}
              </tbody>
            </table>
            <p>{valueOrNotStated(note.plan.follow_up)}</p>
            <h2>Advice</h2>
            <ul>
              {note.plan.advice.length > 0
                ? note.plan.advice.map((item) => (
                    <li key={item.id}>
                      {item.text}{item.category !== "general" ? ` · ${item.category.replaceAll("_", " ")}` : ""}
                      {" · "}{provenanceLabel(item.source, item.source_segment_ids)}
                    </li>
                  ))
                : <li>Not stated</li>}
            </ul>
            <p className="field__hint">Doctor entered: {enteredPaths(note.doctor_entered)}</p>
          </>
        ) : (
          <p>No note generated.</p>
        )}
        <p style={{ marginTop: 32 }}>Doctor signature: ______________________________</p>
      </article>

      <article className="print-view" data-active={mode === "card" ? "true" : "false"} aria-hidden={mode !== "card"}>
        <p className="eyebrow">CareCardLabs · patient care card</p>
        <h1 className="care-card-print">{card?.greeting ?? "Patient instructions"}</h1>
        <p style={{ marginTop: 8 }}>{patient.name} · {languageLabel(card?.language ?? patient.preferred_language)}</p>
        <h2>Medicines</h2>
        <table>
          <thead>
            <tr><th>Medicine</th><th>When</th><th>With food</th><th>Days</th><th>Source</th></tr>
          </thead>
          <tbody>
            {(card?.medicine_schedule ?? []).length > 0
              ? (card?.medicine_schedule ?? []).map((item) => (
                  <tr key={item.medicine_id}>
                    <td>{item.name_local}</td>
                    <td>
                      {[
                        item.morning ? "Morning" : "",
                        item.afternoon ? "Afternoon" : "",
                        item.night ? "Night" : "",
                      ].filter(Boolean).join(", ") || "Not stated"}
                    </td>
                    <td>{valueOrNotStated(item.food)}</td>
                    <td>{valueOrNotStated(item.days)}</td>
                    <td>{provenanceLabel(item.source, [])}</td>
                  </tr>
                ))
              : <tr><td colSpan={5}>Not stated</td></tr>}
          </tbody>
        </table>
        <h2>Care</h2>
        <ul>
          {careLines.length > 0
            ? careLines.map((line, index) => <li key={`care-${index}`}>{line}</li>)
            : <li>Not stated</li>}
        </ul>
        <h2>Red flags</h2>
        <ul>
          {(card?.red_flags ?? []).length > 0
            ? (card?.red_flags ?? []).map((line, index) => <li key={`red-${index}`}>{line}</li>)
            : <li>Not stated</li>}
        </ul>
        <p style={{ marginTop: 12 }}>Follow-up: {valueOrNotStated(card?.follow_up)}</p>
        <p className="field__hint">Doctor entered: {enteredPaths(card?.doctor_entered ?? [])}</p>
      </article>
    </>
  );
}
