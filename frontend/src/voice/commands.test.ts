import { describe, expect, it } from "vitest";
import { describeCommand, parseVoiceCommand } from "./commands";

describe("parseVoiceCommand", () => {
  it("parses the demo commands from the plan", () => {
    expect(parseVoiceCommand("generate card in Kannada")).toMatchObject({ kind: "generate_card", language: "kn" });
    expect(parseVoiceCommand("Kannada mein card banao")).toMatchObject({ kind: "generate_card", language: "kn" });
    expect(parseVoiceCommand("change Dolo to after food")).toMatchObject({ kind: "change_timing", medicine: "Dolo", timing: "after food" });
    expect(parseVoiceCommand("remove Augmentin")).toMatchObject({ kind: "remove_medicine", medicine: "Augmentin" });
    expect(parseVoiceCommand("add Azithral 500 once daily for three days")).toMatchObject({
      kind: "add_medicine",
      medicine: { brand: "Azithral 500", frequency: "once daily", duration: "3 days" },
    });
    expect(parseVoiceCommand("play card")).toEqual({ kind: "play_card" });
    expect(parseVoiceCommand("approve")).toEqual({ kind: "approve" });
    expect(parseVoiceCommand("start consultation for Ramesh")).toMatchObject({ kind: "start_consultation", patientName: "Ramesh" });
    expect(parseVoiceCommand("demo mode")).toEqual({ kind: "demo_mode" });
    expect(parseVoiceCommand("generate notes")).toEqual({ kind: "generate_notes" });
    expect(parseVoiceCommand("next issue")).toEqual({ kind: "next_issue" });
    expect(parseVoiceCommand("acknowledge")).toEqual({ kind: "acknowledge" });
    expect(parseVoiceCommand("confirm thrice daily")).toMatchObject({ kind: "confirm", value: "thrice daily" });
    expect(parseVoiceCommand("it was Dolo 650")).toMatchObject({ kind: "confirm", value: "Dolo 650" });
    expect(parseVoiceCommand("send on WhatsApp")).toEqual({ kind: "send_whatsapp" });
    expect(parseVoiceCommand("export PDF")).toEqual({ kind: "export_pdf" });
  });

  it("describes a pending command as a question", () => {
    const command = parseVoiceCommand("remove Augmentin");
    expect(command && describeCommand(command)).toBe("Remove Augmentin?");
  });

  it("returns null for empty or unknown text", () => {
    expect(parseVoiceCommand("")).toBeNull();
    expect(parseVoiceCommand("the weather is fine")).toBeNull();
  });
});
