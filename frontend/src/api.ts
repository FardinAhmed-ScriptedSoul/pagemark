export type JobStatus =
  | "queued"
  | "processing"
  | "completed"
  | "partial"
  | "failed"
  | "cancelled"
  | "expired";

export interface JobSnapshot {
  job_id: string;
  status: JobStatus;
  stage: string;
  pages_total: number | null;
  pages_completed: number;
  warnings: string[];
  result_available: boolean;
}

export interface ApiError {
  detail?: string;
  error?: { code?: string; message?: string };
}

export class ApiRequestError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code?: string,
  ) {
    super(message);
  }
}

export async function requestJson<T>(
  url: string,
  init?: RequestInit,
): Promise<T> {
  const response = await fetch(url, { credentials: "include", ...init });
  if (!response.ok) {
    const body = (await response.json().catch(() => ({}))) as ApiError;
    throw new ApiRequestError(
      body.error?.message ??
        body.detail ??
        `Request failed (${response.status})`,
      response.status,
      body.error?.code,
    );
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}
