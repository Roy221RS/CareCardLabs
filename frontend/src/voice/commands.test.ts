// Member C — Phase 9: voice-command parser contract tests (vitest).
// These run once Member A's frontend scaffold adds vitest.

import { describe, expect, it } from "vitest";
import {
  describeAction,
  parseCommand,
  VOICE_HINTS,
  type Language,
  type VoiceAction,
} from "./commands";

describe("parseCommand — section 7 commands", () => {
  it.each<[string, VoiceAction["type"]]>([
    ["generate card in Kannada", "generate_card"],
    ["Kannada mein card banao", "generate_card"],
    ["हिंदी में कार्ड बनाओ", "generate_card"],
    ["change Dolo to after food", "change_timing"],
    ["Dolo 650 ko food ke baad karein", "change_timing"],
    ["remove Augmentin", "remove_medicine"],
    ["Augmentin hata do", "remove_medicine"],
    ["play card", "play_card"],
    ["approve", "open_approval"],
    ["start consultation", "start_consultation"],
    ["demo mode", "start_consultation"],
    ["generate notes", "generate_notes"],
    ["next issue", "acknowledge"],
    ["acknowledge", "acknowledge"],
    ["confirm", "acknowledge"],
    ["confirm thrice daily", "confirm_value"],
    ["it was Dolo 650", "confirm_medicine"],
    ["send on WhatsApp", "share_whatsapp"],
    ["export PDF", "export_pdf"],
  ])("maps %s to %s", (utterance, type) => {
    expect(parseCommand(utterance)?.type).toBe(type);
  });

  it("adds a medicine with frequency, duration and doctor-added source", () => {
    const action = parseCommand("add Azithral 500 once daily for three days");
    expect(action).toMatchObject({
      type: "add_medicine",
      medicine: "Azithral 500",
      frequency: "once daily",
      duration: "3 days",
      source: "doctor_command",
    });
  });

  it("converts week durations to days for the care-card builder", () => {
    const action = parseCommand("add Dolo 650 twice daily for two weeks");
    expect(action).toMatchObject({ duration: "14 days", frequency: "twice daily" });
  });

  it("never attaches a patient name to consultation commands", () => {
    expect(parseCommand("start consultation for a patient")).toMatchObject({
      type: "start_consultation",
    });
    expect(parseCommand("demo mode")).toEqual({
      type: "start_consultation",
      utterance: "demo mode",
    });
  });

  it("keeps the original utterance on the action", () => {
    const action = parseCommand("  remove   Augmentin  ");
    expect(action?.utterance).toBe("remove Augmentin");
  });

  it("does not regenerate a card when the doctor asks to play it", () => {
    expect(parseCommand("play card in Kannada")).toMatchObject({
      type: "play_card",
    });
  });
});

describe("parseCommand — safety rules", () => {
  it("ignores every command while recording", () => {
    const commands = [
      "approve",
      "generate notes",
      "remove Augmentin",
      "play card",
      "demo mode",
    ];
    for (const command of commands) {
      expect(parseCommand(command, { recording: true })).toBeNull();
    }
  });

  it("never approves directly — 'approve' only opens confirmation", () => {
    const action = parseCommand("approve");
    expect(action).toEqual({
      type: "open_approval",
      utterance: "approve",
    });
    expect(describeAction(action!)).toContain("Open the approval confirmation?");
  });

  it("returns null for empty, unknown or mid-consultation chatter", () => {
    expect(parseCommand("")).toBeNull();
    expect(parseCommand("   ")).toBeNull();
    expect(parseCommand("mujhe teen din se fever hai")).toBeNull();
  });

  it("prefers the specific confirmation over the generic acknowledge", () => {
    expect(parseCommand("confirm thrice daily")).toMatchObject({
      type: "confirm_value",
      value: "thrice daily",
    });
    expect(parseCommand("confirm")).toMatchObject({ type: "acknowledge" });
  });
});

describe("Member A integration helpers", () => {
  it("describes actions for the confirmation chip", () => {
    expect(describeAction(parseCommand("start consultation")!)).toBe(
      "Start consultation? (consent still required)"
    );
    expect(describeAction(parseCommand("change Dolo to after food")!)).toBe(
      "Change Dolo timing → after food?"
    );
    expect(describeAction(parseCommand("remove Augmentin")!)).toContain("audited");
  });

  it("exposes a hint for every action type", () => {
    const types: VoiceAction["type"][] = [
      "start_consultation",
      "generate_notes",
      "generate_card",
      "change_timing",
      "remove_medicine",
      "add_medicine",
      "play_card",
      "open_approval",
      "acknowledge",
      "confirm_value",
      "confirm_medicine",
      "share_whatsapp",
      "export_pdf",
    ];
    for (const type of types) expect(VOICE_HINTS[type]).toContain("🎙");
  });

  it("supports all three care-card languages", () => {
    const languages: Language[] = ["hi", "kn", "en"];
    for (const language of languages) {
      expect(parseCommand(`generate card in ${language}`)).toMatchObject({
        type: "generate_card",
        language,
      });
    }
  });
});
