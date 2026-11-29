# CareCardLabs Frontend Plan

Status: **planned — Member A scope**
Source of truth: root `plan .md`
Visual reference: `frontend/visual_ref/ref1.png`
Full visual spec artifact: `/home/roy/.opencode/plan/visual-ref.md`

This document captures the agreed frontend direction for CareCardLabs / Svara OPD Voice Co-Pilot: a five-section clinical dashboard shell with a floating dark sidebar, a real consultation workflow, a review workbench, and patient-facing outputs. It is a product UI, not a marketing site. The screen must show the real application doing real work with synthetic data only.

---

## 1. Locked decisions

### Product structure

- Add a persistent sidebar with exactly five destinations:
  - **Overview** — `/`
  - **Patients** — `/patients`
  - **Consultations** — `/consultations`
  - **Clinical Notes** — `/clinical-notes`
  - **Settings** — `/settings`
- Keep detail routes outside the sidebar:
  - `/consult/:id` — live consultation
  - `/review/:id` — note review, safety resolution and approval
- All five sidebar items must be real pages, not placeholders.
- Consultations and Clinical Notes need two small backend list endpoints before their pages are built.
- Consultation and Review screens should prioritise clinical usability over literal dashboard similarity.

### Visual direction

- **Reference structure + teal accent.**
- Keep the reference’s floating dark rail, light central canvas, white right panel, rounded cards, compact chips and generous spacing.
- Use the plan’s teal as the brand accent, not the reference green as the brand.
- Pastel green and lavender are selective card/status tints, not the identity.
- Green is reserved for approved / ready states.
- Amber is reserved for unclear audio, needs-review and unresolved safety states, always with a text label.
- No violet, no shader scenes, no stock patient photography, no copied reference logo, names, dates or counts.

### Data rules

- Synthetic patients only.
- No invented vitals, diagnoses, medicines, doses or patient details.
- No colour-only clinical warnings.
- No generated note is shown as approved until the doctor explicitly approves it.
- No voice-only consent, no voice-only End Consultation, no auto-approval, no automatic WhatsApp send.
- Key-not-set states are normal empty/fallback states, not error dialogs.

### Ownership

- Frontend files are Member A scope.
- Two list endpoints and schema additions below are Member B scope and are prerequisites.
- `frontend/src/voice/commands.ts` parser is Member C scope unless ownership is explicitly changed; Member A integrates it.
- No git operations are part of this plan.

---

## 2. Visual system

### Tokens

| Token | Value | Use |
|---|---:|---|
| `--canvas` | `#CBCDD7` | Outer canvas around the app frame |
| `--workspace` | `#F2F2F2` | Central workspace surface |
| `--panel` | `#FFFFFF` | Right panel, cards, search field |
| `--rail` | `#12111A` | Floating dark sidebar |
| `--text` | `#171717` | Primary text |
| `--muted` | `#8F9094` | Secondary text, placeholders, metadata |
| `--divider` | `#E7E7E7` | Low-contrast borders |
| `--accent` | teal from the clinic system | Active nav, focus ring, primary CTA, links |
| `--approved-bg` | `#A0E69E` | Approved / ready tint |
| `--approved-text` | `#20B978` | Positive status text/icon |
| `--secondary-card` | `#9A9FFC` | One lavender secondary card, sparingly |
| `--review-bg` | `#F4F5E2` | Pending-review card tint |
| `--warning` | amber | Needs-review, unclear audio, open safety flag |
| `--danger` | muted red | Failure/unavailable only when necessary |

Type: one sans family, preferably Inter or Manrope. Use Noto Sans Devanagari / Kannada fallbacks for local-language care-card content.

Suggested scale:

| Use | Size | Weight |
|---|---:|---:|
| Display metric | 40–44 px | 650–750 |
| Page greeting | 20–22 px | 400–500 |
| Card title | 15–17 px | 600–700 |
| Body | 13–14 px | 400–500 |
| Metadata | 11–12 px | 400 |
| Eyebrow / chip | 9–11 px | 500–600 |

Spacing: `4, 8, 12, 16, 20, 24, 32, 40, 48`.
Radii: cards `16–20px`, rail `22–24px`, chips/pills fully rounded.

### Shape of the shell

At desktop widths:

- Outer page uses the muted grey canvas.
- App frame is a large rounded container with a floating dark rail inset inside it.
- Main workspace is light grey.
- Right panel is white and contextual to the active route.
- Search, greeting and primary content share one left edge inside the workspace.
- Content keeps equal left and right edges inside its column.

At narrower widths:

- ≥1024px: icon-only rail with tooltips.
- 768–1023px: compact rail or labelled drawer; no cramped five-item row.
- <768px: full-screen menu / drawer; one content column; right panel stacks below or is reachable from a contextual tab.
- All tap targets at least 44px.
- Reduced motion: all motion rests.

### Interaction rules

- Cards that navigate lift 2px on hover.
- Buttons step on hover and press on click.
- Focus ring visible on first Tab.
- Underlines draw where used.
- No tilt, no timed tabs, no scroll-reveal card grids.
- One hero entrance on Overview; one live moment on Consultation (waveform/transcript).
- Use one icon family, preferably Lucide, with consistent stroke width. In app chrome, use icons rather than emoji. The care card / print / WhatsApp contract may retain the required timing symbols from the plan.

---

## 3. Backend prerequisites

These are additive Member B changes required before Consultations and Clinical Notes become real pages.

### 3.1 `GET /api/consultations`

- `response_model=list[Consultation]` using the existing schema.
- Return stored consultations only.
- Include:
  - `id`
  - `patient_id`
  - `status`
  - `care_card_language`
  - `detected_language`
  - `consent_given_at`
  - `started_at`
  - `ended_at`
  - `approved_at`
  - `demo_script_id`
- Sort newest first.
- Frontend maps `patient_id` to patient name using `GET /api/patients`.

### 3.2 `GET /api/clinical-notes`

- Add a small `ClinicalNoteSummary` schema in `backend/app/schemas.py`.
- One row per consultation that has a note.
- Include the latest note and latest care card for that consultation:
  - `consultation_id`
  - `patient_id`
  - `note_id`
  - `note_status`
  - `note_version`
  - `note_updated_at`
  - `care_card_id`
  - `care_card_status`
  - `care_card_language`
  - `care_card_version`
  - `approved_at`
- Use existing `Note`, `CareCard` and `Consultation` rows; invent no fields.
- Sort by `note_updated_at` descending.

### 3.3 Types

- Regenerate `frontend/src/types.ts` from backend OpenAPI.
- Do not hand-edit generated types.

---

## 4. Routes and page responsibilities

| Route | Layout | Main job |
|---|---|---|
| `/` | Three-zone dashboard | Start a consultation and see real OPD state |
| `/patients` | List + selected detail | Pick a synthetic patient and start |
| `/consultations` | List + contextual action | Resume or review consultation sessions |
| `/consult/:id` | Transcript + contextual panel | Capture the consultation |
| `/clinical-notes` | List + contextual state | Open, print, share or continue notes |
| `/review/:id` | Three-panel workbench | Verify, correct, resolve flags, approve |
| `/settings` | Single form card | Local demo preferences only |

---

## 5. Shell components

### `AppShell.tsx`

Owns:

- App frame and canvas.
- `Sidebar`, `Topbar`, `ContextPanel` slot.
- `<Outlet />` for route content.
- Global error boundary.
- Toast host.
- Footer: `Demo reference data — not for clinical use`.

### `Sidebar.tsx`

- Icon-only desktop rail.
- Five destinations with tooltips and accessible labels.
- Active item uses teal indicator, lighter icon and `aria-current="page"`.
- Brand mark is original to CareCardLabs; do not reuse the reference mark.
- Utility actions at the bottom may include Help and Settings; Settings is already one of the five destinations.

### `Topbar.tsx`

- Search field searches patients and consultations only, from already fetched lists.
- Notification control represents real actionable state: pending notes, unresolved flags or approvals needed.
- Profile control is labelled `Dr. Demo` because the backend audit actor is `Dr. Demo`; do not invent a clinician identity.
- No fake December 2022 calendar, no fake doctor name, no fake portrait.

### `ContextPanel.tsx`

Route-aware white right panel:

- Overview: today’s consultation queue, next action, pending reviews.
- Patients: selected synthetic patient detail.
- Consultations: active session and next action.
- Consultation: patient context and silent tags.
- Clinical Notes: approval state and open flags summary.
- Review: compact safety/flag summary.

---

## 6. Page specifications

## 6.1 Overview — `/`

The one dashboard-dense page. It adapts the reference hierarchy but uses only real data.

### Main area

- Greeting: `Good morning, Dr. Demo`.
- Secondary line: `Synthetic OPD demo — no real patient data`.
- Primary action card, pastel green tint:
  - `Start consultation`
  - Short line: `Capture a consultation, generate notes and build a care card.`
  - Dark circular arrow.
  - Voice hint using a microphone icon: `start consultation`.
- Secondary card, lavender tint:
  - `Continue review` when a draft note exists.
  - If none exists, show an honest empty state, not fake activity.
- Metric block:
  - Today’s consultations from `GET /api/consultations`.
  - Pending reviews from `GET /api/clinical-notes`.
  - Approved cards from `GET /api/clinical-notes` / consultation approval state.
- Statistics card:
  - Real counts only.
  - If there is no trend history, say so rather than drawing an invented chart.
- Demo controls:
  - Demo mode toggle.
  - Script dropdown from `GET /api/demo/scripts`.
  - Language intent selector.
  - `D` keyboard shortcut for the main demo script.

### Right panel

- Consultation queue from `GET /api/consultations`.
- Status chips: consent pending, listening, generated, approved.
- Pending safety reviews with text labels.
- No appointment times or fake calendar dates unless supplied by real data.

### Taste rules

- Start Consultation is the highest-priority element.
- Pastel cards are selective; the workspace stays mostly neutral.
- No invented “12 appointments”, “New patients 12”, “Insurance patients 24” or chart annotations from the reference.

---

## 6.2 Patients — `/patients`

### Main area

- Synthetic patient card grid from `GET /api/patients`.
- Each card:
  - Initials monogram, not a stock portrait.
  - Name, age, weight.
  - Preferred language.
  - Allergy chip.
  - Active medicines.
  - `Synthetic patient` badge.
  - `Start` action.
- Search from the topbar filters these cards.
- Selected patient drives the right panel.

### Right panel

- Selected patient detail.
- Allergy and active-medicine summary.
- Language intent.
- `Start consultation for <name>` primary action.

### Acceptance

- Cards render all four synthetic patients with allergies and active medicines.
- Starting opens a consultation after consent, never before.

---

## 6.3 Consultations — `/consultations`

### Main area

- Consultation rows from `GET /api/consultations`.
- Each row includes:
  - Patient initials and name.
  - Status chip with text.
  - Started / ended / approved time where present.
  - Detected or chosen language.
  - Demo script id where present.
  - Primary next action:
    - `Continue` for consent-pending/recording sessions.
    - `Review` for generated drafts.
    - `View approved card` for approved sessions.
- Honest empty state: `No consultations yet — start one.`

### Right panel

- Active consultation summary.
- Next action.
- Link to Review when a note exists.

---

## 6.4 Consultation — `/consult/:id`

### Entry

- Consent dialog first.
- Recording cannot start until consent is accepted.
- Voice commands are disabled for the whole consultation.

### Main area

- `Listening to consultation…` status.
- Real waveform from Web Audio `AnalyserNode` in live mode.
- Demo waveform in demo mode, clearly labelled as demo.
- Live transcript over WS `/ws/consultations/{id}/transcript`:
  - Doctor / Patient chips.
  - Tap to relabel.
  - Amber background and `Unclear audio` label for low-confidence segments.
  - Correction tags show both original and corrected values.
- Tag side panel / right panel:
  - Symptoms, duration, vitals and medicines appearing as they are spoken.
  - Only values actually stated.
- End Consultation is button-only.

### Audio ingestion

- `MediaRecorder` 5-second chunks with `seq`.
- Upload to `POST /api/consultations/{id}/audio`.
- Offline/failed chunks stored in IndexedDB with `seq`.
- Banner: `Offline – recording saved`.
- Ordered retry on reconnect, relying on backend idempotency.

### Dictation pane

- Focused text box labelled `Dictate transcript`.
- Works with OS dictation tools including Wispr Flow.
- Lines beginning `Doctor:`, `Patient:`, `D:`, `P:` set speaker.
- Other lines remain `unknown` and can be relabelled.
- `Use this transcript` calls `POST /api/consultations/{id}/transcript/paste`.

### No-key and mic-denied states

- No STT key: `No speech provider configured — use demo mode or paste transcript`.
- Mic denied: browser fix instructions plus the dictation pane.
- Neither is shown as a blocking error dialog.

### After End

- If language is uncertain or mixed, require `LanguagePicker` before generation.
- `Generate Notes` calls the generation endpoint.
- Loading skeleton while generating.
- On LLM failure: `Could not generate notes — retry`; never show partial clinical output.

---

## 6.5 Clinical Notes — `/clinical-notes`

### Main area

- Rows from `GET /api/clinical-notes`.
- Each row:
  - Patient initials and name.
  - Note status and version.
  - Care card status, language and version.
  - Approved time if approved.
  - Updated time.
  - Actions:
    - `Open review` for drafts.
    - `Print` and `Share` only after approval.
- Honest empty state: `No notes generated yet — finish a consultation first.`

### Right panel

- Selected note’s approval state.
- Open safety flag count where available.
- Link to Review.

---

## 6.6 Review — `/review/:id`

The main clinical workbench. Keep the reference’s card language, but do not force a dashboard composition onto this task.

### Three panels

1. **Transcript**
   - Doctor / Patient segments.
   - Amber unclear audio.
   - Source segments highlight when an item is clicked.
2. **SOAP note editor**
   - Editable S / O / A / P fields.
   - Medicine table.
   - “Not stated” chips for missing information.
3. **Care card preview**
   - Phone-sized real care card preview.
   - Local script, timing, food cues and red flags.
   - Play audio control.

### Bottom safety and approval bar

- Flags grouped by severity and type:
  - allergy
  - duplicate salt
  - dose
  - unclear drug
  - unsourced
  - care card mismatch
- Click a flag to jump to the related item.
- Resolve / Acknowledge with optional note.
- Approval control:
  - Disabled while open flags exist.
  - Shows count: `3 issues to resolve`.
  - Spoken `approve` only opens confirmation; it never approves directly.
- After approval:
  - Read-only badge: `Approved by Dr. Demo at hh:mm`.
  - Editing is locked by the server too.

### Edit and source flows

- Click any medicine, vital, symptom or diagnosis → scroll to and highlight source segments.
- Hover shows a tooltip with the quoted sentence.
- Every edit calls PATCH and appears in `audit_log` with before/after values.
- Unclear drug prompt: `Medicine name unclear. Did you say Dolo 650?` with Confirm / Edit / Re-record.
- Re-record falls back to Edit in demo mode.
- Correction confirmation shows both values and preselects the later one.
- Doctor-added medicines show `Doctor added` and `source: doctor_command`, with an `unsourced` flag until acknowledged.

### Audio playback

- Play button streams `/api/care-cards/{id}/audio` into an `<audio>` element.
- Show play/pause and progress.
- On failure, fall back to browser `speechSynthesis` with `hi-IN`, `kn-IN` or `en-IN`.
- If neither works, hide the button; do not show an error dialog.

---

## 6.7 Approval outputs

Unlocked only after approval.

### Print

- `PrintView.tsx` plus `styles/print.css`.
- `Export EMR (PDF)`:
  - Patient header.
  - SOAP.
  - Medicine table.
  - `ICD-10 suggested`.
  - Doctor signature line.
- `Export Care Card (PDF)`:
  - Large local-script patient instructions.
  - Timing icons.
  - Food cues.
  - Boxed red flags.
- Use `window.print()` with the correct view active.
- Hindi and Kannada must render correctly in browser Save as PDF.

### WhatsApp

- Backend builds the message via `GET /api/care-cards/{id}/whatsapp-text`.
- Frontend does not invent or reorder clinical text.
- Dialog shows:
  - Editable patient number.
  - Full message preview.
  - `Send on WhatsApp`.
- Link builder strips non-digits and returns `https://wa.me/<digits>?text=<encoded>`.
- Click-to-chat opens in a new tab; no Business API and no auto-send.

---

## 6.8 Settings — `/settings`

Local demo preferences only. No clinical configuration.

- Default care-card language.
- Default demo script.
- Mute spoken confirmation.
- Prefer browser TTS when provider audio is unavailable.
- Reset local demo state.
- Clear note: `Preferences are stored in this browser only. Clinical rules are not configurable here.`

---

## 7. Voice command layer

Voice is a primary input, but it never bypasses safety.

### Rules

- Voice commands work on Overview/Patients before recording and on Review after End Consultation.
- Commands are ignored during recording.
- Push-to-talk is a held button or spacebar.
- Every main action shows a voice hint alongside its button.
- Parsed actions appear as a confirmation chip before applying:
  - `Change Dolo 650 timing → after food? ✓ / ✕`
- Approval, consent and End Consultation stay deliberate.
- A typed dev text box tests every command without a mic.

### Commands to support through parser integration

- `generate card in Kannada` / `Kannada mein card banao`
- `change Dolo to after food`
- `remove Augmentin`
- `add Azithral 500 once daily for three days`
- `play card`
- `approve`
- `start consultation for Ramesh`
- `demo mode`
- `generate notes`
- `next issue`
- `acknowledge`
- `confirm`
- `confirm thrice daily`
- `it was Dolo 650`
- `send on WhatsApp`
- `export PDF`

Doctor-added medicines receive `source: doctor_command` and the `Doctor added` badge.

---

## 8. Cross-cutting states

| Situation | UI behaviour |
|---|---|
| Low confidence / overlap | Amber segment with `Unclear audio`, excluded until fixed |
| Unclear drug name | Confirm / Edit / Re-record prompt |
| Dose changed mid-sentence | Show both values, preselect later one, require confirmation |
| Language uncertain | Require language pick before generation; never translate on a guess |
| Missing information | “Not stated”, never invented |
| Internet loss | IndexedDB chunk buffer + `Offline – recording saved` banner |
| Mic denied | Browser fix instructions + dictation pane |
| STT key missing | `Use demo mode or paste transcript`, not an error dialog |
| TTS key missing | Browser voice fallback or hidden Play button |
| LLM invalid JSON | Retry once server-side; then `Could not generate notes — retry` |
| API failure | Friendly toast with retry where safe |
| Approved note edits | Read-only state, no edit controls |

Add loading skeletons for generation and review hydration. Add a global error boundary so a render failure never blanks the whole app.

---

## 9. Suggested frontend structure

Extend the plan’s structure without replacing it:

```text
frontend/
├── package.json
├── index.html
├── visual_ref/
│   └── ref1.png
└── src/
    ├── main.tsx
    ├── App.tsx
    ├── types.ts                       # generated from OpenAPI
    ├── api/
    │   ├── client.ts
    │   └── fixtures.ts
    ├── app/
    │   ├── AppShell.tsx
    │   ├── Sidebar.tsx
    │   ├── Topbar.tsx
    │   ├── ContextPanel.tsx
    │   ├── ErrorBoundary.tsx
    │   └── router.tsx
    ├── pages/
    │   ├── Overview.tsx
    │   ├── Patients.tsx
    │   ├── PatientPicker.tsx          # keep for demo start flow / alias to Patients
    │   ├── Consultations.tsx
    │   ├── ClinicalNotes.tsx
    │   ├── Consultation.tsx
    │   ├── Review.tsx
    │   └── Settings.tsx
    ├── components/
    │   ├── ConsentDialog.tsx
    │   ├── StatusChip.tsx
    │   ├── LanguagePicker.tsx
    │   ├── LiveTranscript.tsx
    │   ├── TagSidePanel.tsx
    │   ├── SoapEditor.tsx
    │   ├── MedicineTable.tsx
    │   ├── CareCardPreview.tsx
    │   ├── SafetyPanel.tsx
    │   ├── UnclearPrompt.tsx
    │   ├── ApproveBar.tsx
    │   ├── VoiceCommandBar.tsx
    │   ├── WhatsAppDialog.tsx
    │   ├── AudioPlayer.tsx
    │   └── PrintView.tsx
    ├── stores/
    │   ├── consultationStore.ts
    │   ├── reviewStore.ts
    │   └── settingsStore.ts
    ├── audio/
    │   ├── recorder.ts
    │   ├── offlineQueue.ts
    │   └── waveform.ts
    ├── voice/
    │   └── commands.ts                # C-owned parser; A integrates
    ├── lib/
    │   ├── whatsapp.ts
    │   ├── sourceHighlight.ts
    │   └── status.ts
    └── styles/
        ├── tokens.css
        ├── app.css
        └── print.css
```

---

## 10. Implementation phases and acceptance criteria

Do not move to the next phase until its acceptance criteria pass.

### Phase A0 — Backend list endpoints and generated types

Tasks:

- Add `GET /api/consultations`.
- Add `GET /api/clinical-notes` and `ClinicalNoteSummary`.
- Add backend tests.
- Regenerate `frontend/src/types.ts`.

AC:

- Both endpoints return only real stored rows.
- OpenAPI shows both paths.
- Frontend types compile without manual edits.

### Phase A1 — Shell and design system

Tasks:

- Scaffold Vite + React + TS + Tailwind if not already present.
- Build app frame, floating rail, topbar, contextual panel, footer, error boundary and toast host.
- Add tokens, typography, icon family and reduced-motion rules.

AC:

- All five sidebar routes resolve.
- Active route is visually and semantically clear.
- Layout has no horizontal scroll at 1440, 1366, 1024, 768, 390 and 320.
- Focus ring and skip link work.

### Phase A2 — Overview and Patients

Tasks:

- Build Overview with real counts and actions.
- Build patient cards and selected detail.
- Add demo mode, script dropdown, language selector and `D` shortcut.
- Add consent entry into consultation creation.

AC:

- Overview shows no fake names, dates, counts or charts.
- Patient cards show allergies and active medicines from the API.
- Starting a consultation always opens consent first.

### Phase A3 — Consultations, Clinical Notes and Settings

Tasks:

- Wire both list pages to the new endpoints.
- Add status chips and next-action routing.
- Build Settings with local-only preferences.

AC:

- Empty states are honest and useful.
- Rows open the correct detail route.
- Settings changes do not alter clinical data or safety rules.

### Phase A4 — Consultation capture

Tasks:

- Consent dialog.
- Live transcript over WS.
- Waveform.
- Speaker relabel.
- Tag panel.
- Recorder and offline queue.
- Dictation pane.
- End Consultation and language picker.

AC:

- Demo script replays into the transcript with correct timing.
- Fillers are hidden, corrections tagged and low-confidence segments amber.
- Offline chunks resume in order after reconnect.
- No voice commands run while recording.
- No-key state uses the agreed message.

### Phase A5 — Review workbench

Tasks:

- Three-panel Review layout.
- SOAP and medicine editing.
- Care card preview.
- Source highlighting.
- Safety panel and approval bar.
- Unclear and correction prompts.

AC:

- Clicking Augmentin in the demo highlights its source sentence.
- Removing Augmentin clears the allergy flag after edit/re-run.
- Every edit is auditable.
- Approve stays disabled while open flags exist.
- No horizontal scroll at 1366×768 or 1920×1080.

### Phase A6 — Approval outputs

Tasks:

- Approval confirmation and read-only lock.
- EMR and care-card print views.
- WhatsApp dialog and link builder test.
- Care-card audio player and browser fallback.

AC:

- Approval requires explicit confirmation.
- Two clean printable pages render Hindi/Kannada correctly.
- WhatsApp buttons are hidden before approval.
- WhatsApp message comes from the backend endpoint.
- Audio falls back quietly when unavailable.

### Phase A7 — Voice integration

Tasks:

- Push-to-talk UI and typed dev box.
- Confirmation chips.
- Button voice hints.
- Command routing into review/edit/share actions.

AC:

- All listed commands work with typed input.
- `approve` only opens confirmation.
- Commands are ignored during recording.
- Doctor-added medicines are badged and flagged until acknowledged.

### Phase A8 — Robustness and taste gate

Tasks:

- Loading skeletons, toasts, error boundary content.
- Copy lint: no fake clinical data, no reference sample names/counts.
- Consistency pass: one radius scale, one button system, one icon family.
- Layout screenshots at 1440, 1024, 820, 768, 390.
- Performance and console cleanup.
- Run `gate.mjs` until PASS if available.

AC:

- No console errors or warnings.
- All states render at every checked width.
- Motion is quiet and reduced-motion is respected.
- Taste gate reports PASS.

### Phase A9 — Docker and demo wiring

Tasks:

- Add a `frontend` service to `docker-compose.yml`.
- Move host port `3000` to the frontend service.
- Proxy `/api` and `/ws` to backend `8000`.
- Keep backend without required `.env` secrets.
- Update README for the one-command UI demo.

AC:

- `docker compose up --build` opens the real UI on `http://localhost:3000`.
- API and WebSocket routes work through the same origin.
- Full three-minute demo runs with no API keys using demo mode.

---

## 11. Three-minute demo alignment

The UI must support this flow without friction:

1. Pick Ramesh Kumar from Patients or Overview.
2. Consent dialog.
3. Start demo script.
4. Watch live transcript, correction tag and amber unclear segment.
5. End Consultation.
6. Pick Hindi and Generate Notes.
7. Review SOAP, care card and Augmentin allergy flag.
8. Click Augmentin → source sentence highlights.
9. Use voice or typed command to remove Augmentin.
10. Confirm thrice daily, resolve remaining issues.
11. Approve with confirmation.
12. Play card, send on WhatsApp preview, export PDF.

Demo mode stays one click away if live mic or provider keys fail.

---

## 12. Explicitly do not copy from the reference

- Dr Luke or any other invented clinician name.
- Patient names or portraits: Matt Smith, Angelika Kravets, Emily Blunt, John Krasinski, Anna Jonson.
- December 2022 calendar and weekday strip.
- Appointment times.
- Appointment count `12`.
- New-patient count `12`, insurance-patient count `24`.
- `11% week` and `5 insurance patients` chart annotations.
- `Write Prescription` action card.
- `Patient testing tracker feature` reminder.
- Reference appointment types and promotional copy.
- Reference logo/brand mark.
- Fake trends, fake charts or fake notifications.

Reusable treatments:

- Floating dark sidebar.
- Large soft radii.
- Neutral workspace and white contextual panel.
- Pastel action cards used sparingly.
- Circular monogram holders.
- Compact chips and pills.
- Low-contrast curved/diagonal decorative lines inside pastel cards only.

---

## 13. Definition of done

- All five sidebar pages are real and backed by data or honest local settings.
- Synthetic data only.
- Full demo flow works from Overview to approved outputs.
- Backend contracts are respected; no invented clinical values.
- Voice commands never bypass consent, End Consultation or approval confirmation.
- Responsive at 1440, 1366, 1024, 820, 768, 390 and 320.
- `npm run build` passes.
- `vitest` passes.
- Taste gate / visual checks pass.
- No git actions are performed as part of this plan.
