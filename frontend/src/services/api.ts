export const API_URL: string = (
  import.meta.env.VITE_API_BASE_URL ?? import.meta.env.VITE_API_URL ?? ""
).replace(/\/+$/, "");
export const API_HOST_LABEL = API_URL
  ? API_URL.replace(/^https?:\/\//, "")
  : "same-origin via Vite proxy";

export interface ApiRequestOptions extends Omit<RequestInit, "body"> {
  body?: unknown;
}

function requestUrl(path: string): string {
  return `${API_URL}${path.startsWith("/") ? path : `/${path}`}`;
}

export async function requestJson(
  path: string,
  options: ApiRequestOptions = {},
): Promise<unknown> {
  const { body, headers, ...requestOptions } = options;
  const response = await fetch(requestUrl(path), {
    ...requestOptions,
    headers: {
      ...(body === undefined ? {} : { "Content-Type": "application/json" }),
      ...headers,
    },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
  const responseText = await response.text();
  let payload: unknown = null;

  if (responseText) {
    try {
      payload = JSON.parse(responseText) as unknown;
    } catch {
      if (response.ok) {
        throw new Error(`API returned invalid JSON (${response.status})`);
      }
      payload = responseText;
    }
  }

  if (!response.ok) {
    const detail = typeof payload === "object" && payload !== null && "detail" in payload
      ? payload.detail
      : payload;
    const message = typeof detail === "string"
      ? detail
      : detail === null
        ? ""
        : JSON.stringify(detail);
    throw new Error(`API request failed (${response.status})${message ? `: ${message}` : ""}`);
  }

  return payload;
}

export async function checkHealth(signal?: AbortSignal): Promise<{ status: string }> {
  const body: unknown = await requestJson("/api/health", { signal });
  if (!body || typeof body !== "object" || !("status" in body) || typeof body.status !== "string") {
    throw new Error("API health response has an invalid shape");
  }
  return { status: body.status };
}
