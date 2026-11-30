import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { Plus, X } from "lucide-react";
import { api } from "../api/client";
import type { Patient, PatientCreate } from "../lib/api-types";

type Props = {
  patient?: Patient | null;
  onClose: () => void;
  onSaved: (patient: Patient) => void;
};

type Sex = "" | "male" | "female" | "other";
type Language = "hi" | "kn" | "en";

function ChipList({
  label,
  hint,
  items,
  draft,
  onDraftChange,
  onAdd,
  onRemove,
}: {
  label: string;
  hint: string;
  items: string[];
  draft: string;
  onDraftChange: (value: string) => void;
  onAdd: () => void;
  onRemove: (value: string) => void;
}) {
  return (
    <div className="field">
      <label>{label}</label>
      <div className="chip-editor">
        {items.map((item) => (
          <span className="chip chip-editor__item" key={item}>
            {item}
            <button
              type="button"
              className="chip-remove"
              aria-label={`Remove ${item}`}
              onClick={() => onRemove(item)}
            >
              <X size={12} aria-hidden="true" />
            </button>
          </span>
        ))}
        <input
          aria-label={`Add ${label.toLowerCase()}`}
          value={draft}
          onChange={(event) => onDraftChange(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              onAdd();
            }
          }}
          placeholder="Type and press Enter"
        />
        <button type="button" className="btn btn-secondary btn-small" onClick={onAdd} disabled={!draft.trim()}>
          <Plus size={13} aria-hidden="true" /> Add
        </button>
      </div>
      <span className="field__hint">{hint}</span>
    </div>
  );
}

export function PatientFormDialog({ patient, onClose, onSaved }: Props) {
  const editing = patient != null;
  const [name, setName] = useState(patient?.name ?? "");
  const [age, setAge] = useState(patient?.age_years?.toString() ?? "");
  const [weight, setWeight] = useState(patient?.weight_kg?.toString() ?? "");
  const [sex, setSex] = useState<Sex>(patient?.sex ?? "");
  const [phone, setPhone] = useState(patient?.phone ?? "");
  const [language, setLanguage] = useState<Language>(patient?.preferred_language ?? "en");
  const [allergies, setAllergies] = useState<string[]>(patient?.allergies ?? []);
  const [medicines, setMedicines] = useState<string[]>(patient?.active_medicines ?? []);
  const [allergyDraft, setAllergyDraft] = useState("");
  const [medicineDraft, setMedicineDraft] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!error) return;
    setError(null);
  }, [name, age, weight, sex, phone, language, allergies, medicines]);

  const addItem = (
    draft: string,
    items: string[],
    setDraft: (value: string) => void,
    setItems: (items: string[]) => void,
  ) => {
    const value = draft.trim();
    if (!value || items.includes(value)) {
      setDraft("");
      return;
    }
    setItems([...items, value]);
    setDraft("");
  };

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (saving) return;
    const payload: PatientCreate = {
      name: name.trim(),
      age_years: age === "" ? null : Number(age),
      weight_kg: weight === "" ? null : Number(weight),
      sex: sex || null,
      phone: phone.trim() || null,
      preferred_language: language,
      allergies,
      active_medicines: medicines,
    };
    setSaving(true);
    setError(null);
    try {
      const saved = editing
        ? await api.updatePatient(patient!.id, payload)
        : await api.createPatient(payload);
      onSaved(saved);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not save the patient");
      setSaving(false);
    }
  };

  return createPortal(
    <div className="modal-backdrop" role="presentation" onMouseDown={onClose}>
      <section
        className="modal modal--wide"
        role="dialog"
        aria-modal="true"
        aria-labelledby="patient-form-title"
        onMouseDown={(event) => event.stopPropagation()}
      >
        <p className="eyebrow">{editing ? "Edit record" : "New record"}</p>
        <h2 id="patient-form-title" className="modal__title" style={{ marginTop: 8 }}>
          {editing ? `Edit ${patient!.name}` : "Add a patient"}
        </h2>
        <p className="lede">
          Enter only what you were given. Blank fields stay “Not stated”; nothing is inferred or invented.
        </p>

        <form className="stack" style={{ marginTop: 20 }} onSubmit={submit}>
          <div className="field">
            <label htmlFor="patient-name">Name</label>
            <input
              id="patient-name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              required
              maxLength={120}
              autoFocus
            />
          </div>

          <div className="grid grid-2">
            <div className="field">
              <label htmlFor="patient-age">Age (years)</label>
              <input
                id="patient-age"
                type="number"
                min={0}
                max={120}
                value={age}
                onChange={(event) => setAge(event.target.value)}
                placeholder="Not stated"
              />
            </div>
            <div className="field">
              <label htmlFor="patient-weight">Weight (kg)</label>
              <input
                id="patient-weight"
                type="number"
                min={0}
                max={300}
                step="0.1"
                value={weight}
                onChange={(event) => setWeight(event.target.value)}
                placeholder="Not stated"
              />
            </div>
            <div className="field">
              <label htmlFor="patient-sex">Sex</label>
              <select id="patient-sex" value={sex} onChange={(event) => setSex(event.target.value as Sex)}>
                <option value="">Not stated</option>
                <option value="male">Male</option>
                <option value="female">Female</option>
                <option value="other">Other</option>
              </select>
            </div>
            <div className="field">
              <label htmlFor="patient-language">Preferred language</label>
              <select
                id="patient-language"
                value={language}
                onChange={(event) => setLanguage(event.target.value as Language)}
              >
                <option value="hi">Hindi</option>
                <option value="kn">Kannada</option>
                <option value="en">English</option>
              </select>
            </div>
          </div>

          <div className="field">
            <label htmlFor="patient-phone">Phone (fictional demo number)</label>
            <input
              id="patient-phone"
              value={phone}
              onChange={(event) => setPhone(event.target.value)}
              inputMode="tel"
              placeholder="+91 90000 00001"
            />
            <span className="field__hint">Optional. Example format only — do not enter a real patient number.</span>
          </div>

          <ChipList
            label="Allergies"
            hint="Add only allergies you were told. Leave empty if not stated."
            items={allergies}
            draft={allergyDraft}
            onDraftChange={setAllergyDraft}
            onAdd={() => addItem(allergyDraft, allergies, setAllergyDraft, setAllergies)}
            onRemove={(value) => setAllergies(allergies.filter((item) => item !== value))}
          />
          <ChipList
            label="Active medicines"
            hint="Add only current medicines you were told. Leave empty if not stated."
            items={medicines}
            draft={medicineDraft}
            onDraftChange={setMedicineDraft}
            onAdd={() => addItem(medicineDraft, medicines, setMedicineDraft, setMedicines)}
            onRemove={(value) => setMedicines(medicines.filter((item) => item !== value))}
          />

          {error && <p className="alert alert-error">{error}</p>}

          <div className="btn-row">
            <button className="btn btn-primary" type="submit" disabled={saving || !name.trim()}>
              {saving ? "Saving…" : editing ? "Save changes" : "Add patient"}
            </button>
            <button className="btn btn-secondary" type="button" onClick={onClose} disabled={saving}>
              Cancel
            </button>
          </div>
        </form>
      </section>
    </div>,
    document.body,
  );
}
