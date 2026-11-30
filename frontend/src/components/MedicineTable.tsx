import { ExternalLink, Trash2 } from "lucide-react";
import type { Medicine, Segment } from "../lib/api-types";
import { sourceSegmentIds } from "../lib/sourceHighlight";

export function MedicineTable({
  medicines,
  segments,
  highlighted,
  onSource,
  onEdit,
  onRemove,
  readOnly,
}: {
  medicines: Medicine[];
  segments: Segment[];
  highlighted: number[];
  onSource: (ids: number[], label: string) => void;
  onEdit: (medicine: Medicine) => void;
  onRemove: (medicine: Medicine) => void;
  readOnly: boolean;
}) {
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
          return (
            <tr key={medicine.id}>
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
                    <button className="btn btn-quiet" style={{ minHeight: 32 }} onClick={() => onEdit(medicine)}>Edit</button>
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
          );
        })}
      </tbody>
    </table>
  );
}
