# Voice commands (Member C)

This folder is owned by Member C. Member A owns everything else in `frontend/`.

## Import

```ts
import {
  parseCommand,
  describeAction,
  VOICE_HINTS,
  type VoiceAction,
} from "./voice/commands";
```

## Usage — confirmation chip is mandatory

```tsx
const action = parseCommand(spokenText, { recording: isRecording });
if (action) {
  setChip({ text: describeAction(action), action }); // show ✓ / ✕
}
// Apply `action` only AFTER the doctor accepts the chip.
```

Rules enforced by the parser:

- `recording: true` returns `null` for **every** command — no command is acted
  on during a consultation.
- `"approve"` returns `open_approval`; it can never approve the card itself.
- Unknown/empty text returns `null`.
- `add_medicine` carries `source: "doctor_command"` so A can show the
  "Doctor added" badge.

## Action union

| `type` | Payload | Example |
|---|---|---|
| `start_consultation` | `patientName` | "start consultation for Ramesh", "demo mode" |
| `generate_notes` | — | "generate notes" |
| `generate_card` | `language: "hi" \| "kn" \| "en"` | "generate card in Kannada", "Kannada mein card banao" |
| `change_timing` | `medicine`, `timing` | "change Dolo to after food" |
| `remove_medicine` | `medicine` | "remove Augmentin", "Augmentin hata do" |
| `add_medicine` | `medicine`, `frequency`, `duration`, `source` | "add Azithral 500 once daily for three days" |
| `play_card` | — | "play card" |
| `open_approval` | — | "approve" |
| `acknowledge` | — | "next issue", "acknowledge", "confirm" |
| `confirm_value` | `value` | "confirm thrice daily" |
| `confirm_medicine` | `medicine` | "it was Dolo 650" |
| `share_whatsapp` | — | "send on WhatsApp" |
| `export_pdf` | — | "export PDF" |

Every action also has `utterance` (the normalised spoken text). `VOICE_HINTS`
contains a canonical spoken hint for printing under each main button.
`PATIENT_NAMES` and `DEMO_PATIENT` come from the seeded synthetic patients.

## Tests

`commands.test.ts` uses vitest and needs no backend or API keys. Once the
frontend scaffold has vitest, run `npm test`. The parser itself has no imports
or side effects, so it also works in a typed dev text box or with browser Web
Speech output.
