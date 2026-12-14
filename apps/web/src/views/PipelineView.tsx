import { useState } from "react";
import { Panel, SectionHeader, StatusBadge } from "../components/UiBits";
import type { RunsStatusPayload } from "../types/api";

export function PipelineView({
  runsStatus,
  onRefresh,
  onInspectSpec,
}: {
  runsStatus: RunsStatusPayload;
  onRefresh: () => Promise<void>;
  onInspectSpec: (genId: string) => void;
}) {
  const [selectedRunKey, setSelectedRunKey] = useState<string>(
    runsStatus.persisted_runs[0]?.dir_name ?? "factory",
  );
  const activePersisted =
    runsStatus.persisted_runs.find(
      (r) => r.dir_name === selectedRunKey || r.run_id === selectedRunKey,
    ) ?? runsStatus.persisted_runs[0];

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Pipeline Monitor"
        subtitle="Stage-by-stage state, approval checkpoints, AI telemetry, and blockers across persisted factory runs"
        right={
          <button
            type="button"
            onClick={() => void onRefresh()}
            className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
          >
            Refresh Runs
          </button>
        }
      />

      {runsStatus.active_run && (
        <Panel title="Latest UI Session Job">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="space-x-2">
              <span className="font-mono font-semibold text-cyan-300">{runsStatus.active_run.run_key}</span>
              <StatusBadge status={runsStatus.active_run.status} />
              <span className="text-slate-400">
                {runsStatus.active_run.provider_id} / {runsStatus.active_run.execution_mode}
              </span>
            </div>
            <span className="font-mono text-slate-400">{runsStatus.active_run.output_dir}</span>
          </div>
          {runsStatus.active_run.error && (
            <p className="mt-2 font-mono text-xs text-rose-300">{runsStatus.active_run.error}</p>
          )}
        </Panel>
      )}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Panel title="Persisted Factory Runs">
          <div className="space-y-2 text-xs">
            {runsStatus.persisted_runs.map((r) => {
              const selected = activePersisted?.dir_name === r.dir_name;
              return (
                <button
                  key={`${r.dir_name}-${r.run_id}`}
                  type="button"
                  onClick={() => setSelectedRunKey(r.dir_name)}
                  className={`w-full rounded-lg border p-3 text-left transition ${
                    selected
                      ? "border-cyan-500/60 bg-cyan-500/10"
                      : "border-slate-800 bg-slate-950/70 hover:border-slate-700"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono font-semibold text-slate-100">{r.dir_name}</span>
                    <StatusBadge status={r.execution_mode} />
                  </div>
                  <div className="mt-1 font-mono text-[11px] text-slate-400">
                    run_id={r.run_id} • {r.provider_id} ({r.model_id})
                  </div>
                  <div className="mt-1.5 flex flex-wrap gap-1.5 font-mono text-[11px] text-slate-300">
                    {Object.entries(r.counts).map(([k, v]) =>
                      v > 0 ? (
                        <span key={k} className="rounded bg-slate-800 px-1.5 py-0.5">
                          {k}:{v}
                        </span>
                      ) : null,
                    )}
                  </div>
                </button>
              );
            })}
          </div>
        </Panel>

        <Panel
          className="lg:col-span-2"
          title={activePersisted ? `Run Details — ${activePersisted.dir_name} (${activePersisted.run_id})` : "Select a Run"}
          subtitle={activePersisted ? `Output: ${activePersisted.output_dir} • Baseline: ${activePersisted.baseline_commit}` : undefined}
        >
          {activePersisted ? (
            <div className="space-y-4">
              {activePersisted.tasks.map((t) => (
                <div key={t.candidate_id} className="rounded-lg border border-slate-800 bg-slate-950/70 p-3.5 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <span className="font-mono text-sm font-semibold text-cyan-300">#{t.issue_number}</span>{" "}
                      <span className="font-medium text-slate-100">{t.title}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <StatusBadge status={t.state} />
                      <StatusBadge status={t.approval_status} />
                    </div>
                  </div>

                  <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {Object.values(t.stages).map((st) => (
                      <div key={st.stage_name} className="rounded border border-slate-800/80 bg-slate-900/70 p-2">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono text-[11px] font-semibold text-slate-200">{st.stage_name}</span>
                          <StatusBadge status={st.status} />
                        </div>
                        <p className="mt-1 text-[11px] text-slate-400">{st.detail}</p>
                        {typeof st.metrics?.token_usage === "object" && st.metrics?.token_usage !== null ? (
                          <div className="mt-1 font-mono text-[11px] text-indigo-300">
                            tokens: {(st.metrics.token_usage as { totalTokenCount?: number }).totalTokenCount ?? "—"} • finish:{" "}
                            {String(st.metrics.finish_reason ?? "—")}
                          </div>
                        ) : null}
                      </div>
                    ))}
                  </div>

                  <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2">
                    <span className="font-mono text-[11px] text-slate-400">
                      spec={t.generation_id ?? "—"} • tests={t.test_function_count ?? "—"}
                    </span>
                    {t.generation_id ? (
                      <button
                        type="button"
                        onClick={() => onInspectSpec(t.generation_id!)}
                        className="text-xs font-medium text-cyan-400 hover:text-cyan-300"
                      >
                        Inspect Specification →
                      </button>
                    ) : null}
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-xs text-slate-400">No factory run selected.</p>
          )}
        </Panel>
      </div>
    </div>
  );
}
