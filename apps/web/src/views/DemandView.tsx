import { useState } from "react";
import { Panel, SectionHeader, StatCard, StatusBadge } from "../components/UiBits";
import type { DemandPayload } from "../types/api";

export function DemandView({ data }: { data: DemandPayload }) {
  const [dispFilter, setDispFilter] = useState("all");
  const [search, setSearch] = useState("");

  const filtered = data.candidates.filter((c) => {
    if (dispFilter !== "all" && c.disposition !== dispFilter) return false;
    if (search && !`${c.issue_number} ${c.title} ${c.category}`.toLowerCase().includes(search.toLowerCase())) {
      return false;
    }
    return true;
  });

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Developer Demand Explorer"
        subtitle="Phase 2.1 multi-signal classification across preserved GitHub Issues & Search API snapshots"
      />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard label="Unique Issues Mined" value={data.total_unique_issues} tone="cyan" />
        <StatCard label="Accepted Candidates" value={data.disposition_counts.accepted ?? 0} tone="emerald" />
        <StatCard label="Review Required" value={data.disposition_counts.review_required ?? 0} tone="amber" />
        <StatCard label="Rejected Demand" value={data.disposition_counts.rejected ?? 0} tone="rose" />
      </div>

      <Panel
        title="Discovered Issue Candidates"
        right={
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={dispFilter}
              onChange={(e) => setDispFilter(e.target.value)}
              className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-slate-200"
            >
              <option value="all">All Dispositions</option>
              <option value="accepted">accepted</option>
              <option value="review_required">review_required</option>
              <option value="rejected">rejected</option>
            </select>
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search # or title..."
              className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-slate-200"
            />
          </div>
        }
      >
        <div className="max-h-[32rem] overflow-y-auto">
          <table className="w-full text-left text-xs">
            <thead className="sticky top-0 border-b border-slate-800 bg-slate-900 text-slate-400">
              <tr>
                <th className="py-2 pr-3">Issue</th>
                <th className="py-2 pr-3">Title</th>
                <th className="py-2 pr-3">Category</th>
                <th className="py-2 pr-3">Disposition</th>
                <th className="py-2 pr-3">Score</th>
                <th className="py-2">Feed</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/70">
              {filtered.map((c) => (
                <tr key={c.candidate_id} className="hover:bg-slate-800/40">
                  <td className="py-2 pr-3 font-mono">
                    <a href={c.url} target="_blank" rel="noreferrer" className="text-cyan-300 hover:underline">
                      #{c.issue_number}
                    </a>
                  </td>
                  <td className="py-2 pr-3 text-slate-200">{c.title}</td>
                  <td className="py-2 pr-3 font-mono text-slate-300">{c.category}</td>
                  <td className="py-2 pr-3">
                    <StatusBadge status={c.disposition} />
                  </td>
                  <td className="py-2 pr-3 font-mono text-emerald-300">{c.demand_score.toFixed(1)}</td>
                  <td className="py-2 font-mono text-slate-400">{c.source_feed}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  );
}
