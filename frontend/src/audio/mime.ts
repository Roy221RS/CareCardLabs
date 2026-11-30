/** Strip codec parameters so providers receive a plain MIME type. */
export function normalizeAudioMime(mime: string | undefined | null): string {
  return (mime || "audio/webm").split(";", 1)[0].trim().toLowerCase() || "audio/webm";
}

/** Filename suffix that matches the uploaded MIME type. */
export function audioExtension(mime: string | undefined | null): string {
  const normalized = normalizeAudioMime(mime);
  const extensions: Record<string, string> = {
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/mp4": "m4a",
    "audio/ogg": "ogg",
    "audio/opus": "opus",
    "audio/aac": "aac",
    "audio/flac": "flac",
  };
  return extensions[normalized] ?? "webm";
}
