import { requestJson } from "./api";

export type BackgroundJobStatus =
  | "queued"
  | "running"
  | "completed"
  | "failed"
  | "cancelled";

export interface BackgroundJob {
  job_id: string;
  job_type: string;
  status: BackgroundJobStatus;
  parameters: Record<string, unknown>;
  progress: number;
  progress_message: string | null;
  result: Record<string, unknown> | null;
  error: string | null;
  created_at: string;
  updated_at: string;
  started_at: string | null;
  finished_at: string | null;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function parseJob(value: unknown): BackgroundJob {
  const statuses: BackgroundJobStatus[] = [
    "queued",
    "running",
    "completed",
    "failed",
    "cancelled",
  ];
  if (!isRecord(value)
    || typeof value.job_id !== "string"
    || typeof value.job_type !== "string"
    || typeof value.status !== "string"
    || !statuses.includes(value.status as BackgroundJobStatus)
    || !isRecord(value.parameters)
    || typeof value.progress !== "number"
    || !Number.isInteger(value.progress)
    || typeof value.created_at !== "string"
    || typeof value.updated_at !== "string") {
    throw new Error("Background job response has an invalid shape");
  }
  if (value.result !== null && value.result !== undefined && !isRecord(value.result)) {
    throw new Error("Background job result has an invalid shape");
  }

  return {
    job_id: value.job_id,
    job_type: value.job_type,
    status: value.status as BackgroundJobStatus,
    parameters: value.parameters,
    progress: value.progress,
    progress_message: typeof value.progress_message === "string" ? value.progress_message : null,
    result: isRecord(value.result) ? value.result : null,
    error: typeof value.error === "string" ? value.error : null,
    created_at: value.created_at,
    updated_at: value.updated_at,
    started_at: typeof value.started_at === "string" ? value.started_at : null,
    finished_at: typeof value.finished_at === "string" ? value.finished_at : null,
  };
}

export async function fetchRecentMatchingJobs(signal: AbortSignal): Promise<BackgroundJob[]> {
  const body: unknown = await requestJson("/api/jobs?limit=10", { signal });
  if (!isRecord(body) || !Array.isArray(body.jobs)) {
    throw new Error("Background job list has an invalid shape");
  }
  return body.jobs.map(parseJob);
}

export async function submitTerraAquaJob(
  dateFrom: string,
  dateTo: string,
): Promise<BackgroundJob> {
  const body = await requestJson("/api/jobs", {
    method: "POST",
    body: {
      job_type: "terra_aqua_matching",
      parameters: { date_from: dateFrom, date_to: dateTo },
    },
  });
  return parseJob(body);
}

export async function cancelBackgroundJob(jobId: string): Promise<BackgroundJob> {
  return parseJob(await requestJson(`/api/jobs/${encodeURIComponent(jobId)}/cancel`, {
    method: "POST",
  }));
}
