import { Panel, SectionHeader, StatusBadge } from "../components/UiBits";
import type { RejectedPayload } from "../types/api";

export function RejectedView({ data }: { data: RejectedPayload }) {
  return (
    <div className="space-y-6">
      <SectionHeader
        title="Rejected Challenges & Gate Enforcement"
        subtitle="Evidence-backed rejections proving verification gates are never bypassed"
      />

      {data.runtime_regression_rejections.map((r) => (
        <Panel
          key={r.issue_number}
          title={`Runtime Regression Rejection: #${r.issue_number} — ${r.title}`}
          subtitle={r.rejection_stage}
          right={<StatusBadge status="rejected" />}
        >
          <p className="mb-3 text-sm text-slate-300">{r.root_cause}</p>
          <div className="mb-3 flex flex-wrap gap-2">
            {Object.entries(r.gates).map(([k, v]) => (
              <span key={k} className="rounded border border-slate-800 bg-slate-950 px-2.5 py-1 font-mono text-xs">
                {k}: <strong className={v ? "text-emerald-300" : "text-rose-400"}>{String(v)}</strong>
              </span>
            ))}
          </div>
          <div className="mb-3 font-mono text-xs text-slate-400">
            Baseline: {r.regression_baseline_summary} • Reference: {r.regression_reference_summary}
          </div>
          {r.failing_cases.length > 0 && (
            <div className="space-y-1.5">
              {r.failing_cases.map((fc) => (
                <div key={fc.node} className="rounded border border-rose-500/30 bg-rose-500/5 px-3 py-2 font-mono text-xs text-rose-200">
                  {fc.node} ({fc.outcome})
                </div>
              ))}
            </div>
          )}
        </Panel>
      ))}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Panel title="Demand & Assessment Non-Feature Exclusions (incl. #3077)">
          <div className="max-h-96 overflow-y-auto space-y-2 text-xs">
            {data.demand_and_assessment_exclusions.map((ex) => (
              <div key={ex.candidate_id} className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono font-semibold text-amber-300">
                    #{ex.issue_number} ({ex.category ?? "excluded"})
                  </span>
                  <StatusBadge status={ex.assessment_outcome} />
                </div>
                <div className="mt-1 text-slate-200">{ex.title}</div>
                <div className="mt-1 font-mono text-[11px] text-rose-300">{ex.reasons.join(", ")}</div>
              </div>
            ))}
          </div>
        </Panel>

        <Panel title="Historical Specification Gate Rejections">
          <div className="space-y-3 text-xs">
            {data.historical_gate_rejections.map((hg) => (
              <div key={hg.generation_id} className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-semibold text-slate-100">
                    {hg.task_id} • {hg.generation_id}
                  </span>
                  <StatusBadge status={hg.disposition} />
                </div>
                <div className="mt-2 space-y-1 font-mono text-[11px] text-rose-300">
                  {hg.errors.map((err, i) => (
                    <div key={i}>{err}</div>
                  ))}
                </div>
                <div className="mt-2 font-mono text-[11px] text-slate-500">{hg.evidence_path}</div>
              </div>
            ))}
          </div>
        </Panel>
      </div>
    </div>
  );
}
