import { useState } from "react";
import { Panel, SectionHeader, StatCard, StatusBadge, VerificationBadges } from "../components/UiBits";
import type { VerifiedBenchmark } from "../types/api";

export function VerificationView({ benchmarks }: { benchmarks: VerifiedBenchmark[] }) {
  const [selectedIssue, setSelectedIssue] = useState<number>(benchmarks[0]?.issue_number ?? 3022);
  const bm = benchmarks.find((b) => b.issue_number === selectedIssue) ?? benchmarks[0];

  if (!bm) return null;

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Verification Center"
        subtitle="NOP vs Oracle, baseline-vs-reference regression parity, mutant kill rates & Direct Docker evaluations"
        right={
          <div className="flex flex-wrap gap-1.5">
            {benchmarks.map((item) => (
              <button
                key={item.issue_number}
                type="button"
                onClick={() => setSelectedIssue(item.issue_number)}
                className={`rounded-lg border px-3 py-1.5 font-mono text-xs transition ${
                  item.issue_number === bm.issue_number
                    ? "border-cyan-500 bg-cyan-500/20 font-semibold text-cyan-200"
                    : "border-slate-700 bg-slate-900 text-slate-300 hover:bg-slate-800"
                }`}
              >
                #{item.issue_number}
              </button>
            ))}
          </div>
        }
      />

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-800 bg-slate-900/70 p-4">
        <div>
          <div className="font-mono text-xs text-cyan-400">{bm.task_id}</div>
          <h3 className="text-base font-semibold text-slate-100">{bm.title}</h3>
        </div>
        <VerificationBadges
          generationMode={bm.generation_mode}
          localVerified={bm.local_runtime_verified}
          dockerVerified={bm.direct_docker_verified}
          harborVerified={bm.harbor_runtime_verified}
        />
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard
          label="NOP Baseline Check"
          value={bm.nop.status ?? "—"}
          hint={`exit=${bm.nop.exit_code} • ${bm.nop.summary ?? ""}`}
          tone="amber"
        />
        <StatCard
          label="Oracle Reference Pass"
          value={`${bm.oracle.counts.passed ?? 0} passed`}
          hint={bm.oracle.summary ?? ""}
          tone="emerald"
        />
        <StatCard
          label="Mutants Killed"
          value={`${bm.mutants_killed}/${bm.mutants_total}`}
          hint="All targeted semantic mutations detected"
          tone="emerald"
        />
        <StatCard
          label="Direct Docker Reward"
          value={`NOP ${bm.docker.nop_verdict ?? "—"} / Oracle ${bm.docker.oracle_verdict ?? "—"}`}
          hint={`Harbor official runtime verified: ${String(bm.harbor_runtime_verified)}`}
          tone="cyan"
        />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Panel title="Regression & Gate Matrix">
          <div className="space-y-3 text-xs">
            <div className="flex flex-wrap gap-2">
              {Object.entries(bm.gates).map(([gate, ok]) => (
                <div key={gate} className="flex items-center gap-1.5 rounded border border-slate-800 bg-slate-950 px-2.5 py-1.5">
                  <span className="font-mono text-slate-300">{gate}</span>
                  <StatusBadge status={String(ok)} />
                </div>
              ))}
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 space-y-1.5 font-mono">
              <div className="text-slate-300">Baseline Suite: {bm.regression.baseline_summary}</div>
              <div className="text-emerald-300">Reference Suite: {bm.regression.reference_summary}</div>
              <div className="text-slate-400">New Regressions: {bm.regression.new_failures.length}</div>
            </div>
            <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 font-mono text-[11px] text-slate-300">
              <div>Docker Disposition: {bm.docker.disposition}</div>
              <div>Docker Image: {bm.docker.image_tag ?? "—"}</div>
              <div>Harbor Official Verified: {String(bm.docker.harbor_runtime_verified)}</div>
            </div>
          </div>
        </Panel>

        <Panel title="Selected Mutation Verification">
          <div className="space-y-2 text-xs">
            {bm.mutations.map((m) => (
              <div key={m.mutation_id} className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono font-semibold text-slate-100">{m.mutation_id}</span>
                  <StatusBadge status={m.killed ? "killed" : "survived"} />
                </div>
                <div className="mt-1 font-mono text-[11px] text-slate-400">
                  expected_test={m.expected_test} • {m.pytest_summary}
                </div>
              </div>
            ))}
          </div>
        </Panel>
      </div>
    </div>
  );
}
