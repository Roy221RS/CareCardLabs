import { describe, expect, it } from "vitest";
import { careCardSpeechText, speechLanguage } from "./careCardSpeech";

describe("care card fallback speech", () => {
  it("maps language codes to browser voices", () => {
    expect(speechLanguage("hi")).toBe("hi-IN");
    expect(speechLanguage("kn")).toBe("kn-IN");
    expect(speechLanguage("en")).toBe("en-IN");
  });

  it("reads only fields present on the card", () => {
    const text = careCardSpeechText({
      language: "hi",
      greeting: "नमस्ते",
      medicine_schedule: [],
      diet: [],
      rest: null,
      hydration: null,
      red_flags: [],
      follow_up: null,
      doctor_entered: [],
    });
    expect(text).toBe("नमस्ते");
  });
});
