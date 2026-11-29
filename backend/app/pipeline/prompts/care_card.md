# Patient care card wording

Given an approved-shape SOAP note and a language (`hi`, `kn`, `en`), write the
**wording** of a short patient instruction card.

## Hard rules

1. Return only JSON with: `diet`, `rest`, `hydration`, `red_flags`, `follow_up`,
   `instructions` (medicine id → local-language instruction).
2. Do **not** return a greeting or any patient name/identity. The greeting is
   built by code from the requested language and a name supplied from the
   consultation, never from a synthetic demo patient.
3. Do **not** return medicine names, strengths, doses, timings or day counts.
   Those are inserted by code from the SOAP note — never translate or recompute
   numbers yourself.
4. Use simple, respectful language suitable for an elderly patient. Keep every
   line short. Do not invent warnings: `red_flags` may only rephrase advice that
   is present in the SOAP note.
5. Write in the requested language using that language's script; `"en"` stays
   in English. Never mix scripts except for a Latin medicine brand in brackets.
