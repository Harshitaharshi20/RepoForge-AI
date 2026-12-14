import { useState } from "react";
import { Panel, SectionHeader, StatCard, StatusBadge } from "../components/UiBits";
import type { AssessmentPayload } from "../types/api";

export function AssessmentView({ data }: { data: AssessmentPayload }) {
  const [datasetKey, setDatasetKey] = useState<"hardened_v1_1" | "baseline_v1_0">("hardened_v1_1");
  const dataset = data[datasetKey];

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Novelty & Feasibility Assessment"
        subtitle="Phase 3 static evidence checks — never treats inferred heuristics as runtime coverage"
        right={
          <div className="flex rounded-lg border border-slate-700 bg-slate-900 p-0.5 text-xs">
            <button
              type="button"
              onClick={() => setDatasetKey("hardened_v1_1")}
              className={`rounded-md px-3 py-1 ${datasetKey === "hardened_v1_1" ? "bg-cyan-500 font-semibold text-slate-950" : "text-slate-300"}`}
            >
              Hardened v1.1.0
            </button>
            <button
              type="button"
              onClick={() => setDatasetKey("baseline_v1_0")}
              className={`rounded-md px-3 py-1 ${datasetKey === "baseline_v1_0" ? "bg-cyan-500 font-semibold text-slate-950" : "text-slate-300"}`}
            >
              Baseline v1.0.0
            </button>
          </div>
        }
      />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard label="Total Assessed" value={dataset.counts.total} tone="cyan" />
        <StatCard label="Eligible" value={dataset.counts.eligible} tone="emerald" />
        <StatCard label="Review Required" value={dataset.counts.review_required} tone="amber" />
        <StatCard label="Excluded" value={dataset.counts.excluded} tone="rose" />
      </div>

      <Panel title={`Assessment Manifest (${dataset.path})`}>
        <div className="max-h-[34rem] overflow-y-auto">
          <table className="w-full text-left text-xs">
            <thead className="sticky top-0 border-b border-slate-800 bg-slate-900 text-slate-400">
              <tr>
                <th className="py-2 pr-3">Issue</th>
                <th className="py-2 pr-3">Title</th>
                <th className="py-2 pr-3">Outcome</th>
                <th className="py-2 pr-3">Novelty</th>
                <th className="py-2 pr-3">Feasibility</th>
                <th className="py-2">Reasons / Uncertainties</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {dataset.decisions.map((d) => (
                <tr key={d.candidate_id} className="hover:bg-slate-800/40">
                  <td className="py-2.5 pr-3 font-mono text-cyan-300">#{d.issue_number}</td>
                  <td className="py-2.5 pr-3 text-slate-200">{d.original_title}</td>
                  <td className="py-2.5 pr-3">
                    <StatusBadge status={d.outcome} />
                  </td>
                  <td className="py-2.5 pr-3">
                    <StatusBadge status={d.novelty_status} />
                  </td>
                  <td className="py-2.5 pr-3">
                    <StatusBadge status={d.feasibility_status} />
                  </td>
                  <td className="py-2.5 font-mono text-[11px] text-slate-400">
                    {d.decision_reasons.join(", ") || "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}
