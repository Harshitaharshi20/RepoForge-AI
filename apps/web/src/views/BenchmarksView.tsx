import { Panel, SectionHeader, StatusBadge, VerificationBadges } from "../components/UiBits";
import type { VerifiedBenchmark } from "../types/api";

export function BenchmarksView({
  benchmarks,
  onInspectSpec,
}: {
  benchmarks: VerifiedBenchmark[];
  onInspectSpec: (genId: string) => void;
}) {
  return (
    <div className="space-y-6">
      <SectionHeader
        title="Benchmark Library"
        subtitle="Downloadable verified Harbor benchmark archives with generation/verification provenance"
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {benchmarks.map((b) => (
          <Panel key={b.issue_number} className="flex flex-col justify-between">
            <div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-mono text-sm font-bold text-cyan-300">
                  #{b.issue_number} • {b.task_id}
                </span>
                <StatusBadge status={b.docker.disposition ?? "verified"} />
              </div>
              <h3 className="mt-1.5 text-base font-semibold text-slate-100">{b.title}</h3>

              <div className="mt-3">
                <VerificationBadges
                  generationMode={b.generation_mode}
                  localVerified={b.local_runtime_verified}
                  dockerVerified={b.direct_docker_verified}
                  harborVerified={b.harbor_runtime_verified}
                />
              </div>

              <div className="mt-4 grid grid-cols-3 gap-2 rounded-lg border border-slate-800 bg-slate-950/70 p-2.5 text-center font-mono text-xs">
                <div>
                  <div className="text-[10px] text-slate-400">ORACLE</div>
                  <div className="font-semibold text-emerald-300">{b.oracle.counts.passed ?? 0} pass</div>
                </div>
                <div>
                  <div className="text-[10px] text-slate-400">MUTANTS</div>
                  <div className="font-semibold text-emerald-300">
                    {b.mutants_killed}/{b.mutants_total} killed
                  </div>
                </div>
                <div>
                  <div className="text-[10px] text-slate-400">SPEC / SCENARIOS</div>
                  <div className="font-semibold text-cyan-300">
                    {b.specification_summary.requirements_count} / {b.specification_summary.test_scenarios_count}
                  </div>
                </div>
              </div>

              <div className="mt-3 space-y-1 font-mono text-[11px] text-slate-400">
                <div className="truncate">Harbor Dir: {b.artifacts.harbor_dir}</div>
                <div className="truncate">Ref SHA: {b.artifacts.reference_patch_sha256 ?? "—"}</div>
                {b.live_spec_reference ? (
                  <div className="text-indigo-300">Companion Live Gemini Spec: {b.live_spec_reference}</div>
                ) : null}
              </div>
            </div>

            <div className="mt-4 flex flex-wrap items-center justify-between gap-2 border-t border-slate-800 pt-3">
              <div className="flex gap-2">
                {b.generation_id ? (
                  <button
                    type="button"
                    onClick={() => onInspectSpec(b.generation_id!)}
                    className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
                  >
                    Inspect Spec
                  </button>
                ) : null}
                {b.live_spec_reference ? (
                  <button
                    type="button"
                    onClick={() => onInspectSpec(b.live_spec_reference!)}
                    className="rounded-lg border border-indigo-500/40 bg-indigo-500/10 px-3 py-1.5 text-xs text-indigo-200 hover:bg-indigo-500/20"
                  >
                    Live AI Spec ({b.live_spec_reference})
                  </button>
                ) : null}
              </div>
              <a
                href={`/api/benchmarks/${b.issue_number}/download`}
                download
                className="rounded-lg bg-cyan-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400"
              >
                Download .zip
              </a>
            </div>
          </Panel>
        ))}
      </div>
    </div>
  );
}
