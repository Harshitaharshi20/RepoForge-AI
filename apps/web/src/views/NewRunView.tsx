import { useState, type FormEvent } from "react";
import { api } from "../api/client";
import { Panel, SectionHeader, StatusBadge } from "../components/UiBits";
import type { PageId, ProviderReadinessSummary, RunsStatusPayload } from "../types/api";

const SUPPORTED_ISSUES = [
  { issue: 2679, title: "Option(show_range=False) for IntRange / FloatRange" },
  { issue: 2683, title: "Dynamic command-path substitution in help text" },
  { issue: 1428, title: "Path(exists=False) rejects existing paths" },
  { issue: 3788, title: "Argument(hidden=True) visibility control" },
  { issue: 2992, title: "Usage in to_info_dict() (expected regression rejection demo)" },
];

export function NewRunView({
  runsStatus,
  readiness,
  pinnedHead,
  onStarted,
  onNavigate,
}: {
  runsStatus: RunsStatusPayload;
  readiness: ProviderReadinessSummary;
  pinnedHead: string;
  onStarted: () => Promise<void>;
  onNavigate: (page: PageId) => void;
}) {
  const [selectedIssues, setSelectedIssues] = useState<number[]>([2679]);
  const [executionMode, setExecutionMode] = useState<"offline_fixture" | "replay" | "live">("offline_fixture");
  const [providerId, setProviderId] = useState<"mock" | "replay" | "gemini">("mock");
  const [modelId, setModelId] = useState("mock-factory-v1");
  const [allowLive, setAllowLive] = useState(false);
  const [includeReview, setIncludeReview] = useState(true);
  const [pauseForApproval, setPauseForApproval] = useState(false);
  const [runLabel, setRunLabel] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const handleModeChange = (mode: "offline_fixture" | "replay" | "live") => {
    setExecutionMode(mode);
    if (mode === "offline_fixture") {
      setProviderId("mock");
      setModelId("mock-factory-v1");
      setAllowLive(false);
    } else if (mode === "replay") {
      setProviderId("replay");
      setModelId("gemini-3.5-flash-lite");
      setAllowLive(false);
    } else {
      setProviderId("gemini");
      setModelId("gemini-3.5-flash-lite");
    }
  };

  const toggleIssue = (num: number) => {
    setSelectedIssues((prev) =>
      prev.includes(num) ? (prev.length > 1 ? prev.filter((x) => x !== num) : prev) : [...prev, num],
    );
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    setSuccessMsg(null);
    try {
      const res = await api.startRun({
        repo_key: "target/click",
        expected_head: pinnedHead,
        issue_numbers: selectedIssues,
        provider_id: providerId,
        model_id: modelId,
        execution_mode: executionMode,
        allow_live: allowLive,
        include_review_required: includeReview,
        pause_for_approval: pauseForApproval,
        run_label: runLabel.trim() || undefined,
      });
      setSuccessMsg(`Accepted run '${res.run?.run_key}' -> ${res.run?.output_dir}`);
      await onStarted();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start factory run");
    } finally {
      setSubmitting(false);
    }
  };

  const liveDisabledReason = !readiness.server_gemini_key_configured
    ? "Server GEMINI_API_KEY is not configured in API process environment."
    : !allowLive
      ? "Explicit live authorization checkbox required."
      : null;

  return (
    <div className="space-y-6">
      <SectionHeader
        title="New Factory Run"
        subtitle="Controlled orchestration launcher — validated parameters, concurrency lock, offline default"
        right={
          <button
            type="button"
            onClick={() => onNavigate("pipeline")}
            className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs text-slate-200 hover:bg-slate-800"
          >
            View Pipeline Monitor
          </button>
        }
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Panel className="lg:col-span-2" title="Factory Execution Configuration">
          <form onSubmit={handleSubmit} className="space-y-4 text-sm">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-medium text-slate-400">Target Repository</label>
                <input
                  readOnly
                  value="target/click (pallets/click)"
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-slate-200"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-400">Pinned Baseline Commit</label>
                <input
                  readOnly
                  value={pinnedHead}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-slate-300"
                />
              </div>
            </div>

            <div>
              <span className="block text-xs font-medium text-slate-400">Candidate Selection</span>
              <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
                {SUPPORTED_ISSUES.map((c) => {
                  const checked = selectedIssues.includes(c.issue);
                  return (
                    <label
                      key={c.issue}
                      className={`flex cursor-pointer items-start gap-2.5 rounded-lg border p-2.5 text-xs ${
                        checked
                          ? "border-cyan-500/50 bg-cyan-500/10 text-slate-100"
                          : "border-slate-800 bg-slate-950/60 text-slate-400"
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggleIssue(c.issue)}
                        className="mt-0.5 accent-cyan-500"
                      />
                      <span>
                        <strong className="font-mono text-cyan-300">#{c.issue}</strong> — {c.title}
                      </span>
                    </label>
                  );
                })}
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              <div>
                <label className="block text-xs font-medium text-slate-400">Execution Mode</label>
                <select
                  value={executionMode}
                  onChange={(e) => handleModeChange(e.target.value as "offline_fixture" | "replay" | "live")}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
                >
                  <option value="offline_fixture">offline_fixture (Safe Default)</option>
                  <option value="replay">replay (Recorded Live)</option>
                  <option value="live">live (Gemini API)</option>
                </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-400">Provider</label>
                <input
                  readOnly
                  value={providerId}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-slate-300"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-slate-400">Model Identifier</label>
                <input
                  value={modelId}
                  onChange={(e) => setModelId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-slate-100"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-medium text-slate-400">Optional Run Slug</label>
                <input
                  value={runLabel}
                  onChange={(e) => setRunLabel(e.target.value)}
                  placeholder="auto-generated if empty"
                  className="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-slate-100"
                />
              </div>
              <div className="flex flex-col justify-end gap-2 text-xs text-slate-300">
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={includeReview}
                    onChange={(e) => setIncludeReview(e.target.checked)}
                    className="accent-cyan-500"
                  />
                  Include approved review_required candidates with contract
                </label>
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={pauseForApproval}
                    onChange={(e) => setPauseForApproval(e.target.checked)}
                    className="accent-cyan-500"
                  />
                  Pause after specification generation for approval checkpoint
                </label>
              </div>
            </div>

            {executionMode === "live" && (
              <div className="rounded-lg border border-amber-500/40 bg-amber-500/10 p-3 text-xs text-amber-200">
                <label className="flex items-center gap-2 font-medium">
                  <input
                    type="checkbox"
                    checked={allowLive}
                    onChange={(e) => setAllowLive(e.target.checked)}
                    className="accent-amber-500"
                  />
                  Explicitly authorize outbound live Gemini API calls (allow_live=true)
                </label>
                {liveDisabledReason ? <p className="mt-1 text-amber-300/90">{liveDisabledReason}</p> : null}
              </div>
            )}

            {error ? (
              <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 font-mono text-xs text-rose-200">
                {error}
              </div>
            ) : null}
            {successMsg ? (
              <div className="rounded-lg border border-emerald-500/40 bg-emerald-500/10 p-3 font-mono text-xs text-emerald-200">
                {successMsg}
              </div>
            ) : null}

            <div className="flex items-center justify-between pt-2">
              <span className="text-xs text-slate-400">
                Concurrency lock: {runsStatus.is_running ? "BUSY (1 active run)" : "IDLE (ready)"}
              </span>
              <button
                type="submit"
                disabled={submitting || runsStatus.is_running}
                className="rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-40"
              >
                {submitting ? "Starting..." : runsStatus.is_running ? "Run In Progress" : "Launch Factory Run"}
              </button>
            </div>
          </form>
        </Panel>

        <Panel title="Active & Recent Jobs" subtitle="Single-flight runner enforces zero concurrent corruption">
          <div className="space-y-3 text-xs">
            {runsStatus.active_run ? (
              <div className="rounded-lg border border-slate-700 bg-slate-950 p-3">
                <div className="flex items-center justify-between">
                  <span className="font-mono font-semibold text-slate-100">{runsStatus.active_run.run_key}</span>
                  <StatusBadge status={runsStatus.active_run.status} />
                </div>
                <div className="mt-1 text-slate-400">
                  {runsStatus.active_run.provider_id} / {runsStatus.active_run.execution_mode} • issues{" "}
                  {runsStatus.active_run.issue_numbers.map((n) => `#${n}`).join(", ")}
                </div>
                {runsStatus.active_run.error ? (
                  <div className="mt-2 font-mono text-rose-300">{runsStatus.active_run.error}</div>
                ) : null}
              </div>
            ) : (
              <p className="text-slate-400">No UI-launched job executed in this API session yet.</p>
            )}
          </div>
        </Panel>
      </div>
    </div>
  );
}
