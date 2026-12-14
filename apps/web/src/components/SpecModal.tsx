import { StatusBadge } from "./UiBits";

export function SpecModal({
  specData,
  loading,
  error,
  onClose,
}: {
  specData: {
    package_dir: string;
    specification: Record<string, unknown>;
    validation: Record<string, unknown>;
    metadata: Record<string, unknown>;
    instruction_md: string | null;
  } | null;
  loading: boolean;
  error: string | null;
  onClose: () => void;
}) {
  if (!specData && !loading && !error) return null;
  const spec = specData?.specification;
  const val = specData?.validation;
  const meta = specData?.metadata;

  return (
    <div
      role="dialog"
      aria-modal="true"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/80 p-4 backdrop-blur-sm"
    >
      <div className="flex max-h-[88vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-700 bg-slate-900 shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-3.5">
          <div>
            <h3 className="text-sm font-semibold text-slate-100">
              {spec ? String(spec.task_title ?? spec.task_id) : "Specification Package"}
            </h3>
            {specData ? <p className="font-mono text-xs text-slate-400">{specData.package_dir}</p> : null}
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-700 px-3 py-1 text-xs text-slate-200 hover:bg-slate-800"
          >
            Close
          </button>
        </div>

        <div className="overflow-y-auto p-5 text-xs">
          {loading ? <p className="text-slate-300">Loading specification package...</p> : null}
          {error ? <p className="font-mono text-rose-300">{error}</p> : null}
          {spec && val && meta ? (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge status={String(val.final_disposition ?? spec.generation_status)} />
                <span className="font-mono text-slate-300">
                  gen={String(spec.generation_id)} • provider={String(meta.provider_id)} ({String(meta.model_id)})
                </span>
                <span className="font-mono text-slate-400">
                  runtime_verified={String(spec.runtime_verified)}
                </span>
              </div>

              {Array.isArray(val.blocking_reasons) && val.blocking_reasons.length > 0 ? (
                <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-3">
                  <div className="font-semibold text-amber-200">Gate Reasons</div>
                  <ul className="mt-1 list-disc space-y-0.5 pl-4 font-mono text-[11px] text-amber-100">
                    {(val.blocking_reasons as string[]).map((r, i) => (
                      <li key={i}>{r}</li>
                    ))}
                  </ul>
                </div>
              ) : null}

              <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                <div className="font-semibold text-slate-200">Problem Statement</div>
                <p className="mt-1 text-slate-300">{String(spec.problem_statement ?? "")}</p>
              </div>

              <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                <div className="font-semibold text-slate-200">Functional Requirements</div>
                <ul className="mt-2 space-y-1.5">
                  {((spec.functional_requirements as Array<Record<string, unknown>>) ?? []).map((req) => (
                    <li key={String(req.req_id)} className="rounded border border-slate-800/80 bg-slate-900/70 p-2">
                      <span className="font-mono font-semibold text-cyan-300">{String(req.req_id)}</span>{" "}
                      <span className="font-medium text-slate-100">{String(req.title)}</span>
                      <p className="mt-0.5 text-slate-400">{String(req.description)}</p>
                    </li>
                  ))}
                </ul>
              </div>

              {specData.instruction_md ? (
                <div className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                  <div className="mb-1.5 font-semibold text-slate-200">Generated instruction.md</div>
                  <pre className="max-h-60 overflow-auto whitespace-pre-wrap font-mono text-[11px] text-slate-300">
                    {specData.instruction_md}
                  </pre>
                </div>
              ) : null}
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}
