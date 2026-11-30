import type {
  CareCardResponse,
  ClinicalNoteSummary,
  Consultation,
  DemoScript,
  DrugMatch,
  GenerateResponse,
  ManualEntry,
  ManualEntryResponse,
  NoteResponse,
  Patient,
  PatientCreate,
  PatientUpdate,
  ReviewResponse,
  SafetyFlag,
  Segment,
  WhatsAppText,
} from "../lib/api-types";
import { audioExtension, normalizeAudioMime } from "../audio/mime";

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers ?? {}),
    },
  });
  if (!response.ok) {
    const detail = await response
      .json()
      .then((body: { detail?: unknown }) =>
        typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail ?? response.statusText),
      )
      .catch(() => response.statusText);
    throw new ApiError(response.status, detail || `Request failed (${response.status})`);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

const json = (method: string, body?: unknown): RequestInit => ({
  method,
  body: body === undefined ? undefined : JSON.stringify(body),
});

export const api = {
  patients: () => request<Patient[]>("/patients"),
  patient: (id: number) => request<Patient>(`/patients/${id}`),
  createPatient: (payload: PatientCreate) => request<Patient>("/patients", json("POST", payload)),
  updatePatient: (id: number, payload: PatientUpdate) =>
    request<Patient>(`/patients/${id}`, json("PATCH", payload)),
  demoScripts: () => request<DemoScript[]>("/demo/scripts"),
  consultations: () => request<Consultation[]>("/consultations"),
  clinicalNotes: () => request<ClinicalNoteSummary[]>("/clinical-notes"),

  createConsultation: (patientId: number, demoScriptId?: string | null) =>
    request<Consultation>("/consultations", json("POST", { patient_id: patientId, demo_script_id: demoScriptId ?? null })),
  consent: (id: number) => request<Consultation>(`/consultations/${id}/consent`, json("POST")),
  end: (id: number, options?: { diarize?: boolean; doctor_speaker?: string | null }) => {
    const params = new URLSearchParams();
    if (options?.diarize) params.set("diarize", "true");
    if (options?.doctor_speaker) params.set("doctor_speaker", options.doctor_speaker);
    const query = params.toString();
    return request<Consultation>(`/consultations/${id}/end${query ? `?${query}` : ""}`, json("POST"));
  },
  patchSegment: (id: number, body: { speaker?: string; text?: string; doctor_fixed?: boolean }) =>
    request<Segment>(`/segments/${id}`, json("PATCH", body)),
  pasteTranscript: (id: number, text: string) =>
    request<Segment[]>(`/consultations/${id}/transcript/paste`, json("POST", { text })),
  uploadAudio: (id: number, seq: number, blob: Blob, mime = blob.type || "audio/webm") => {
    const body = new FormData();
    body.append("seq", String(seq));
    const cleanMime = normalizeAudioMime(mime);
    body.append("mime", cleanMime);
    body.append("audio", blob, `chunk-${seq}.${audioExtension(cleanMime)}`);
    return request<Segment[]>(`/consultations/${id}/audio`, { method: "POST", body });
  },

  generate: (id: number, careCardLanguage: "hi" | "kn" | "en") =>
    request<GenerateResponse>(`/consultations/${id}/generate`, json("POST", { care_card_language: careCardLanguage })),
  review: (id: number) => request<ReviewResponse>(`/consultations/${id}/review`),
  patchNote: (id: number, body: { soap_json?: unknown; field_path?: string; value?: unknown; remove?: boolean }) =>
    request<NoteResponse>(`/notes/${id}`, json("PATCH", body)),
  patchCareCard: (id: number, body: { content_json?: unknown; field_path?: string; value?: unknown; remove?: boolean }) =>
    request<CareCardResponse>(`/care-cards/${id}`, json("PATCH", body)),
  resolveFlag: (id: number, action: "resolved" | "acknowledged", note?: string) =>
    request<SafetyFlag>(`/flags/${id}/resolve`, json("POST", { action, note: note ?? null })),
  approve: (id: number) => request<{ status: string; approved_at: string }>(`/consultations/${id}/approve`, json("POST")),
  reopen: (id: number) => request<{ status: string; approved_at: string | null }>(`/consultations/${id}/reopen`, json("POST")),
  manualEntry: (id: number, body: ManualEntry) =>
    request<ManualEntryResponse>(`/consultations/${id}/manual-entry`, json("POST", body)),
  whatsappText: (careCardId: number) => request<WhatsAppText>(`/care-cards/${careCardId}/whatsapp-text`),
  drugMatch: (name: string) =>
    request<DrugMatch>(`/drugs/match?query=${encodeURIComponent(name)}`),
};

export function careCardAudioUrl(careCardId: number): string {
  return `/api/care-cards/${careCardId}/audio`;
}

export function transcriptSocketUrl(consultationId: number): string {
  const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
  return `${protocol}//${window.location.host}/ws/consultations/${consultationId}/transcript`;
}
