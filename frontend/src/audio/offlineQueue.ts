import { openDB, type DBSchema } from "idb";

import { normalizeAudioMime } from "./mime";

export type QueuedChunk = {
  id?: number;
  consultationId: number;
  seq: number;
  blob: Blob;
  mime: string;
  createdAt: number;
};

interface TriageLabsDB extends DBSchema {
  audioChunks: {
    key: number;
    value: QueuedChunk;
    indexes: { "by-consultation": number };
  };
}

const DB_NAME = "triagelabs-offline";

function db() {
  return openDB<TriageLabsDB>(DB_NAME, 1, {
    upgrade(database) {
      const store = database.createObjectStore("audioChunks", { keyPath: "id", autoIncrement: true });
      store.createIndex("by-consultation", "consultationId");
    },
  });
}

export async function enqueueChunk(chunk: Omit<QueuedChunk, "id" | "createdAt">): Promise<void> {
  const database = await db();
  await database.add("audioChunks", {
    ...chunk,
    mime: normalizeAudioMime(chunk.mime),
    createdAt: Date.now(),
  });
}

/** Remove chunks saved before MIME normalization (they carry codec parameters). */
export async function purgeStaleChunks(consultationId: number): Promise<number> {
  const database = await db();
  const chunks = await database.getAllFromIndex("audioChunks", "by-consultation", consultationId);
  let removed = 0;
  for (const chunk of chunks) {
    if (chunk.id !== undefined && normalizeAudioMime(chunk.mime) !== chunk.mime) {
      await database.delete("audioChunks", chunk.id);
      removed += 1;
    }
  }
  return removed;
}

export async function queuedChunks(consultationId: number): Promise<QueuedChunk[]> {
  const database = await db();
  const rows = await database.getAllFromIndex("audioChunks", "by-consultation", consultationId);
  return rows.sort((a, b) => a.seq - b.seq);
}

export async function queuedCount(consultationId: number): Promise<number> {
  return (await queuedChunks(consultationId)).length;
}

export async function flushChunks(
  consultationId: number,
  uploader: (seq: number, blob: Blob, mime: string) => Promise<unknown>,
): Promise<number> {
  const chunks = await queuedChunks(consultationId);
  let sent = 0;
  for (const chunk of chunks) {
    await uploader(chunk.seq, chunk.blob, chunk.mime);
    if (chunk.id !== undefined) {
      const database = await db();
      await database.delete("audioChunks", chunk.id);
    }
    sent += 1;
  }
  return sent;
}

export async function clearChunks(consultationId: number): Promise<void> {
  const database = await db();
  const chunks = await queuedChunks(consultationId);
  for (const chunk of chunks) {
    if (chunk.id !== undefined) await database.delete("audioChunks", chunk.id);
  }
}
