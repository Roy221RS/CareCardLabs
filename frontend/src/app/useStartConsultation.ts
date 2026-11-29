import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, ApiError } from "../api/client";
import type { DemoScript, Patient } from "../lib/api-types";
import { useApp } from "./AppContext";

export function useStartConsultation(defaultScriptId: string | null = null) {
  const navigate = useNavigate();
  const { notify } = useApp();
  const [patient, setPatient] = useState<Patient | null>(null);
  const [script, setScript] = useState<DemoScript | null>(null);
  const [busy, setBusy] = useState(false);

  const requestStart = (selected: Patient | null, selectedScript: DemoScript | null = null) => {
    if (!selected) {
      notify("Pick a synthetic patient first");
      return;
    }
    setPatient(selected);
    setScript(selectedScript);
  };

  const accept = async () => {
    if (!patient || busy) return;
    setBusy(true);
    try {
      const scriptId = script?.id ?? defaultScriptId ?? null;
      const consultation = await api.createConsultation(patient.id, scriptId);
      await api.consent(consultation.id);
      navigate(`/consult/${consultation.id}`);
    } catch (reason) {
      notify(reason instanceof ApiError ? reason.message : "Could not start the consultation");
      setBusy(false);
      setPatient(null);
    }
  };

  const cancel = () => {
    if (busy) return;
    setPatient(null);
    setScript(null);
  };

  return { patient, script, busy, requestStart, accept, cancel };
}
