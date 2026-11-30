import { useState } from "react";
import type { ManualEntry, MissingField } from "../lib/api-types";

function entryId(): string {
  return `manual-${Date.now().toString(36)}`;
}

function adviceCategory(path: string): "diet" | "rest" | "hydration" | "red_flag" | "follow_up" | "general" {
  if (path.includes("red_flag")) return "red_flag";
  if (path.includes("follow_up")) return "follow_up";
  if (path.includes("diet")) return "diet";
  if (path.includes("rest")) return "rest";
  if (path.includes("hydration")) return "hydration";
  return "general";
}

function manualValue(field: MissingField, raw: string): unknown {
  const text = raw.trim();
  if (!text) return null;

  if (field.kind === "string") return text;

  if (/^[\[{]/.test(text)) {
    try {
      return JSON.parse(text);
    } catch {
      // Fall through to the plain-text builders below.
    }
  }

  if (field.kind === "string_list") return text;

  switch (field.kind) {
    case "symptom_list":
      return { id: entryId(), name: text };
    case "vital_list": {
      const [name, ...rest] = text.split(/\s+/);
      return { id: entryId(), name, value: rest.join(" ") || text, unit: null };
    }
    case "medicine_list":
      return { id: entryId(), brand: text, frequency: null, duration: null, timing: null };
    case "advice_list":
      return {
        id: entryId(),
        text,
        category: adviceCategory(field.path),
        source_segment_ids: [],
      };
    case "list":
      return { text };
    default:
      return text;
  }
}

function fieldKey(field: MissingField): string {
  return `${field.target}:${field.path}`;
}

export function MissingFieldsPanel({
  fields,
  readOnly,
  onSave,
}: {
  fields: MissingField[];
  readOnly: boolean;
  onSave: (entry: ManualEntry) => Promise<void>;
}) {
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState<string | null>(null);

  const save = async (field: MissingField, key: string) => {
    setSaving(key);
    try {
      await onSave({
        target: field.target,
        field_path: field.path,
        value: manualValue(field, drafts[key] ?? ""),
      });
      setDrafts((current) => ({ ...current, [key]: "" }));
    } finally {
      setSaving(null);
    }
  };

  return (
    <div className="stack" style={{ gap: 12 }}>
      <div className="row-between">
        <div>
          <p className="eyebrow">Doctor entry</p>
          <h2 style={{ marginTop: 4 }}>Missing information</h2>
        </div>
        <span className="chip chip-review">{fields.length} open</span>
      </div>
      <p className="field__hint">
        Values typed here are tagged as doctor-entered. They are never reported as unsourced extractions.
      </p>

      {fields.length === 0 ? (
        <p className="card__body">Nothing is missing — every reviewed field has a value.</p>
      ) : (
        <div className="grid grid-2">
          {fields.map((field) => {
            const key = fieldKey(field);
            const inputId = `missing-${field.target}-${field.path.replaceAll(".", "-")}`;
            return (
              <div className="field" key={key}>
                <label htmlFor={inputId}>{field.label}</label>
                <input
                  id={inputId}
                  value={drafts[key] ?? ""}
                  readOnly={readOnly}
                  placeholder={field.kind.endsWith("list") ? "Type a value or paste JSON" : "Type a value"}
                  onChange={(event) => setDrafts((current) => ({ ...current, [key]: event.target.value }))}
                />
                <div className="row-between" style={{ marginTop: 6 }}>
                  <span className="chip chip-neutral">
                    {field.target === "note" ? "Note" : "Care card"} · {field.kind.replaceAll("_", " ")}
                  </span>
                  <button
                    className="btn btn-secondary"
                    style={{ minHeight: 32 }}
                    disabled={readOnly || saving === key || !drafts[key]?.trim()}
                    onClick={() => void save(field, key)}
                  >
                    {saving === key ? "Saving…" : "Save"}
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
