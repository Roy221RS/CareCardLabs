import type { CareCard, Patient, SoapNote } from "../lib/api-types";
import { formatDateTime, languageLabel } from "../lib/status";

export type PrintMode = "emr" | "card";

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
  return (
    <>
      <article className="print-view" data-active={mode === "emr" ? "true" : "false"} aria-hidden={mode !== "emr"}>
        <p className="eyebrow">CareCardLabs · EMR export</p>
        <h1>Patient consultation record</h1>
        <p style={{ marginTop: 8 }}>
          {patient.name} · {patient.age_years} years · {patient.weight_kg} kg · {languageLabel(patient.preferred_language)}
        </p>
        <p className="field__hint">Approved by Dr. Demo{approvedAt ? ` at ${formatDateTime(approvedAt)}` : ""}</p>
        {note ? (
          <>
            <h2>Subjective</h2>
            <p>{note.subjective.chief_complaint ?? "Not stated"}</p>
            <p>{note.subjective.history_notes ?? ""}</p>
            <ul>
              {note.subjective.symptoms.map((symptom) => (
                <li key={symptom.id}>{symptom.name}{symptom.duration ? ` — ${symptom.duration}` : ""}</li>
              ))}
            </ul>
            <h2>Objective</h2>
            <ul>
              {note.objective.vitals.map((vital) => (
                <li key={vital.id}>{vital.name}: {vital.value} {vital.unit ?? ""}</li>
              ))}
            </ul>
            <h2>Assessment</h2>
            <p>{note.assessment.provisional_diagnosis ?? "Not stated"}</p>
            {note.assessment.icd10_suggested && (
              <p className="field__hint">
                ICD-10 suggested: {note.assessment.icd10_suggested.code} {note.assessment.icd10_suggested.label}
              </p>
            )}
            <h2>Plan</h2>
            <table>
              <thead>
                <tr><th>Medicine</th><th>Frequency</th><th>Timing</th><th>Duration</th></tr>
              </thead>
              <tbody>
                {note.plan.medicines.map((medicine) => (
                  <tr key={medicine.id}>
                    <td>{medicine.brand}</td>
                    <td>{[medicine.dose, medicine.frequency].filter(Boolean).join(" · ") || "Not stated"}</td>
                    <td>{medicine.timing ?? "Not stated"}</td>
                    <td>{medicine.duration ?? "Not stated"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p>{note.plan.follow_up ?? ""}</p>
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
            <tr><th>Medicine</th><th>When</th><th>With food</th><th>Days</th></tr>
          </thead>
          <tbody>
            {(card?.medicine_schedule ?? []).map((item) => (
              <tr key={item.medicine_id}>
                <td>{item.name_local}</td>
                <td>
                  {[
                    item.morning ? "Morning" : "",
                    item.afternoon ? "Afternoon" : "",
                    item.night ? "Night" : "",
                  ].filter(Boolean).join(", ") || "Not stated"}
                </td>
                <td>{item.food ?? "Not stated"}</td>
                <td>{item.days ?? "Not stated"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <h2>Care</h2>
        <ul>
          {(card?.diet ?? []).map((line, index) => <li key={`diet-${index}`}>{line}</li>)}
          {card?.rest && <li>{card.rest}</li>}
          {card?.hydration && <li>{card.hydration}</li>}
        </ul>
        {card && card.red_flags.length > 0 && (
          <section className="print-flags">
            <h2>Red flags</h2>
            <ul>{card.red_flags.map((line, index) => <li key={`red-${index}`}>{line}</li>)}</ul>
          </section>
        )}
        {card?.follow_up && <p style={{ marginTop: 12 }}>Follow-up: {card.follow_up}</p>}
      </article>
    </>
  );
}
