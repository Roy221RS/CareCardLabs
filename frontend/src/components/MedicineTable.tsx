import { Fragment, useEffect, useRef } from "react";
import { ExternalLink, Trash2 } from "lucide-react";
import type { Medicine, Segment } from "../lib/api-types";
import { sourceSegmentIds } from "../lib/sourceHighlight";

export type MedicineDraft = {
  brand: string;
  dose: string;
  frequency: string;
  timing: string;
  duration: string;
};

export function medicineDraft(medicine: Medicine): MedicineDraft {
  return {
    brand: medicine.brand,
    dose: medicine.dose ?? "",
    frequency: medicine.frequency ?? "",
    timing: medicine.timing ?? "",
    duration: medicine.duration ?? "",
  };
}

const FIELD_LABELS: Record<keyof MedicineDraft, string> = {
  brand: "Medicine",
  dose: "Dose",
  frequency: "Frequency",
  timing: "Timing",
  duration: "Duration",
};

export function MedicineTable({
  medicines,
  segments,
  highlighted,
  onSource,
  onEdit,
  onRemove,
  readOnly,
  editingMedicineId,
  draft,
  onDraftChange,
  onSaveEdit,
  onCancelEdit,
}: {
  medicines: Medicine[];
  segments: Segment[];
  highlighted: number[];
  onSource: (ids: number[], label: string) => void;
  onEdit: (medicine: Medicine) => void;
  onRemove: (medicine: Medicine) => void;
  readOnly: boolean;
  editingMedicineId: string | null;
  draft: MedicineDraft | null;
  onDraftChange: (draft: MedicineDraft) => void;
  onSaveEdit: () => void;
  onCancelEdit: () => void;
}) {
  const editorRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!editingMedicineId) return;
    const onMouseDown = (event: MouseEvent) => {
      if (!editorRef.current?.contains(event.target as Node)) onCancelEdit();
    };
    document.addEventListener("mousedown", onMouseDown);
    return () => document.removeEventListener("mousedown", onMouseDown);
  }, [editingMedicineId, onCancelEdit]);

  if (medicines.length === 0) {
    return <p className="card__body">Not stated</p>;
  }

  const provenance = (medicine: Medicine, ids: number[]) => {
    if (medicine.source === "doctor_command") {
      return <span className="chip chip-review">Doctor added</span>;
    }
    if (medicine.source === "doctor_manual") {
      return <span className="chip chip-approved">Doctor entered</span>;
    }
    if (ids.length > 0) {
      return (
        <button
          className="btn btn-quiet"
          style={{ minHeight: 28, padding: "0 4px" }}
          onClick={() => onSource(ids, medicine.brand)}
          aria-label={`Show source for ${medicine.brand}`}
        >
          <ExternalLink size={12} aria-hidden="true" /> Source
        </button>
      );
    }
    return <span className="chip chip-review">Unsourced</span>;
  };

  return (
    <table className="medicine-table">
      <thead>
        <tr>
          <th>Medicine</th>
          <th>Dose / frequency</th>
          <th>Timing</th>
          <th>Duration</th>
          <th><span className="sr-only">Actions</span></th>
        </tr>
      </thead>
      <tbody>
        {medicines.map((medicine) => {
          const ids = sourceSegmentIds(medicine, segments);
          const isHighlighted = ids.some((id) => highlighted.includes(id));
          const isEditing = editingMedicineId === medicine.id;
          return (
            <Fragment key={medicine.id}>
              <tr>
                <td>
                  <button
                    className="btn btn-quiet"
                    style={{ minHeight: 32, padding: 0, textAlign: "left" }}
                    onClick={() => onSource(ids, medicine.brand)}
                  >
                    {medicine.brand}
                    <ExternalLink size={12} aria-hidden="true" />
                  </button>
                  {medicine.correction_confirmed && medicine.corrected && (
                    <div className="field__hint">
                      Confirmed: {medicine.corrected.previous} → {medicine.corrected.final}
                    </div>
                  )}
                  {provenance(medicine, ids)}
                  {isHighlighted && <span className="field__hint">Source highlighted</span>}
                </td>
                <td>{[medicine.dose, medicine.frequency].filter(Boolean).join(" · ") || "Not stated"}</td>
                <td>{medicine.timing || "Not stated"}</td>
                <td>{medicine.duration || "Not stated"}</td>
                <td>
                  {!readOnly && (
                    <span className="row" style={{ gap: 2 }}>
                      <button
                        className="btn btn-quiet"
                        style={{ minHeight: 32 }}
                        aria-expanded={isEditing}
                        aria-controls={isEditing ? `medicine-editor-${medicine.id}` : undefined}
                        onClick={() => onEdit(medicine)}
                      >
                        Edit
                      </button>
                      <button
                        className="btn btn-quiet"
                        style={{ minHeight: 32, color: "var(--danger)" }}
                        aria-label={`Remove ${medicine.brand}`}
                        onClick={() => onRemove(medicine)}
                      >
                        <Trash2 size={14} aria-hidden="true" />
                      </button>
                    </span>
                  )}
                </td>
              </tr>
              {isEditing && draft && (
                <tr>
                  <td colSpan={5}>
                    <div
                      className="medicine-editor"
                      id={`medicine-editor-${medicine.id}`}
                      role="group"
                      aria-label={`Edit ${medicine.brand}`}
                      ref={editorRef}
                    >
                      <p className="eyebrow">Edit medicine</p>
                      <div className="grid grid-2" style={{ marginTop: 8 }}>
                        {(Object.keys(draft) as (keyof MedicineDraft)[]).map((field) => (
                          <div className="field" key={field}>
                            <label htmlFor={`medicine-edit-${field}`}>{FIELD_LABELS[field]}</label>
                            <input
                              id={`medicine-edit-${field}`}
                              value={draft[field]}
                              onChange={(event) => onDraftChange({ ...draft, [field]: event.target.value })}
                            />
                          </div>
                        ))}
                      </div>
                      <div className="btn-row" style={{ marginTop: 12 }}>
                        <button className="btn btn-primary" onClick={onSaveEdit}>Save edit</button>
                        <button className="btn btn-secondary" onClick={onCancelEdit}>Cancel</button>
                      </div>
                    </div>
                  </td>
                </tr>
              )}
            </Fragment>
          );
        })}
      </tbody>
    </table>
  );
}
