import type { ReactNode } from "react";

export function SectionHeader({
  title,
  subtitle,
  right,
}: {
  title: string;
  subtitle?: string;
  right?: ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-col gap-2 border-b border-slate-800 pb-4 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <h2 className="text-xl font-semibold tracking-tight text-slate-100">{title}</h2>
        {subtitle ? <p className="mt-0.5 text-sm text-slate-400">{subtitle}</p> : null}
      </div>
      {right ? <div className="flex items-center gap-2">{right}</div> : null}
    </div>
  );
}

export function Panel({
  title,
  subtitle,
  children,
  className = "",
  right,
}: {
  title?: string;
  subtitle?: string;
  children: ReactNode;
  className?: string;
  right?: ReactNode;
}) {
  return (
    <section
      className={`rounded-xl border border-slate-800/90 bg-slate-900/75 p-4 shadow-sm backdrop-blur ${className}`}
    >
      {(title || right) && (
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            {title && <h3 className="text-sm font-semibold text-slate-200">{title}</h3>}
            {subtitle && <p className="text-xs text-slate-400">{subtitle}</p>}
          </div>
          {right}
        </div>
      )}
      {children}
    </section>
  );
}

export function StatCard({
  label,
  value,
  hint,
  tone = "cyan",
}: {
  label: string;
  value: string | number;
  hint?: string;
  tone?: "cyan" | "emerald" | "amber" | "rose" | "slate";
}) {
  const accent = {
    cyan: "text-cyan-400",
    emerald: "text-emerald-400",
    amber: "text-amber-400",
    rose: "text-rose-400",
    slate: "text-slate-200",
  }[tone];

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-4">
      <div className="text-xs font-medium uppercase tracking-wider text-slate-400">{label}</div>
      <div className={`mt-1.5 font-mono text-2xl font-bold ${accent}`}>{value}</div>
      {hint ? <div className="mt-1 text-xs text-slate-400">{hint}</div> : null}
    </div>
  );
}

export function StatusBadge({ status }: { status: string }) {
  const s = status.toLowerCase();
  let cls = "border-slate-700 bg-slate-800 text-slate-300";
  if (
    ["passed", "packaged", "eligible", "accepted", "true", "verified", "direct_docker_verified", "completed", "approved_for_test_generation", "novel", "feasible"].includes(
      s,
    )
  ) {
    cls = "border-emerald-500/30 bg-emerald-500/10 text-emerald-300";
  } else if (["review_required", "awaiting_approval", "conditional", "pending", "running"].includes(s)) {
    cls = "border-amber-500/30 bg-amber-500/10 text-amber-300";
  } else if (["failed", "rejected", "excluded", "blocked", "false", "transport_error"].includes(s)) {
    cls = "border-rose-500/30 bg-rose-500/10 text-rose-300";
  }
  return (
    <span className={`inline-flex items-center rounded-md border px-2 py-0.5 font-mono text-xs font-medium ${cls}`}>
      {status}
    </span>
  );
}

export function VerificationBadges({
  generationMode,
  localVerified,
  dockerVerified,
  harborVerified,
}: {
  generationMode: string;
  localVerified: boolean;
  dockerVerified: boolean;
  harborVerified: boolean;
}) {
  return (
    <div className="flex flex-wrap gap-1.5">
      <span
        className={`rounded border px-1.5 py-0.5 font-mono text-[11px] ${
          generationMode === "live"
            ? "border-indigo-500/40 bg-indigo-500/10 text-indigo-300"
            : "border-slate-700 bg-slate-800/80 text-slate-300"
        }`}
      >
        {generationMode === "live" ? "Live AI Gen" : "Offline Fixture Gen"}
      </span>
      <span
        className={`rounded border px-1.5 py-0.5 font-mono text-[11px] ${
          localVerified
            ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
            : "border-slate-700 bg-slate-800 text-slate-400"
        }`}
      >
        Local Runtime: {localVerified ? "PASS" : "NO"}
      </span>
      <span
        className={`rounded border px-1.5 py-0.5 font-mono text-[11px] ${
          dockerVerified
            ? "border-cyan-500/30 bg-cyan-500/10 text-cyan-300"
            : "border-slate-700 bg-slate-800 text-slate-400"
        }`}
      >
        Direct Docker: {dockerVerified ? "PASS" : "NO"}
      </span>
      <span className="rounded border border-amber-500/30 bg-amber-500/10 px-1.5 py-0.5 font-mono text-[11px] text-amber-300">
        Harbor Official: {harborVerified ? "VERIFIED" : "Not Run"}
      </span>
    </div>
  );
}
