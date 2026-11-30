import { afterEach, describe, expect, it, vi } from "vitest";

import { startRecorder } from "./recorder";

type FakeProcessor = {
  onaudioprocess: ((event: AudioProcessingEvent) => void) | null;
  connect: () => void;
  disconnect: () => void;
};

class FakeAudioContext {
  static instances: FakeAudioContext[] = [];
  state: AudioContextState = "running";
  sampleRate = 8000;
  destination = {} as AudioDestinationNode;
  processor: FakeProcessor = {
    onaudioprocess: null,
    connect: () => undefined,
    disconnect: () => undefined,
  };

  constructor() {
    FakeAudioContext.instances.push(this);
  }

  async resume() {
    this.state = "running";
  }

  createMediaStreamSource() {
    return { connect: () => undefined, disconnect: () => undefined };
  }

  createScriptProcessor() {
    return this.processor;
  }

  createGain() {
    return {
      gain: { value: 1 },
      connect: () => undefined,
      disconnect: () => undefined,
    };
  }

  async close() {
    this.state = "closed";
  }
}

function feed(processor: FakeProcessor, sampleRate: number, seconds: number) {
  processor.onaudioprocess?.({
    inputBuffer: {
      getChannelData: () => new Float32Array(Math.floor(sampleRate * seconds)),
    },
  } as unknown as AudioProcessingEvent);
}

function stubMicrophone() {
  const stream = {
    getTracks: () => [{ stop: vi.fn() }],
  } as unknown as MediaStream;
  Object.defineProperty(navigator, "mediaDevices", {
    configurable: true,
    value: { getUserMedia: vi.fn().mockResolvedValue(stream) },
  });
}

describe("startRecorder", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    FakeAudioContext.instances = [];
  });

  it("emits ordered WAV chunks and flushes the final partial chunk", async () => {
    stubMicrophone();
    vi.stubGlobal("AudioContext", FakeAudioContext);
    const onChunk = vi.fn();

    const handle = await startRecorder(onChunk, 1000, 4);
    const context = FakeAudioContext.instances[0];
    feed(context.processor, context.sampleRate, 1);
    feed(context.processor, context.sampleRate, 0.5);
    await handle.stop();

    expect(onChunk.mock.calls.map(([, seq]) => seq)).toEqual([4, 5]);
    expect(onChunk.mock.calls[0][0].type).toBe("audio/wav");
  });
});
