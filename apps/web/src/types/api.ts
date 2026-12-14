export type PageId =
  | "overview"
  | "new-run"
  | "intel"
  | "demand"
  | "assessment"
  | "pipeline"
  | "verification"
  | "benchmarks"
  | "rejected"
  | "safety";

export interface OverviewPayload {
  project: {
    name: string;
    tagline: string;
    core_principle: string;
    target_repository: string;
    target_version: string;
    pinned_baseline: string;
  };
  metrics: {
    verified_benchmarks: number;
    passing_feature_test_cases: number;
    mutants_detected: number;
    mutants_total: number;
    tracked_repository_files: number;
    unchanged_tracked_files: number;
    direct_docker_verified_count: number;
    harbor_runtime_verified_count: number;
    unique_demand_issues: number;
    hardened_review_required_count: number;
    excluded_count: number;
    rejected_regression_count: number;
  };
  integrity: IntegrityPayload;
  benchmarks_preview: Array<{
    issue_number: number;
    task_id: string;
    title: string;
    oracle_passed: number;
    nop_summary: string | null;
    mutants_killed: number;
    mutants_total: number;
    generation_mode: string;
    local_runtime_verified: boolean;
    direct_docker_verified: boolean;
    harbor_runtime_verified: boolean;
    regression_reference_summary: string | null;
  }>;
  live_ai_evidence: LiveAiEvidence;
  runs_summary: Array<{
    run_id: string;
    dir_name: string;
    provider_id: string;
    model_id: string;
    execution_mode: string;
    counts: Record<string, number>;
    integrity_verified: boolean;
  }>;
  repo_intel_summary: Record<string, unknown>;
  provider_readiness: ProviderReadinessSummary;
}

export interface IntegrityPayload {
  repo_path: string;
  repository?: string;
  present: boolean;
  expected_head?: string;
  actual_head?: string;
  head_matched?: boolean;
  is_dirty?: boolean;
  tracked_file_count?: number;
  indexed_file_count?: number;
  hash_mismatches?: string[];
  symlink_count?: number;
  mode_120000_count?: number;
  integrity_verified: boolean;
  protected_targets?: string[];
  safety_note?: string;
  error?: string;
}

export interface ProviderReadinessItem {
  provider_id: string;
  model_id: string;
  execution_mode: string;
  ready: boolean;
  requires_network: boolean;
  credential_env_var: string | null;
  credential_present: boolean;
  blocking_reason: string | null;
}

export interface ProviderReadinessSummary {
  server_gemini_key_configured: boolean;
  server_github_token_configured: boolean;
  providers: ProviderReadinessItem[];
}

export interface LiveAiEvidence {
  live_generations: Array<{
    issue_number: number;
    generation_id: string;
    provider_id: string | null;
    model_id: string | null;
    mode: string | null;
    finish_reason: string | null;
    token_usage: Record<string, number>;
    latency_ms: number | null;
    response_fingerprint: string | null;
    disposition: string | null;
    blocking_reasons?: string[];
    package_path: string;
  }>;
  live_repair_failure: {
    issue_number: number;
    revision_id: string;
    provider_id: string | null;
    model_id: string | null;
    failure_category: string | null;
    attempts: number | null;
    latency_ms: number | null;
    max_output_tokens: number | null;
    error_message: string | null;
    preflight_prompt_chars: number | null;
    preflight_request_bytes: number | null;
    diagnostic_path: string;
  };
}

export interface RepoIntelPayload {
  available: boolean;
  repository: string;
  git_head: string;
  coverage_disclaimer: string;
  summary: {
    tracked_files: number;
    source_modules: number;
    source_lines: number | null;
    indexed_symbols: number;
    internal_imports: number;
    test_files: number;
    pytest_files: number | null;
    typing_files: number | null;
    test_cases: number | null;
    heuristic_mappings: number;
    unmapped_source_modules: string[];
    parse_errors: number;
    warnings: number;
  };
  dependencies: Array<Record<string, unknown>>;
  extension_breakdown: Record<string, number>;
  mapping_method_breakdown: Record<string, number>;
  modules: Array<{
    module_name: string;
    relative_path: string;
    line_count: number | null;
    symbol_count: number;
    imports: string[];
    symbols: Array<{
      name: string;
      qualname: string;
      kind: string;
      lineno: number;
      end_lineno: number;
    }>;
  }>;
  test_mappings: Array<{
    source_module: string;
    test_file: string;
    mapping_method: string;
    supporting_evidence: string[];
    confidence: number;
  }>;
}

export interface DemandCandidateItem {
  candidate_id: string;
  issue_number: number;
  url: string;
  title: string;
  state: string;
  labels: string[];
  category: string;
  confidence: number | null;
  classification_evidence: string[];
  disposition: string;
  disposition_reason: string | null;
  demand_score: number;
  score_breakdown: Record<string, unknown>;
  module_hints: string[];
  is_duplicate: boolean;
  source_feed: string;
}

export interface DemandPayload {
  source_summaries: Array<{
    source: string;
    manifest_kind: string;
    path: string;
    count: number;
    classifier_version: string | null;
    snapshot_fingerprint: string | null;
  }>;
  total_unique_issues: number;
  disposition_counts: Record<string, number>;
  category_counts: Record<string, number>;
  candidates: DemandCandidateItem[];
}

export interface AssessmentDecision {
  candidate_id: string;
  issue_number: number;
  url: string;
  original_title: string;
  outcome: string;
  bucket: string;
  novelty_status: string;
  feasibility_status: string;
  feature_scope: string;
  decision_reasons: string[];
  compatibility_risks: string[];
  relevant_tests: string[];
  uncertainties: string[];
  diversity_profile?: {
    functional_domain?: string;
    complexity_tier?: string;
    compatibility_risk_tier?: string;
  };
}

export interface AssessmentDataset {
  path: string;
  counts: {
    eligible: number;
    review_required: number;
    excluded: number;
    total: number;
  };
  decisions: AssessmentDecision[];
}

export interface AssessmentPayload {
  hardened_v1_1: AssessmentDataset;
  baseline_v1_0: AssessmentDataset;
}

export interface VerifiedBenchmark {
  issue_number: number;
  task_id: string;
  title: string;
  generation_id: string | null;
  generation_mode: string;
  live_spec_reference?: string | null;
  baseline_head_sha: string | null;
  local_runtime_verified: boolean;
  direct_docker_verified: boolean;
  harbor_runtime_verified: boolean;
  gates: Record<string, boolean>;
  nop: {
    status: string | null;
    exit_code: number | null;
    counts: Record<string, number>;
    summary: string | null;
    cases: Array<{ node: string; outcome: string; detail: string }>;
  };
  oracle: {
    status: string | null;
    exit_code: number | null;
    counts: Record<string, number>;
    summary: string | null;
    cases: Array<{ node: string; outcome: string; detail: string }>;
  };
  regression: {
    baseline_summary: string | null;
    baseline_counts: Record<string, number>;
    reference_summary: string | null;
    reference_counts: Record<string, number>;
    new_failures: unknown[];
  };
  mutations: Array<{
    mutation_id: string;
    expected_test: string | null;
    killed: boolean;
    mutation_patch_sha256: string | null;
    counts: Record<string, number>;
    pytest_summary: string | null;
  }>;
  mutants_total: number;
  mutants_killed: number;
  implementation_constraints: Record<string, unknown>;
  integrity: {
    head_unchanged: boolean;
    status_unchanged: boolean;
    tracked_file_count: number;
  };
  docker: {
    disposition: string | null;
    harbor_runtime_verified: boolean;
    image_tag: string | null;
    nop_verdict: string | null;
    nop_summary: string | null;
    oracle_verdict: string | null;
    oracle_summary: string | null;
    oracle_crlf_normalized_files: Record<string, string>;
    report_path: string;
  };
  artifacts: {
    verification_path: string;
    specification_dir: string;
    test_manifest_path: string;
    harbor_dir: string;
    harbor_exists: boolean;
    reference_patch_sha256: string | null;
    test_patch_sha256: string | null;
  };
  test_function_count: number | null;
  specification_summary: {
    requirements_count: number;
    acceptance_criteria_count: number;
    test_scenarios_count: number;
    validation_disposition: string | null;
  };
}

export interface RejectedPayload {
  runtime_regression_rejections: Array<{
    issue_number: number;
    task_id: string;
    title: string;
    rejection_stage: string;
    gates: Record<string, boolean>;
    nop_summary: string | null;
    oracle_summary: string | null;
    regression_baseline_summary: string | null;
    regression_reference_summary: string | null;
    new_failures: unknown[];
    failing_cases: Array<{ node: string; outcome: string; detail: string }>;
    root_cause: string;
    evidence_paths: string[];
    retry_verified_same_failure: boolean;
  }>;
  demand_and_assessment_exclusions: Array<{
    issue_number: number;
    candidate_id: string;
    title: string;
    url: string | null;
    category: string | null;
    demand_disposition?: string | null;
    assessment_outcome: string;
    reasons: string[];
    evidence_paths: string[];
  }>;
  historical_gate_rejections: Array<{
    task_id: string;
    generation_id: string;
    disposition: string;
    reasons: string[];
    errors: string[];
    evidence_path: string;
  }>;
}

export interface FactoryTaskRecord {
  candidate_id: string;
  issue_number: number;
  url: string;
  title: string;
  state: string;
  approval_status: string;
  generation_id: string | null;
  generation_disposition: string | null;
  test_function_count: number | null;
  harbor_package_sha256: string | null;
  rejection_reasons: string[];
  blockers: string[];
  stages: Record<
    string,
    {
      stage_name: string;
      status: string;
      detail: string;
      artifact_paths: string[];
      metrics: Record<string, unknown>;
    }
  >;
}

export interface FactoryRunItem {
  run_id: string;
  dir_name: string;
  output_dir: string;
  provider_id: string;
  model_id: string;
  execution_mode: string;
  baseline_commit: string;
  integrity_verified: boolean;
  counts: Record<string, number>;
  tasks: FactoryTaskRecord[];
  remaining_blockers: string[];
  factory_report_md?: string | null;
}

export interface ActiveRunJob {
  run_key: string;
  status: "running" | "completed" | "failed" | "rejected";
  started_at: number;
  finished_at: number | null;
  output_dir: string;
  provider_id: string;
  model_id: string;
  execution_mode: string;
  issue_numbers: number[];
  error: string | null;
  summary: Record<string, unknown> | null;
}

export interface RunsStatusPayload {
  is_running: boolean;
  active_run: ActiveRunJob | null;
  recent_jobs: ActiveRunJob[];
  persisted_runs: FactoryRunItem[];
}
