import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "./app/AppShell";
import { ClinicalNotes } from "./pages/ClinicalNotes";
import { Consultation } from "./pages/Consultation";
import { Consultations } from "./pages/Consultations";
import { Overview } from "./pages/Overview";
import { Patients } from "./pages/Patients";
import { Review } from "./pages/Review";
import { Settings } from "./pages/Settings";

export function App() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<Overview />} />
        <Route path="patients" element={<Patients />} />
        <Route path="consultations" element={<Consultations />} />
        <Route path="clinical-notes" element={<ClinicalNotes />} />
        <Route path="settings" element={<Settings />} />
        <Route path="consult/:id" element={<Consultation />} />
        <Route path="review/:id" element={<Review />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}
