import { useCallback, useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { CheckCircle2, Mic } from "lucide-react";
import { api, ApiError } from "../api/client";
import { useApp } from "../app/AppContext";
import { ApproveBar } from "../components/ApproveBar";
import { AudioPlayer } from "../components/AudioPlayer";
import { CareCardPreview } from "../components/CareCardPreview";
import { LanguagePicker, type CardLanguage } from "../components/LanguagePicker";
import { LiveTranscript } from "../components/LiveTranscript";
import { PrintView, type PrintMode } from "../components/PrintView";
import { SafetyPanel } from "../components/SafetyPanel";
import { SoapEditor } from "../components/SoapEditor";
import { StatusChip } from "../components/StatusChip";
import { UnclearPrompt } from "../components/UnclearPrompt";
import { VoiceCommandBar } from "../components/VoiceCommandBar";
import { WhatsAppDialog } from "../components/WhatsAppDialog";
import type { ManualEntry, Medicine, ReviewResponse, SafetyFlag, SoapNote } from "../lib/api-types";
import { sourceSegmentIds } from "../lib/sourceHighlight";
import type { VoiceAction } from "../voice/commands";
import { MissingFieldsPanel } from "../components/MissingFieldsPanel";

type MedicineDraft = {
  brand: string;
  dose: string;
  frequency: string;
  timing: string;
  duration: string;
};

function draftFrom(medicine: Medicine): MedicineDraft {
  return {
    brand: medicine.brand,
    dose: medicine.dose ?? "",
    frequency: medicine.frequency ?? "",
    timing: medicine.timing ?? "",
    duration: medicine.duration ?? "",
  };
}

function flagMessage(flag: SafetyFlag): string {
  return flag.message || "Medicine name unclear. Confirm or edit the medicine.";
}

export function Review() {
  const { id } = useParams();
  const consultationId = Number(id);
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const { notify, settings } = useApp();
  const [data, setData] = useState<ReviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [highlighted, setHighlighted] = useState<number[]>([]);
  const [printMode, setPrintMode] = useState<PrintMode>("emr");
  const [approveOpen, setApproveOpen] = useState(false);
  const [approving, setApproving] = useState(false);
  const [reopenOpen, setReopenOpen] = useState(false);
  const [reopening, setReopening] = useState(false);
  const [shareOpen, setShareOpen] = useState(false);
  const [playSignal, setPlaySignal] = useState(0);
  const [language, setLanguage] = useState<CardLanguage>(settings.defaultLanguage);
  const [generating, setGenerating] = useState(false);
  const [editing, setEditing] = useState<Medicine | null>(null);
  const [draft, setDraft] = useState<MedicineDraft>({ brand: "", dose: "", frequency: "", timing: "", duration: "" });

  const load = useCallback(async () => {
    if (!Number.isFinite(consultationId)) return;
    setLoading(true);
    try {
      const result = await api.review(consultationId);
      setData(result);
      setLanguage((result.consultation.care_card_language as CardLanguage) ?? settings.defaultLanguage);
      setError(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Could not load the review");
    } finally {
      setLoading(false);
    }
  }, [consultationId, settings.defaultLanguage]);

  useEffect(() => {
    void load();
  }, [load]);

  const consultation = data?.consultation ?? null;
  const patient = data?.patient ?? null;
  const note = data?.note ?? null;
  const card = data?.care_card ?? null;
  const flags = data?.flags ?? [];
  const segments = data?.segments ?? [];
  const approved = consultation?.status === "approved";
  const approvedAt = consultation?.approved_at ?? null;
  const openFlags = flags.filter((flag) => flag.status === "open");
  // Backend approval only rejects block/warn flags; info flags are advisory.
  const blockingFlags = openFlags.filter(
    (flag) => flag.severity === "block" || flag.severity === "warn",
  );
  const unclearFlag = openFlags.find((flag) => /unclear|correction/i.test(flag.type));

  const focusSource = useCallback((ids: number[], _label: string) => {
    setHighlighted(ids);
    if (ids[0]) {
      document.getElementById(`segment-${ids[0]}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  }, []);

  useEffect(() => {
    if (!approved) return;
    const share = params.get("share");
    const print = params.get("print");
    if (share === "1") setShareOpen(true);
    if (print === "emr" || print === "card") {
      setPrintMode(print);
      window.setTimeout(() => window.print(), 80);
    }
  }, [approved, params]);

  const patchNote = async (fieldPath: string, value: unknown, remove = false) => {
    if (!data?.note_id || approved) return;
    try {
      const result = await api.patchNote(data.note_id, { field_path: fieldPath, value, remove });
      setData((current) => current ? {
        ...current,
        note: result.note as SoapNote,
        flags: result.flags,
      } : current);
    } catch (reason) {
      notify(reason instanceof Error ? reason.message : "Could not save this edit");
    }
  };

  const patchCard = async (fieldPath: string, value: unknown, remove = false) => {
    if (!data?.care_card_id || approved) return;
    try {
      const result = await api.patchCareCard(data.care_card_id, { field_path: fieldPath, value, remove });
      setData((current) => current ? { ...current, card: result.care_card, flags: result.flags } : current);
    } catch (reason) {
      notify(reason instanceof Error ? reason.message : "Could not save this edit");
    }
  };

  const saveManualEntry = async (entry: ManualEntry) => {
    if (approved) return;
    try {
      const result = await api.manualEntry(consultationId, entry);
      // Re-read the review so missing_fields and any cross-field sync are fresh.
      const refreshed = await api.review(consultationId);
      setData(refreshed);
      notify(result.care_card_synced ? "Saved as doctor-entered and synced to the care card" : "Saved as doctor-entered");
    } catch (reason) {
      notify(reason instanceof Error ? reason.message : "Could not save this value");
    }
  };

  const resolve = async (flag: SafetyFlag, action: "resolved" | "acknowledged", resolutionNote: string) => {
    try {
      const updated = await api.resolveFlag(flag.id, action, resolutionNote || undefined);
      setData((current) => current ? {
        ...current,
        flags: current.flags.map((item) => item.id === updated.id ? updated : item),
      } : current);
      notify(`${flag.type.replaceAll("_", " ")} ${action}`);
    } catch (reason) {
      notify(reason instanceof Error ? reason.message : "Could not resolve this issue");
    }
  };

  const approve = async () => {
    if (!data || approving || blockingFlags.length > 0) return;
    setApproving(true);
    try {
      const result = await api.approve(consultationId);
      setData({ ...data, consultation: { ...data.consultation, status: "approved", approved_at: result.approved_at } });
      setApproveOpen(false);
      notify("Approved by Dr. Demo");
    } catch (reason) {
      notify(reason instanceof ApiError ? reason.message : "Could not approve this note");
    } finally {
      setApproving(false);
    }
  };

  const reopen = async () => {
    if (!approved || reopening) return;
    setReopening(true);
    try {
      await api.reopen(consultationId);
      await load();
      setReopenOpen(false);
      notify("Note reopened for editing");
    } catch (reason) {
      notify(reason instanceof Error ? reason.message : "Could not reopen this note");
    } finally {
      setReopening(false);
    }
  };

  const removeMedicine = async (medicine: Medicine) => {
    await patchNote("plan.medicines", { id: medicine.id }, true);
    await patchCard("medicine_schedule", { medicine_id: medicine.id }, true);
    notify(`${medicine.brand} removed`);
  };

  const openEditor = (medicine: Medicine) => {
    setEditing(medicine);
    setDraft(draftFrom(medicine));
  };

  const saveEdit = async () => {
    if (!editing) return;
    const updated: Medicine = {
      ...editing,
      brand: draft.brand || editing.brand,
      dose: draft.dose || null,
      frequency: draft.frequency || null,
      timing: draft.timing || null,
      duration: draft.duration || null,
    };
    await patchNote(`plan.medicines.${editing.id}`, updated);
    const days = Number.parseInt(draft.duration, 10);
    await patchCard(`medicine_schedule.${editing.id}.days`, Number.isFinite(days) ? days : null);
    setEditing(null);
  };

  const generate = async (selectedLanguage: CardLanguage) => {
    setGenerating(true);
    try {
      await api.generate(consultationId, selectedLanguage);
      await load();
      notify("Note and care card generated");
    } catch (reason) {
      notify(reason instanceof Error ? reason.message : "Could not generate notes — retry");
    } finally {
      setGenerating(false);
    }
  };

  const addVoiceMedicine = async (action: Extract<VoiceAction, { type: "add_medicine" }>) => {
    if (!note || approved) {
      notify("No editable note is available for this command");
      return;
    }
    let brand = action.medicine;
    let generic: string | null = null;
    let strength: string | null = null;
    try {
      const match = await api.drugMatch(action.medicine);
      brand = match.brand;
      generic = match.generic_salts.length ? match.generic_salts.join(", ") : null;
      strength = match.strength;
    } catch {
      notify(`"${action.medicine}" was not found in the drug catalog — nothing added`);
      return;
    }
    const id = `voice-${Date.now().toString(36)}`;
    const next: Medicine = {
      id,
      brand,
      generic,
      strength,
      dose: null,
      frequency: action.frequency,
      duration: action.duration,
      timing: null,
      corrected: null,
      correction_confirmed: false,
      source_segment_ids: [],
      source: "doctor_command",
    };
    await patchNote("plan.medicines", next);
    if (data?.care_card_id) {
      await patchCard("medicine_schedule", {
        medicine_id: id,
        name_local: brand,
        morning: false,
        afternoon: false,
        night: false,
        food: null,
        days: Number.parseInt(action.duration ?? "", 10) || null,
        instruction_local: null,
        source: "doctor_command",
      });
    }
    notify(`${brand} added by doctor command`);
  };

  const handleVoice = async (action: VoiceAction) => {
    switch (action.type) {
      case "start_consultation":
        navigate("/");
        return;
      case "generate_notes":
        await generate(language);
        return;
      case "generate_card":
        await generate(action.language);
        return;
      case "change_timing": {
        const medicine = note?.plan.medicines.find((item) => item.brand.toLowerCase().includes(action.medicine.toLowerCase()));
        if (!medicine) {
          notify(`Could not find ${action.medicine} in the note`);
          return;
        }
        await patchNote(`plan.medicines.${medicine.id}.timing`, action.timing);
        if (data?.care_card_id) {
          await patchCard(`medicine_schedule.${medicine.id}.food`, action.timing);
        }
        notify(`${medicine.brand} timing changed`);
        return;
      }
      case "remove_medicine": {
        const medicine = note?.plan.medicines.find((item) => item.brand.toLowerCase().includes(action.medicine.toLowerCase()));
        if (!medicine) {
          notify(`Could not find ${action.medicine} in the note`);
          return;
        }
        await removeMedicine(medicine);
        return;
      }
      case "add_medicine":
        await addVoiceMedicine(action);
        return;
      case "play_card":
        setPlaySignal((value) => value + 1);
        return;
      case "open_approval":
        if (approved) notify("This note is already approved");
        else if (blockingFlags.length) notify(`${blockingFlags.length} issues must be resolved first`);
        else setApproveOpen(true);
        return;
      case "acknowledge": {
        if (blockingFlags[0]) await resolve(blockingFlags[0], "acknowledged", "Acknowledged by doctor command");
        else notify("No open issues");
        return;
      }
      case "confirm_value":
      case "confirm_medicine": {
        const medicine = note?.plan.medicines.find((item) => item.corrected && !item.correction_confirmed);
        if (!medicine) {
          notify("Nothing is waiting for confirmation");
          return;
        }
        const next = {
          ...medicine,
          correction_confirmed: true,
          frequency: action.type === "confirm_value" ? action.value : medicine.frequency,
          brand: action.type === "confirm_medicine" ? action.medicine : medicine.brand,
        };
        await patchNote(`plan.medicines.${medicine.id}`, next);
        return;
      }
      case "share_whatsapp":
        if (approved && data?.care_card_id) setShareOpen(true);
        else notify("WhatsApp share opens after approval");
        return;
      case "export_pdf":
        if (!approved) {
          notify("Export opens after approval");
          return;
        }
        setPrintMode("emr");
        window.setTimeout(() => window.print(), 80);
        return;
    }
  };

  const print = (mode: PrintMode) => {
    setPrintMode(mode);
    window.setTimeout(() => window.print(), 80);
  };

  const correctionMedicine = useMemo(
    () => note?.plan.medicines.find((item) => item.corrected && !item.correction_confirmed) ?? null,
    [note],
  );

  if (!Number.isFinite(consultationId)) {
    return <p className="card alert alert-error">Open a consultation from the queue.</p>;
  }
  if (loading && !data) return <div className="card skeleton" style={{ height: 420 }} />;
  if (error) return <p className="card alert alert-error">{error}</p>;
  if (!data || !patient) return <p className="card card__body">No review data found.</p>;

  return (
    <div className="stack enter-once">
      <header className="page-head">
        <div>
          <p className="eyebrow">Review · consultation {consultationId}</p>
          <h1 style={{ marginTop: 6 }}>{patient.name}</h1>
          <p className="lede">Verify the note against the transcript, resolve issues, then approve.</p>
        </div>
        <div className="row">
          <StatusChip status={consultation?.status ?? "generated"} />
          {approved && <span className="chip chip-approved"><CheckCircle2 size={12} aria-hidden="true" /> Read only</span>}
          {approved && (
            <button className="btn btn-secondary btn-small" onClick={() => setReopenOpen(true)}>
              Reopen for editing
            </button>
          )}
        </div>
      </header>

      {!note && (
        <section className="card">
          <p className="eyebrow">No note yet</p>
          <h2 style={{ marginTop: 4 }}>Generate the draft note</h2>
          <div className="row-between" style={{ marginTop: 16, flexWrap: "wrap" }}>
            <LanguagePicker value={language} onChange={setLanguage} />
            <button className="btn btn-primary" onClick={() => void generate(language)} disabled={generating}>
              {generating ? "Generating…" : "Generate Notes"}
            </button>
          </div>
          {generating && <div className="card skeleton" style={{ height: 120, marginTop: 16 }} />}
        </section>
      )}

      {unclearFlag && !approved && (
        <UnclearPrompt
          message={flagMessage(unclearFlag)}
          onConfirm={() => {
            if (correctionMedicine) void patchNote(`plan.medicines.${correctionMedicine.id}`, {
              ...correctionMedicine,
              correction_confirmed: true,
            });
            else void resolve(unclearFlag, "acknowledged", "Confirmed by doctor");
          }}
          onEdit={() => {
            const medicine = note?.plan.medicines.find((item) => item.id === unclearFlag.related_item_id || item.brand === unclearFlag.related_item_id);
            if (medicine) openEditor(medicine);
            else notify("Edit the medicine in the plan table");
          }}
          onReRecord={() => navigate(`/consult/${consultationId}`)}
        />
      )}

      <section className="card" aria-label="Missing information">
        <MissingFieldsPanel
          fields={data.missing_fields ?? []}
          readOnly={approved}
          onSave={(entry) => saveManualEntry(entry)}
        />
      </section>

      <div className="review-grid">
        <section className="card review-panel" aria-label="Transcript">
          <div className="row-between">
            <div>
              <p className="eyebrow">Transcript</p>
              <h2 style={{ marginTop: 4 }}>Source audio</h2>
            </div>
            <span className="chip chip-neutral">{segments.length} segments</span>
          </div>
          <div style={{ marginTop: 12 }}>
            <LiveTranscript segments={segments} highlighted={highlighted} onRelabel={() => notify("Relabel during capture")} />
          </div>
        </section>

        <section className="card review-panel" aria-label="SOAP note editor">
          <div className="row-between">
            <div>
              <p className="eyebrow">Clinical note</p>
              <h2 style={{ marginTop: 4 }}>SOAP editor</h2>
            </div>
            <span className="chip chip-neutral">{approved ? "Read only" : note ? "Draft" : "Empty"}</span>
          </div>
          <div style={{ marginTop: 12 }}>
            {note ? (
              <SoapEditor
                note={note}
                segments={segments}
                highlighted={highlighted}
                onPatch={(fieldPath, value) => void patchNote(fieldPath, value)}
                onSource={focusSource}
                onEditMedicine={openEditor}
                onRemoveMedicine={(medicine) => void removeMedicine(medicine)}
                readOnly={approved}
              />
            ) : (
              <p className="card__body">No note generated yet.</p>
            )}
          </div>
        </section>

        <section className="card review-panel" aria-label="Care card preview">
          <div className="row-between">
            <div>
              <p className="eyebrow">Patient view</p>
              <h2 style={{ marginTop: 4 }}>Care card</h2>
            </div>
            <span className="chip chip-neutral">{data.consultation.care_card_language ?? "language not set"}</span>
          </div>
          <div style={{ marginTop: 12 }}>
            <CareCardPreview card={card} />
            <div style={{ marginTop: 16 }}>
              <AudioPlayer careCardId={data.care_card_id} card={card} approved={approved} playSignal={playSignal} />
            </div>
          </div>
        </section>
      </div>

      <section className="card" aria-label="Safety issues">
        <div className="row-between">
          <div>
            <p className="eyebrow">Safety checks</p>
            <h2 style={{ marginTop: 4 }}>Issues to resolve</h2>
          </div>
          <span className="chip chip-review">{openFlags.length} open</span>
        </div>
        <div style={{ marginTop: 12 }}>
          <SafetyPanel
            flags={flags}
            onResolve={(flag, action, noteText) => void resolve(flag, action, noteText)}
            onJump={(flag) => {
              const medicine = note?.plan.medicines.find((item) => item.id === flag.related_item_id || item.brand === flag.related_item_id);
              if (medicine) focusSource(sourceSegmentIds(medicine, segments), medicine.brand);
            }}
            readOnly={approved}
          />
        </div>
      </section>

      <ApproveBar
        openCount={blockingFlags.length}
        approvedAt={approvedAt}
        onApprove={() => setApproveOpen(true)}
        onPrintEmr={() => print("emr")}
        onPrintCard={() => print("card")}
        onWhatsApp={() => setShareOpen(true)}
      />

      <VoiceCommandBar onCommand={(action) => void handleVoice(action)} disabled={generating} placeholder="next issue, play card, export PDF" />

      <PrintView mode={printMode} patient={patient} note={note} card={card} approvedAt={approvedAt} />

      {approveOpen && (
        <div className="modal-backdrop" role="presentation" onMouseDown={() => setApproveOpen(false)}>
          <section
            className="modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="approve-title"
            onMouseDown={(event) => event.stopPropagation()}
          >
            <p className="eyebrow">Final check</p>
            <h2 id="approve-title" className="modal__title" style={{ marginTop: 8 }}>Approve this note?</h2>
            <p className="lede">This locks the note and care card. Patient sharing and print become available.</p>
            <div className="btn-row" style={{ marginTop: 20 }}>
              <button className="btn btn-primary" onClick={() => void approve()} disabled={approving}>
                {approving ? "Approving…" : "Approve as Dr. Demo"}
              </button>
              <button className="btn btn-secondary" onClick={() => setApproveOpen(false)}>Keep reviewing</button>
            </div>
            <p className="field__hint" style={{ marginTop: 12 }}>Voice “approve” only opens this dialog.</p>
          </section>
        </div>
      )}

      {reopenOpen && (
        <div className="modal-backdrop" role="presentation" onMouseDown={() => setReopenOpen(false)}>
          <section
            className="modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="reopen-title"
            onMouseDown={(event) => event.stopPropagation()}
          >
            <p className="eyebrow">Edit approved note</p>
            <h2 id="reopen-title" className="modal__title" style={{ marginTop: 8 }}>Reopen for editing?</h2>
            <p className="lede">This unlocks the note, care card, missing fields, and SOAP editor. The change is recorded in the audit log; approve again when finished.</p>
            <div className="btn-row" style={{ marginTop: 20 }}>
              <button className="btn btn-primary" onClick={() => void reopen()} disabled={reopening}>
                {reopening ? "Reopening…" : "Reopen for editing"}
              </button>
              <button className="btn btn-secondary" onClick={() => setReopenOpen(false)}>Keep locked</button>
            </div>
          </section>
        </div>
      )}

      {editing && (
        <div className="modal-backdrop" role="presentation" onMouseDown={() => setEditing(null)}>
          <section
            className="modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="medicine-title"
            onMouseDown={(event) => event.stopPropagation()}
          >
            <p className="eyebrow">Edit medicine</p>
            <h2 id="medicine-title" className="modal__title" style={{ marginTop: 8 }}>{editing.brand}</h2>
            <div className="grid grid-2" style={{ marginTop: 16 }}>
              {(Object.keys(draft) as (keyof MedicineDraft)[]).map((field) => (
                <div className="field" key={field}>
                  <label htmlFor={`edit-${field}`}>{field}</label>
                  <input
                    id={`edit-${field}`}
                    value={draft[field]}
                    onChange={(event) => setDraft({ ...draft, [field]: event.target.value })}
                  />
                </div>
              ))}
            </div>
            <div className="btn-row" style={{ marginTop: 20 }}>
              <button className="btn btn-primary" onClick={() => void saveEdit()}>Save edit</button>
              <button className="btn btn-secondary" onClick={() => setEditing(null)}>Cancel</button>
            </div>
          </section>
        </div>
      )}

      {shareOpen && data.care_card_id && patient && (
        <WhatsAppDialog
          careCardId={data.care_card_id}
          patientPhone={patient.phone ?? ""}
          onClose={() => setShareOpen(false)}
        />
      )}

      {!approved && (
        <p className="field__hint">
          Outputs unlock after approval. <Link to="/clinical-notes">Back to clinical notes</Link>
        </p>
      )}
      <span className="voice-hint" aria-hidden="true"><Mic size={12} /> Voice commands work after End Consultation</span>
    </div>
  );
}
