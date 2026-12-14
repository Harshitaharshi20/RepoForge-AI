import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  Award,
  CheckCircle2,
  Cpu,
  Database,
  LayoutDashboard,
  PlayCircle,
  Search,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { api } from "./api/client";
import { SpecModal } from "./components/SpecModal";
import { StatusBadge } from "./components/UiBits";
import type {
  AssessmentPayload,
  DemandPayload,
  OverviewPayload,
  PageId,
  RejectedPayload,
  RepoIntelPayload,
  RunsStatusPayload,
  VerifiedBenchmark,
} from "./types/api";
import { AssessmentView } from "./views/AssessmentView";
import { BenchmarksView } from "./views/BenchmarksView";
import { DemandView } from "./views/DemandView";
import { NewRunView } from "./views/NewRunView";
import { OverviewView } from "./views/OverviewView";
import { PipelineView } from "./views/PipelineView";
import { RejectedView } from "./views/RejectedView";
import { RepoIntelView } from "./views/RepoIntelView";
import { SafetyView } from "./views/SafetyView";
import { VerificationView } from "./views/VerificationView";

const NAV_ITEMS: Array<{ id: PageId; label: string; icon: typeof LayoutDashboard }> = [
  { id: "overview", label: "Overview", icon: LayoutDashboard },
  { id: "new-run", label: "New Factory Run", icon: PlayCircle },
  { id: "intel", label: "Repository Intelligence", icon: Cpu },
  { id: "demand", label: "Demand Explorer", icon: Search },
  { id: "assessment", label: "Candidate Assessment", icon: Database },
  { id: "pipeline", label: "Pipeline Monitor", icon: Activity },
  { id: "verification", label: "Verification Center", icon: CheckCircle2 },
  { id: "benchmarks", label: "Benchmark Library", icon: Award },
  { id: "rejected", label: "Rejected Challenges", icon: ShieldAlert },
  { id: "safety", label: "Code Safety", icon: ShieldCheck },
];

export default function App() {
  const [page, setPage] = useState<PageId>("overview");
  const [overview, setOverview] = useState<OverviewPayload | null>(null);
  const [intel, setIntel] = useState<RepoIntelPayload | null>(null);
  const [demand, setDemand] = useState<DemandPayload | null>(null);
  const [assessment, setAssessment] = useState<AssessmentPayload | null>(null);
  const [benchmarks, setBenchmarks] = useState<VerifiedBenchmark[]>([]);
  const [rejected, setRejected] = useState<RejectedPayload | null>(null);
  const [runsStatus, setRunsStatus] = useState<RunsStatusPayload | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [specData, setSpecData] = useState<{
    package_dir: string;
    specification: Record<string, unknown>;
    validation: Record<string, unknown>;
    metadata: Record<string, unknown>;
    instruction_md: string | null;
  } | null>(null);
  const [specLoading, setSpecLoading] = useState(false);
  const [specError, setSpecError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    try {
      const [ov, it, dm, asmt, bm, rej, runs] = await Promise.all([
        api.overview(),
        api.intel(),
        api.demand(),
        api.assessment(),
        api.benchmarks(),
        api.rejected(),
        api.runs(),
      ]);
      setOverview(ov);
      setIntel(it);
      setDemand(dm);
      setAssessment(asmt);
      setBenchmarks(bm.benchmarks);
      setRejected(rej);
      setRunsStatus(runs);
      setLoadError(null);
    } catch (err) {
      setLoadError(err instanceof Error ? err.message : "Failed to contact RepoForge API");
    }
  }, []);

  const refreshRunsAndSafety = useCallback(async () => {
    try {
      const [ov, runs] = await Promise.all([api.overview(), api.runs()]);
      setOverview(ov);
      setRunsStatus(runs);
    } catch {
      // swallow background poll errors softly
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  // Poll while a factory job is executing
  useEffect(() => {
    if (!runsStatus?.is_running) return;
    const id = window.setInterval(() => {
      void refreshRunsAndSafety();
    }, 2500);
    return () => window.clearInterval(id);
  }, [runsStatus?.is_running, refreshRunsAndSafety]);

  const inspectSpec = async (genId: string) => {
    setSpecLoading(true);
    setSpecError(null);
    setSpecData(null);
    try {
      const data = await api.specification(genId);
      setSpecData(data);
    } catch (err) {
      setSpecError(err instanceof Error ? err.message : "Failed to load specification");
    } finally {
      setSpecLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen bg-slate-950 text-slate-100">
      <aside className="hidden w-64 shrink-0 border-r border-slate-800/90 bg-slate-950/90 lg:flex lg:flex-col">
        <div className="border-b border-slate-800 px-5 py-4">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-cyan-500 font-mono text-sm font-black text-slate-950">
              RF
            </div>
            <div>
              <div className="text-sm font-bold tracking-tight text-slate-100">RepoForge AI</div>
              <div className="font-mono text-[10px] text-slate-400">Coding Task Factory</div>
            </div>
          </div>
        </div>

        <nav className="flex-1 space-y-1 p-3" aria-label="Dashboard Navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = page === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setPage(item.id)}
                className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-xs font-medium transition ${
                  active
                    ? "bg-cyan-500/15 text-cyan-300 ring-1 ring-cyan-500/30"
                    : "text-slate-400 hover:bg-slate-900 hover:text-slate-200"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>

        <div className="border-t border-slate-800 p-4 text-[11px] text-slate-400">
          <div className="font-medium text-slate-300">AI proposes. RepoForge verifies.</div>
          <div className="mt-0.5">Developers remain in control.</div>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 bg-slate-950/90 px-4 py-3 backdrop-blur sm:px-6">
          <div className="flex flex-wrap items-center gap-2">
            <select
              aria-label="Mobile Page Selector"
              value={page}
              onChange={(e) => setPage(e.target.value as PageId)}
              className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100 lg:hidden"
            >
              {NAV_ITEMS.map((it) => (
                <option key={it.id} value={it.id}>
                  {it.label}
                </option>
              ))}
            </select>
            <span className="font-mono text-xs text-slate-300">
              target/click @ <span className="text-cyan-300">cf19179e8e2f</span>
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            {overview ? (
              <StatusBadge
                status={
                  overview.integrity.integrity_verified
                    ? `integrity verified (${overview.metrics.unchanged_tracked_files}/${overview.metrics.tracked_repository_files})`
                    : "integrity mismatch"
                }
              />
            ) : null}
            {runsStatus?.is_running ? <StatusBadge status="running" /> : <StatusBadge status="idle" />}
          </div>
        </header>

        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6">
          {loadError ? (
            <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 p-4 font-mono text-xs text-rose-200">
              API Error: {loadError}
            </div>
          ) : !overview || !intel || !demand || !assessment || !rejected || !runsStatus ? (
            <div className="py-12 text-center font-mono text-xs text-slate-400">
              Loading verified artifacts from RepoForge backend...
            </div>
          ) : (
            <>
              {page === "overview" && (
                <OverviewView data={overview} onNavigate={setPage} onInspectSpec={(id) => void inspectSpec(id)} />
              )}
              {page === "new-run" && (
                <NewRunView
                  runsStatus={runsStatus}
                  readiness={overview.provider_readiness}
                  pinnedHead={overview.project.pinned_baseline}
                  onStarted={refreshRunsAndSafety}
                  onNavigate={setPage}
                />
              )}
              {page === "intel" && <RepoIntelView data={intel} />}
              {page === "demand" && <DemandView data={demand} />}
              {page === "assessment" && <AssessmentView data={assessment} />}
              {page === "pipeline" && (
                <PipelineView
                  runsStatus={runsStatus}
                  onRefresh={refreshRunsAndSafety}
                  onInspectSpec={(id) => void inspectSpec(id)}
                />
              )}
              {page === "verification" && <VerificationView benchmarks={benchmarks} />}
              {page === "benchmarks" && (
                <BenchmarksView benchmarks={benchmarks} onInspectSpec={(id) => void inspectSpec(id)} />
              )}
              {page === "rejected" && <RejectedView data={rejected} />}
              {page === "safety" && (
                <SafetyView
                  integrity={overview.integrity}
                  readiness={overview.provider_readiness}
                  liveAi={overview.live_ai_evidence}
                  onRefresh={refreshRunsAndSafety}
                />
              )}
            </>
          )}
        </main>
      </div>

      <SpecModal
        specData={specData}
        loading={specLoading}
        error={specError}
        onClose={() => {
          setSpecData(null);
          setSpecError(null);
        }}
      />
    </div>
  );
}
