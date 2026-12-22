import { requestJson } from "../services/api";

export function apiGet(path: string): Promise<unknown> {
  return requestJson(`/api${path}`);
}

export function apiPost(path: string): Promise<unknown> {
  return requestJson(`/api${path}`, { method: "POST" });
}
