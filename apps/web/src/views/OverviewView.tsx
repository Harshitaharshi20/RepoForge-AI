import { Panel, SectionHeader, StatCard, StatusBadge, VerificationBadges } from "../components/UiBits";
import type { OverviewPayload, PageId } from "../types/api";

export function OverviewView({
  data,
  onNavigate,
  onInspectSpec,
}: {
  data: OverviewPayload;
  onNavigate: (page: PageId) => void;
  onInspectSpec: (genId: string) => void;
}) {
  const { metrics, project, benchmarks_preview, live_ai_evidence, integrity } = data;
  return (
    <div className="space-y-6">
      <SectionHeader
        title="Platform Overview"
        subtitle={`${project.tagline} (${project.target_repository} • ${project.target_version})`}
        right={
          <button
            type="button"
            onClick={() => onNavigate("new-run")}
            className="rounded-lg bg-cyan-500 px-3.5 py-2 text-xs font-semibold text-slate-950 transition hover:bg-cyan-400"
          >
            New Factory Run
          </button>
        }
      />

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
        <StatCard
          label="Verified Benchmarks"
          value={metrics.verified_benchmarks}
          hint={`${metrics.direct_docker_verified_count}/5 Direct Docker • ${metrics.harbor_runtime_verified_count}/5 Official Harbor`}
          tone="emerald"
        />
        <StatCard
          label="Feature Tests Passing"
          value={metrics.passing_feature_test_cases}
          hint="Oracle passes across all 5 benchmarks"
          tone="cyan"
        />
        <StatCard
          label="Mutants Detected"
          value={`${metrics.mutants_detected}/${metrics.mutants_total}`}
          hint="Selected semantic mutations killed"
          tone="emerald"
        />
        <StatCard
          label="Tracked Target Files"
          value={`${metrics.unchanged_tracked_files}/${metrics.tracked_repository_files}`}
          hint={integrity.integrity_verified ? "0 modified • baseline SHA matched" : "Integrity alert"}
          tone={integrity.integrity_verified ? "emerald" : "rose"}
        />
        <StatCard
          label="Rejected / Excluded"
          value={`${metrics.rejected_regression_count} + ${metrics.excluded_count}`}
          hint="#2992 regression + non-feature exclusions (#3077)"
          tone="amber"
        />
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
        <Panel
          className="xl:col-span-2"
          title="Verified Benchmark Matrix"
          subtitle="Metrics loaded directly from persisted verification.json and direct Docker evaluation artifacts"
          right={
            <button
              type="button"
              onClick={() => onNavigate("benchmarks")}
              className="text-xs font-medium text-cyan-400 hover:text-cyan-300"
            >
              Open Benchmark Library →
            </button>
          }
        >
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Issue</th>
                  <th className="py-2 pr-3">Feature Challenge</th>
                  <th className="py-2 pr-3">Oracle</th>
                  <th className="py-2 pr-3">Mutants</th>
                  <th className="py-2">Verification Lineage</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {benchmarks_preview.map((b) => (
                  <tr key={b.issue_number} className="hover:bg-slate-800/40">
                    <td className="py-2.5 pr-3 font-mono text-cyan-300">#{b.issue_number}</td>
                    <td className="py-2.5 pr-3 font-medium text-slate-200">{b.title}</td>
                    <td className="py-2.5 pr-3 font-mono text-emerald-300">{b.oracle_passed} passed</td>
                    <td className="py-2.5 pr-3 font-mono text-slate-300">
                      {b.mutants_killed}/{b.mutants_total}
                    </td>
                    <td className="py-2.5">
                      <VerificationBadges
                        generationMode={b.generation_mode}
                        localVerified={b.local_runtime_verified}
                        dockerVerified={b.direct_docker_verified}
                        harborVerified={b.harbor_runtime_verified}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>

        <Panel
          title="Live AI Provenance & Observed Blockers"
          subtitle="Real Gemini API runs preserved alongside offline-verified deliverables"
        >
          <div className="space-y-3 text-xs">
            {live_ai_evidence.live_generations.map((lg) => (
              <div key={lg.generation_id} className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono font-semibold text-indigo-300">
                    #{lg.issue_number} • {lg.generation_id}
                  </span>
                  <StatusBadge status={lg.disposition ?? "unknown"} />
                </div>
                <div className="mt-1.5 text-slate-400">
                  {lg.model_id} • {lg.finish_reason} • {lg.token_usage.totalTokenCount ?? 0} tokens • {lg.latency_ms}ms
                </div>
                <button
                  type="button"
                  onClick={() => onInspectSpec(lg.generation_id)}
                  className="mt-2 text-xs font-medium text-cyan-400 hover:text-cyan-300"
                >
                  Inspect Specification Package →
                </button>
              </div>
            ))}

            <div className="rounded-lg border border-rose-500/30 bg-rose-500/5 p-3">
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono font-semibold text-rose-300">
                  Repair #{live_ai_evidence.live_repair_failure.issue_number} •{" "}
                  {live_ai_evidence.live_repair_failure.revision_id}
                </span>
                <StatusBadge status={live_ai_evidence.live_repair_failure.failure_category ?? "failed"} />
              </div>
              <p className="mt-1 text-slate-300">
                {live_ai_evidence.live_repair_failure.model_id} returned HTTP 503 after{" "}
                {live_ai_evidence.live_repair_failure.attempts} bounded attempts (
                {live_ai_evidence.live_repair_failure.latency_ms}ms). Failure evidence preserved verbatim.
              </p>
            </div>
          </div>
        </Panel>
      </div>
    </div>
  );
}
