import { useState } from "react";
import { Panel, SectionHeader, StatCard } from "../components/UiBits";
import type { RepoIntelPayload } from "../types/api";

export function RepoIntelView({ data }: { data: RepoIntelPayload }) {
  const [query, setQuery] = useState("");
  const filteredModules = data.modules.filter((m) =>
    `${m.module_name} ${m.relative_path}`.toLowerCase().includes(query.toLowerCase()),
  );

  return (
    <div className="space-y-6">
      <SectionHeader
        title="Repository Intelligence"
        subtitle={`${data.repository} @ ${data.git_head} — static AST, config & heuristic test mapping`}
      />

      <div className="rounded-lg border border-amber-500/30 bg-amber-500/5 px-4 py-2.5 text-xs text-amber-200">
        {data.coverage_disclaimer}
      </div>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-6">
        <StatCard label="Tracked Files" value={data.summary.tracked_files} tone="emerald" />
        <StatCard label="Source Modules" value={data.summary.source_modules} tone="cyan" />
        <StatCard label="Indexed Symbols" value={data.summary.indexed_symbols} tone="cyan" />
        <StatCard label="Import Edges" value={data.summary.internal_imports} tone="slate" />
        <StatCard label="Test Files" value={data.summary.test_files} tone="slate" />
        <StatCard label="Heuristic Mappings" value={data.summary.heuristic_mappings} tone="amber" />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Panel className="lg:col-span-2" title="Source Modules & Symbols" right={
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Filter modules..."
            className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-slate-200"
          />
        }>
          <div className="max-h-96 overflow-y-auto">
            <table className="w-full text-left text-xs">
              <thead className="sticky top-0 bg-slate-900 text-slate-400">
                <tr className="border-b border-slate-800">
                  <th className="py-2 pr-3">Module</th>
                  <th className="py-2 pr-3">File Path</th>
                  <th className="py-2 pr-3">Lines</th>
                  <th className="py-2">Symbols</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70">
                {filteredModules.map((m) => (
                  <tr key={m.module_name} className="hover:bg-slate-800/40">
                    <td className="py-2 pr-3 font-mono text-cyan-300">{m.module_name}</td>
                    <td className="py-2 pr-3 font-mono text-slate-300">{m.relative_path}</td>
                    <td className="py-2 pr-3 font-mono text-slate-400">{m.line_count ?? "—"}</td>
                    <td className="py-2 font-mono text-emerald-300">{m.symbol_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>

        <div className="space-y-4">
          <Panel title="Heuristic Mapping Methods">
            <div className="space-y-2 text-xs">
              {Object.entries(data.mapping_method_breakdown).map(([method, count]) => (
                <div key={method} className="flex items-center justify-between rounded border border-slate-800 bg-slate-950/70 px-3 py-2">
                  <span className="font-mono text-slate-300">{method}</span>
                  <span className="font-mono font-semibold text-cyan-300">{count}</span>
                </div>
              ))}
            </div>
          </Panel>
          <Panel title="Tracked File Extensions">
            <div className="flex flex-wrap gap-2 text-xs">
              {Object.entries(data.extension_breakdown)
                .sort((a, b) => b[1] - a[1])
                .map(([ext, count]) => (
                  <span key={ext} className="rounded-md border border-slate-800 bg-slate-950 px-2.5 py-1 font-mono text-slate-300">
                    {ext}: <strong className="text-cyan-300">{count}</strong>
                  </span>
                ))}
            </div>
          </Panel>
        </div>
      </div>
    </div>
  );
}
