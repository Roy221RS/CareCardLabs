export type ChunkHandler = (blob: Blob, seq: number) => void | Promise<void>;

export type RecorderHandle = {
  stop: () => Promise<void>;
  stream: MediaStream;
};

const SAMPLE_RATE_FALLBACK = 48000;

function encodeWav(samples: Float32Array, sampleRate: number): ArrayBuffer {
  const buffer = new ArrayBuffer(44 + samples.length * 2);
  const view = new DataView(buffer);
  const write = (offset: number, value: string) => {
    for (let index = 0; index < value.length; index += 1) {
      view.setUint8(offset + index, value.charCodeAt(index));
    }
  };

  write(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  write(8, "WAVE");
  write(12, "fmt ");
  view.setUint32(16, 16, true); // PCM chunk size
  view.setUint16(20, 1, true); // PCM format
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true); // byte rate
  view.setUint16(32, 2, true); // block align
  view.setUint16(34, 16, true); // bits per sample
  write(36, "data");
  view.setUint32(40, samples.length * 2, true);

  let offset = 44;
  for (const sample of samples) {
    const clamped = Math.max(-1, Math.min(1, sample));
    view.setInt16(offset, clamped < 0 ? clamped * 0x8000 : clamped * 0x7fff, true);
    offset += 2;
  }
  return buffer;
}

/**
 * Capture PCM WAV chunks so the backend can merge them losslessly and run
 * Sarvam batch diarization at the end of the consultation. MediaRecorder's
 * WebM chunks cannot be concatenated safely, which left every live segment
 * with speaker="unknown".
 */
export async function startRecorder(
  onChunk: ChunkHandler,
  chunkMs = 5000,
  startSeq = 1,
): Promise<RecorderHandle> {
  if (!navigator.mediaDevices?.getUserMedia || typeof AudioContext === "undefined") {
    throw new Error("Microphone recording is unavailable in this browser");
  }

  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const context = new AudioContext();
  if (context.state === "suspended") await context.resume();

  const source = context.createMediaStreamSource(stream);
  const processor = context.createScriptProcessor(4096, 1, 1);
  const sink = context.createGain();
  sink.gain.value = 0; // keep the processor running without audible playback
  source.connect(processor);
  processor.connect(sink);
  sink.connect(context.destination);

  const sampleRate = context.sampleRate || SAMPLE_RATE_FALLBACK;
  const samplesPerChunk = Math.max(1, Math.floor((chunkMs / 1000) * sampleRate));
  let buffers: Float32Array[] = [];
  let sampleCount = 0;
  let seq = startSeq;
  const pending: Promise<void>[] = [];

  const emit = () => {
    if (sampleCount === 0) return;
    const merged = new Float32Array(sampleCount);
    let offset = 0;
    for (const buffer of buffers) {
      merged.set(buffer, offset);
      offset += buffer.length;
    }
    buffers = [];
    sampleCount = 0;
    const blob = new Blob([encodeWav(merged, sampleRate)], { type: "audio/wav" });
    const currentSeq = seq++;
    const result = onChunk(blob, currentSeq);
    if (result) pending.push(result);
  };

  processor.onaudioprocess = (event) => {
    const input = event.inputBuffer.getChannelData(0);
    buffers.push(new Float32Array(input));
    sampleCount += input.length;
    if (sampleCount >= samplesPerChunk) emit();
  };

  return {
    stream,
    stop: async () => {
      processor.onaudioprocess = null;
      source.disconnect();
      processor.disconnect();
      sink.disconnect();
      emit(); // final partial chunk
      await context.close();
      stream.getTracks().forEach((track) => track.stop());
      await Promise.allSettled(pending);
    },
  };
}
