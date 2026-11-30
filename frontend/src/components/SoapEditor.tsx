import { useEffect, useState } from "react";
import { ExternalLink } from "lucide-react";
import type { Medicine, Segment, SoapNote } from "../lib/api-types";
import { sourceSegmentIds } from "../lib/sourceHighlight";
import { MedicineTable, type MedicineDraft } from "./MedicineTable";

type Draft = {
  chief_complaint: string;
  history_notes: string;
  provisional_diagnosis: string;
  follow_up: string;
};

function draftFrom(note: SoapNote): Draft {
  return {
    chief_complaint: note.subjective.chief_complaint ?? "",
    history_notes: note.subjective.history_notes ?? "",
    provisional_diagnosis: note.assessment.provisional_diagnosis ?? "",
    follow_up: note.plan.follow_up ?? "",
  };
}

export function SoapEditor({
  note,
  segments,
  highlighted,
  onPatch,
  onSource,
  onEditMedicine,
  onRemoveMedicine,
  readOnly,
  editingMedicineId,
  medicineDraft,
  onMedicineDraftChange,
  onSaveMedicineEdit,
  onCancelMedicineEdit,
}: {
  note: SoapNote;
  segments: Segment[];
  highlighted: number[];
  onPatch: (fieldPath: string, value: unknown) => void;
  onSource: (ids: number[], label: string) => void;
  onEditMedicine: (medicine: Medicine) => void;
  onRemoveMedicine: (medicine: Medicine) => void;
  readOnly: boolean;
  editingMedicineId: string | null;
  medicineDraft: MedicineDraft | null;
  onMedicineDraftChange: (draft: MedicineDraft) => void;
  onSaveMedicineEdit: () => void;
  onCancelMedicineEdit: () => void;
}) {
  const [draft, setDraft] = useState<Draft>(() => draftFrom(note));
  useEffect(() => setDraft(draftFrom(note)), [note]);

  const editable = !readOnly;
  const sourceButton = (ids: number[], label: string) => (
    <button
      className="btn btn-quiet"
      style={{ minHeight: 28, padding: "0 4px" }}
      onClick={() => onSource(ids, label)}
      aria-label={`Show source for ${label}`}
    >
      <ExternalLink size={12} aria-hidden="true" /> Source
    </button>
  );

  const provenance = (ids: number[], source: string | null | undefined, label: string) => {
    if (source === "doctor_manual") {
      return <span className="chip chip-approved">Doctor entered</span>;
    }
    if (ids.length > 0) return sourceButton(ids, label);
    return <span className="chip chip-review">Unsourced</span>;
  };

  return (
    <div className="stack" style={{ gap: 12 }}>
      <section className="soap-group">
        <h3>S — Subjective</h3>
        <div className="field">
          <label htmlFor="soap-chief">Chief complaint</label>
          <textarea
            id="soap-chief"
            value={draft.chief_complaint}
            readOnly={!editable}
            onChange={(event) => setDraft({ ...draft, chief_complaint: event.target.value })}
            onBlur={() => onPatch("subjective.chief_complaint", draft.chief_complaint || null)}
          />
        </div>
        <div className="field" style={{ marginTop: 8 }}>
          <label htmlFor="soap-history">History</label>
          <textarea
            id="soap-history"
            value={draft.history_notes}
            readOnly={!editable}
            onChange={(event) => setDraft({ ...draft, history_notes: event.target.value })}
            onBlur={() => onPatch("subjective.history_notes", draft.history_notes || null)}
          />
        </div>
        <div className="row" style={{ marginTop: 8, flexWrap: "wrap" }}>
          {note.subjective.symptoms.map((symptom) => (
            <span className="chip" key={symptom.id}>
              {symptom.name}
              {symptom.duration ? ` · ${symptom.duration}` : ""}
              {provenance(sourceSegmentIds(symptom, segments), symptom.source, symptom.name)}
            </span>
          ))}
          {note.subjective.symptoms.length === 0 && <span className="chip chip-neutral">Symptoms not stated</span>}
        </div>
      </section>

      <section className="soap-group">
        <h3>O — Objective</h3>
        <div className="row" style={{ flexWrap: "wrap" }}>
          {note.objective.vitals.map((vital) => (
            <span className="chip" key={vital.id}>
              {vital.name}: {vital.value} {vital.unit ?? ""}
              {provenance(sourceSegmentIds(vital, segments), vital.source, vital.name)}
            </span>
          ))}
          {note.objective.vitals.length === 0 && <span className="chip chip-neutral">Vitals not stated</span>}
        </div>
      </section>

      <section className="soap-group">
        <h3>A — Assessment</h3>
        <div className="field">
          <label htmlFor="soap-diagnosis">Provisional diagnosis</label>
          <textarea
            id="soap-diagnosis"
            value={draft.provisional_diagnosis}
            readOnly={!editable}
            onChange={(event) => setDraft({ ...draft, provisional_diagnosis: event.target.value })}
            onBlur={() => onPatch("assessment.provisional_diagnosis", draft.provisional_diagnosis || null)}
          />
        </div>
        <div className="row" style={{ marginTop: 8, flexWrap: "wrap" }}>
          {note.assessment.icd10_suggested && (
            <span className="chip chip-review">
              ICD-10 suggested: {note.assessment.icd10_suggested.code} {note.assessment.icd10_suggested.label}
            </span>
          )}
          {provenance(note.assessment.source_segment_ids, undefined, "assessment")}
        </div>
      </section>

      <section className="soap-group">
        <h3>P — Plan</h3>
        <MedicineTable
          medicines={note.plan.medicines}
          segments={segments}
          highlighted={highlighted}
          onSource={onSource}
          onEdit={onEditMedicine}
          onRemove={onRemoveMedicine}
          readOnly={readOnly}
          editingMedicineId={editingMedicineId}
          draft={medicineDraft}
          onDraftChange={onMedicineDraftChange}
          onSaveEdit={onSaveMedicineEdit}
          onCancelEdit={onCancelMedicineEdit}
        />
        <div className="field" style={{ marginTop: 12 }}>
          <label htmlFor="soap-follow-up">Follow-up</label>
          <textarea
            id="soap-follow-up"
            value={draft.follow_up}
            readOnly={!editable}
            onChange={(event) => setDraft({ ...draft, follow_up: event.target.value })}
            onBlur={() => onPatch("plan.follow_up", draft.follow_up || null)}
          />
        </div>
        <div className="row" style={{ marginTop: 8, flexWrap: "wrap" }}>
          {note.plan.advice.map((item) => (
            <span className="chip" key={item.id}>
              {item.text}
              {item.category !== "general" ? ` · ${item.category.replaceAll("_", " ")}` : ""}
              {provenance(item.source_segment_ids, item.source, item.text)}
            </span>
          ))}
          {note.missing_fields.map((field) => (
            <span className="chip chip-review" key={field}>Not stated: {field.replaceAll("_", " ")}</span>
          ))}
          {note.doctor_entered.map((field) => (
            <span className="chip chip-approved" key={`entered-${field}`}>Doctor entered: {field.split(".").at(-1)?.replaceAll("_", " ")}</span>
          ))}
        </div>
      </section>
    </div>
  );
}
