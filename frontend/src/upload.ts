import { ApiRequestError, requestJson } from "./api";

interface UploadSession {
  upload_id: string;
  chunk_size: number;
  chunk_count: number;
  received_chunks?: number[];
  status?: string;
}

function uploadSessionKey(file: File): string {
  return `pagemark.upload:${file.name}:${file.size}:${file.lastModified}`;
}

export function clearUploadSession(file: File): void {
  sessionStorage.removeItem(uploadSessionKey(file));
}

export async function uploadFile(
  file: File,
  onProgress: (sent: number) => void,
): Promise<string> {
  const storageKey = uploadSessionKey(file);
  let upload: UploadSession | null = null;
  const previousId = sessionStorage.getItem(storageKey);
  if (previousId) {
    try {
      const existing = await requestJson<UploadSession>(
        `/api/v1/uploads/${previousId}`,
      );
      if (existing.status === "receiving") upload = existing;
      else sessionStorage.removeItem(storageKey);
    } catch (reason) {
      if (reason instanceof ApiRequestError && reason.status === 404) {
        sessionStorage.removeItem(storageKey);
      } else {
        throw reason;
      }
    }
  }

  if (!upload) {
    upload = await requestJson<UploadSession>("/api/v1/uploads", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ filename: file.name, size: file.size }),
    });
    sessionStorage.setItem(storageKey, upload.upload_id);
  }

  const receivedChunks = new Set(upload.received_chunks ?? []);
  let sent = 0;
  for (const number of receivedChunks) {
    const start = number * upload.chunk_size;
    sent += Math.min(upload.chunk_size, file.size - start);
  }
  onProgress(sent);
  for (
    let chunkNumber = 0;
    chunkNumber < upload.chunk_count;
    chunkNumber += 1
  ) {
    if (receivedChunks.has(chunkNumber)) continue;
    const start = chunkNumber * upload.chunk_size;
    const chunk = file.slice(
      start,
      Math.min(start + upload.chunk_size, file.size),
    );
    await requestJson<{ received: number }>(
      `/api/v1/uploads/${upload.upload_id}/chunks/${chunkNumber}`,
      {
        method: "PUT",
        headers: { "Content-Type": "application/octet-stream" },
        body: chunk,
      },
    );
    sent += chunk.size;
    onProgress(sent);
  }
  return upload.upload_id;
}
