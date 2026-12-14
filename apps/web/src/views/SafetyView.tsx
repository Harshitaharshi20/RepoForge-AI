import { Panel, SectionHeader, StatCard, StatusBadge } from "../components/UiBits";
import type { IntegrityPayload, LiveAiEvidence, ProviderReadinessSummary } from "../types/api";

export function SafetyView({
  integrity,
  readiness,
  liveAi,
  onRefresh,
}: {
  integrity: IntegrityPayload;
  readiness: ProviderReadinessSummary;
  liveAi: LiveAiEvidence;
  onRefresh: () => Promise<void>;
}) {
  return (
    <div className="space-y-6">
      <SectionHeader
        title="Code Safety & Repository Integrity"
        subtitle="Live read-only Git verification on target/click, protected workspace boundaries, and zero-leak credential state"
        right={
          <button
            type="button"
            onClick={() => void onRefresh()}
            className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
          >
            Re-verify Target Integrity
          </button>
        }
      />

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard
          label="Integrity Verified"
          value={integrity.integrity_verified ? "PASS" : "FAIL"}
          hint={`HEAD ${integrity.actual_head?.slice(0, 12) ?? "—"}`}
          tone={integrity.integrity_verified ? "emerald" : "rose"}
        />
        <StatCard
          label="Tracked Target Files"
          value={`${integrity.tracked_file_count ?? 0}/${integrity.indexed_file_count ?? 0}`}
          hint="Git-tracked regular files hashed with SHA-256"
          tone="emerald"
        />
        <StatCard
          label="Hash Mismatches"
          value={integrity.hash_mismatches?.length ?? 0}
          hint={integrity.is_dirty ? "Dirty tree detected" : "Clean working tree"}
          tone={integrity.hash_mismatches?.length ? "rose" : "emerald"}
        />
        <StatCard
          label="Symlinks (120000)"
          value={integrity.mode_120000_count ?? 0}
          hint="External symlink reads blocked"
          tone="cyan"
        />
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Panel title="Protected Paths & Isolation Scope">
          <p className="mb-3 text-xs text-slate-300">{integrity.safety_note}</p>
          <div className="flex flex-wrap gap-2">
            {(integrity.protected_targets ?? []).map((p) => (
              <span key={p} className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1 font-mono text-xs text-emerald-300">
                {p}
              </span>
            ))}
          </div>
          <div className="mt-4 rounded-lg border border-slate-800 bg-slate-950/70 p-3 font-mono text-xs text-slate-400">
            <div>Expected HEAD: {integrity.expected_head}</div>
            <div>Actual HEAD:   {integrity.actual_head}</div>
          </div>
        </Panel>

        <Panel title="Server Provider Readiness (No Secret Exposure)">
          <div className="mb-3 flex gap-2 text-xs">
            <span className="rounded border border-slate-800 bg-slate-950 px-2.5 py-1 font-mono">
              GEMINI_API_KEY set:{" "}
              <strong className={readiness.server_gemini_key_configured ? "text-emerald-300" : "text-amber-300"}>
                {String(readiness.server_gemini_key_configured)}
              </strong>
            </span>
            <span className="rounded border border-slate-800 bg-slate-950 px-2.5 py-1 font-mono">
              GITHUB_TOKEN set:{" "}
              <strong className={readiness.server_github_token_configured ? "text-emerald-300" : "text-slate-300"}>
                {String(readiness.server_github_token_configured)}
              </strong>
            </span>
          </div>
          <div className="space-y-2 text-xs">
            {readiness.providers.map((p) => (
              <div key={`${p.provider_id}-${p.execution_mode}`} className="rounded border border-slate-800 bg-slate-950/70 p-2.5">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-semibold text-slate-200">
                    {p.provider_id} ({p.execution_mode})
                  </span>
                  <StatusBadge status={p.ready ? "verified" : "blocked"} />
                </div>
                {p.blocking_reason ? <p className="mt-1 text-amber-300">{p.blocking_reason}</p> : null}
              </div>
            ))}
          </div>
        </Panel>
      </div>

      <Panel title="Preserved Live Repair HTTP 503 Diagnostic Evidence">
        <div className="rounded-lg border border-rose-500/30 bg-slate-950/80 p-4 font-mono text-xs text-slate-200">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-rose-300">
              #{liveAi.live_repair_failure.issue_number} repair revision {liveAi.live_repair_failure.revision_id} •{" "}
              {liveAi.live_repair_failure.model_id}
            </span>
            <StatusBadge status={liveAi.live_repair_failure.failure_category ?? "transport_error"} />
          </div>
          <div className="mt-2 text-slate-400">
            attempts={liveAi.live_repair_failure.attempts} • latency={liveAi.live_repair_failure.latency_ms}ms • preflight=
            {liveAi.live_repair_failure.preflight_prompt_chars} chars / {liveAi.live_repair_failure.preflight_request_bytes} bytes
          </div>
          <pre className="mt-2 overflow-x-auto whitespace-pre-wrap text-[11px] text-rose-200">
            {liveAi.live_repair_failure.error_message}
          </pre>
        </div>
      </Panel>
    </div>
  );
}
