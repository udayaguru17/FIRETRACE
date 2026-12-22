import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { checkHealth } from "../services/api";
import { fetchDatasetSummary } from "../services/dataset";
import type { ApiStatus } from "../types/fire";
import type { HistoricalDatasetSummary, SummaryStatus } from "../types/dataset";
import { fetchHistoricalAnalytics, type HistoricalAnalytics } from "../services/analytics";

export function useApiStatus(): ApiStatus {
  const [status, setStatus] = useState<ApiStatus>("Checking");
  useEffect(() => {
    const controller = new AbortController();
    checkHealth(controller.signal)
      .then(() => setStatus("Connected"))
      .catch(() => {
        if (!controller.signal.aborted) setStatus("Offline");
      });
    return () => controller.abort();
  }, []);
  return status;
}

export function useHistoricalDatasetSummary(): {
  summary: HistoricalDatasetSummary | null;
  status: SummaryStatus;
  error: string | null;
} {
  const [summary, setSummary] = useState<HistoricalDatasetSummary | null>(null);
  const [status, setStatus] = useState<SummaryStatus>("loading");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchDatasetSummary(controller.signal)
      .then((result) => {
        setSummary(result);
        setStatus("ready");
      })
      .catch((cause: unknown) => {
        if (controller.signal.aborted) return;
        const message = cause instanceof Error ? cause.message : "Dataset summary request failed";
        setError(message);
        setStatus(message.includes("(404)") || message.includes("(503)") ? "unavailable" : "error");
      });
    return () => controller.abort();
  }, []);

  return { summary, status, error };
}

export function useHistoricalAnalytics(
  dateFrom: string,
  dateTo: string,
  enabled: boolean,
): {
  analytics: HistoricalAnalytics | null;
  status: "idle" | "loading" | "ready" | "error";
  error: string | null;
} {
  const query = useQuery({
    queryKey: ["historical-analytics", dateFrom, dateTo],
    queryFn: ({ signal }) => fetchHistoricalAnalytics(dateFrom, dateTo, signal),
    enabled,
    staleTime: 5 * 60 * 1000,
    retry: false,
  });

  return {
    analytics: query.data ?? null,
    status: !enabled
      ? "idle"
      : query.isPending
        ? "loading"
        : query.isError
          ? "error"
          : "ready",
    error: query.error instanceof Error ? query.error.message : null,
  };
}

