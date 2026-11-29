export type RecorderHandle = {
  stop: () => void;
  stream: MediaStream;
};

export async function startRecorder(
  onChunk: (blob: Blob, seq: number) => void,
  chunkMs = 5000,
): Promise<RecorderHandle> {
  if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") {
    throw new Error("Microphone recording is unavailable in this browser");
  }
  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const recorder = new MediaRecorder(stream, { mimeType: "audio/webm;codecs=opus" });
  let seq = 1;
  recorder.ondataavailable = (event) => {
    if (event.data.size > 0) {
      onChunk(event.data, seq);
      seq += 1;
    }
  };
  recorder.start(chunkMs);
  return {
    stream,
    stop: () => {
      if (recorder.state !== "inactive") recorder.stop();
      stream.getTracks().forEach((track) => track.stop());
    },
  };
}
