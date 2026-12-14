import type {
  AssessmentPayload,
  DemandPayload,
  FactoryRunItem,
  LiveAiEvidence,
  OverviewPayload,
  ProviderReadinessSummary,
  RejectedPayload,
  RepoIntelPayload,
  RunsStatusPayload,
  IntegrityPayload,
  VerifiedBenchmark,
} from "../types/api";

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const err = (await res.json()) as { detail?: string };
      if (err.detail) detail = err.detail;
    } catch {
      // ignore non-json error bodies
    }
    throw new Error(detail);
  }
  return (await res.json()) as T;
}

export interface StartRunInput {
  repo_key: "target/click";
  expected_head: string;
  issue_numbers: number[];
  provider_id: "mock" | "replay" | "gemini";
  model_id: string;
  execution_mode: "offline_fixture" | "replay" | "live";
  allow_live: boolean;
  include_review_required: boolean;
  pause_for_approval: boolean;
  run_label?: string;
}

export const api = {
  overview: () => fetchJson<OverviewPayload>("/api/overview"),
  intel: () => fetchJson<RepoIntelPayload>("/api/intel"),
  demand: () => fetchJson<DemandPayload>("/api/demand"),
  assessment: () => fetchJson<AssessmentPayload>("/api/assessment"),
  benchmarks: () => fetchJson<{ count: number; benchmarks: VerifiedBenchmark[] }>("/api/benchmarks"),
  benchmarkDetail: (issue: number) =>
    fetchJson<VerifiedBenchmark & { specification?: Record<string, unknown>; validation?: Record<string, unknown>; instruction_md?: string | null }>(
      `/api/benchmarks/${issue}`,
    ),
  specification: (generationId: string) =>
    fetchJson<{
      package_dir: string;
      specification: Record<string, unknown>;
      validation: Record<string, unknown>;
      metadata: Record<string, unknown>;
      instruction_md: string | null;
    }>(`/api/specifications/${generationId}`),
  rejected: () => fetchJson<RejectedPayload>("/api/rejected"),
  safety: () =>
    fetchJson<{
      integrity: IntegrityPayload;
      provider_readiness: ProviderReadinessSummary;
      live_ai_evidence: LiveAiEvidence;
    }>("/api/safety"),
  runs: () => fetchJson<RunsStatusPayload>("/api/runs"),
  runDetail: (runKey: string) => fetchJson<FactoryRunItem>(`/api/runs/${encodeURIComponent(runKey)}`),
  startRun: (body: StartRunInput) =>
    fetchJson<{ accepted: boolean; run: RunsStatusPayload["active_run"] }>("/api/runs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }),
};
