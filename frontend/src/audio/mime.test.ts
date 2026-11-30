import { describe, expect, it } from "vitest";

import { audioExtension, normalizeAudioMime } from "./mime";

describe("normalizeAudioMime", () => {
  it("strips MediaRecorder codec parameters", () => {
    expect(normalizeAudioMime("audio/webm;codecs=opus")).toBe("audio/webm");
  });

  it("falls back to audio/webm for empty input", () => {
    expect(normalizeAudioMime("")).toBe("audio/webm");
    expect(normalizeAudioMime(null)).toBe("audio/webm");
  });

  it("keeps a plain MIME type unchanged", () => {
    expect(normalizeAudioMime("audio/wav")).toBe("audio/wav");
  });
});

describe("audioExtension", () => {
  it("matches WAV chunks uploaded by the recorder", () => {
    expect(audioExtension("audio/wav")).toBe("wav");
    expect(audioExtension("audio/webm;codecs=opus")).toBe("webm");
  });
});
