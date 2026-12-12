"""Multi-axis task diversity profiling, overlap detection, and diversity ranking."""

from __future__ import annotations

import re

from repoforge.assess.models import DiversityProfile
from repoforge.assess.models import DiversityRelationship
from repoforge.assess.models import EligibilityDecision
from repoforge.assess.models import FeasibilityAssessment
from repoforge.assess.models import RequirementAnalysis
from repoforge.assess.models import SourceImpactAssessment

_WORD_RE = re.compile(r"[a-zA-Z_][a-zA-Z0-9_]{2,}")


def _infer_functional_domain(req: RequirementAnalysis, impact: SourceImpactAssessment) -> str:
    text = f"{req.original_title} {' '.join(req.labels)} {' '.join(impact.affected_modules)}".lower()
    if any(k in text for k in ("color", "ansi", "no_color", "force_color", "terminal", "termui")):
        return "terminal_color_and_output"
    if any(k in text for k in ("help", "epilog", "formatting", "man page", "usage", "range")):
        return "help_and_formatting"
    if any(k in text for k in ("path", "path_type", "file", "dir")):
        return "path_type_validation"
    if any(k in text for k in ("short option", "nargs", "parser", "parsing", "argument", "separator")):
        return "cli_option_and_argument_parsing"
    if any(k in text for k in ("info_dict", "introspect", "context", "param", "async", "type")):
        return "api_introspection_and_types"
    return "general_runtime"


def _infer_api_surface(req: RequirementAnalysis, domain: str) -> str:
    if req.requested_envvars:
        return "environment_variable_config"
    if req.requested_parameters:
        return f"parameter_kwarg:{','.join(sorted(req.requested_parameters)[:2])}"
    if domain == "help_and_formatting":
        return "help_formatter_or_callback"
    if req.requested_apis:
        return f"api_symbol:{req.requested_apis[0]}"
    return "behavioral_api"


def _infer_impl_pattern(req: RequirementAnalysis, impact: SourceImpactAssessment) -> str:
    text = f"{req.original_title}\n{req.original_description}".lower()
    if req.requested_envvars:
        return "envvar_resolution_precedence"
    if any(k in text for k in ("short option", "nargs", "separator", "parser")):
        return "parser_token_handling"
    if any(k in text for k in ("path", "exists", "convert")):
        return "param_type_conversion"
    if any(k in text for k in ("help", "epilog", "formatting", "palette", "man")):
        return "help_rendering_pipeline"
    if impact.affected_symbols:
        return "method_or_class_extension"
    return "general_extension"


def _infer_testing_req(impact: SourceImpactAssessment) -> str:
    tests_joined = " ".join(impact.existing_related_tests).lower()
    if impact.existing_typing_tests:
        return "pytest_and_static_typing"
    if "parser" in tests_joined or "option" in tests_joined:
        return "clirunner_and_parser_unit_tests"
    if "echo" in tests_joined or "termui" in tests_joined:
        return "stream_tty_and_env_monkeypatch"
    if "types" in tests_joined or "path" in tests_joined:
        return "tmp_path_param_type_tests"
    return "clirunner_unit_tests"


def build_diversity_profile(
    req: RequirementAnalysis,
    impact: SourceImpactAssessment,
    feasibility: FeasibilityAssessment,
) -> DiversityProfile:
    """Construct a deterministic 7-axis diversity profile for an assessed candidate."""
    domain = _infer_functional_domain(req, impact)
    api_surface = _infer_api_surface(req, domain)
    pattern = _infer_impl_pattern(req, impact)
    testing_req = _infer_testing_req(impact)

    severities = {r.severity for r in feasibility.compatibility_risks}
    if "high" in severities:
        risk_tier = "high"
    elif "medium" in severities:
        risk_tier = "medium"
    else:
        risk_tier = "low"

    return DiversityProfile(
        candidate_id=req.candidate_id,
        functional_domain=domain,
        affected_modules=list(impact.affected_modules),
        public_api_surface=api_surface,
        implementation_pattern=pattern,
        testing_requirements=testing_req,
        complexity_tier=impact.estimated_scope,
        compatibility_risk_tier=risk_tier,
    )


def analyze_diversity_relationships(
    reqs_by_id: dict[str, RequirementAnalysis],
    profiles_by_id: dict[str, DiversityProfile],
) -> list[DiversityRelationship]:
    """Identify behavioral overlaps vs shared-infrastructure links across candidates."""
    relationships: list[DiversityRelationship] = []
    cids = sorted(profiles_by_id)

    tokens_by_id = {
        cid: {
            tok.lower()
            for tok in _WORD_RE.findall(
                f"{reqs_by_id[cid].original_title} {' '.join(reqs_by_id[cid].requested_apis)}"
            )
            if len(tok) >= 4
        }
        for cid in cids
    }

    for i, cid_a in enumerate(cids):
        pa = profiles_by_id[cid_a]
        mods_a = set(pa.affected_modules)
        for cid_b in cids[i + 1 :]:
            pb = profiles_by_id[cid_b]
            mods_b = set(pb.affected_modules)
            shared_mods = sorted(mods_a & mods_b)
            shared_domain = pa.functional_domain == pb.functional_domain

            toks_a = tokens_by_id[cid_a]
            toks_b = tokens_by_id[cid_b]
            union = toks_a | toks_b
            jaccard = (len(toks_a & toks_b) / len(union)) if union else 0.0

            if shared_domain and (jaccard >= 0.25 or pa.implementation_pattern == pb.implementation_pattern):
                rel_type = "behavioral_overlap"
                sim = round(min(1.0, 0.45 + jaccard), 2)
                note = (
                    f"Candidates operate in the same functional domain '{pa.functional_domain}' "
                    f"and share behavioral pattern '{pa.implementation_pattern}'."
                )
            elif shared_mods:
                rel_type = "shared_infrastructure_only"
                sim = round(0.15 + 0.20 * min(1.0, len(shared_mods) / max(1, len(mods_a | mods_b))), 2)
                note = (
                    f"Shared module(s) {shared_mods} reflect common infrastructure, "
                    f"while domains ('{pa.functional_domain}' vs '{pb.functional_domain}') remain distinct."
                )
            else:
                continue

            relationships.append(
                DiversityRelationship(
                    candidate_a=cid_a,
                    candidate_b=cid_b,
                    relationship_type=rel_type,
                    shared_modules=shared_mods,
                    shared_domain=shared_domain,
                    similarity_score=sim,
                    note=note,
                )
            )

    relationships.sort(key=lambda r: (r.candidate_a, r.candidate_b))
    return relationships


def rank_eligible_for_diversity(
    decisions: list[EligibilityDecision],
    relationships: list[DiversityRelationship],
) -> None:
    """Assign deterministic diversity ranks to already-eligible candidates only."""
    eligible = [d for d in decisions if d.outcome == "eligible"]
    if not eligible:
        return

    overlap_map: dict[str, list[str]] = {}
    for rel in relationships:
        if rel.relationship_type == "behavioral_overlap":
            overlap_map.setdefault(rel.candidate_a, []).append(rel.candidate_b)
            overlap_map.setdefault(rel.candidate_b, []).append(rel.candidate_a)

    for d in decisions:
        d.overlap_candidate_ids = sorted(set(overlap_map.get(d.candidate_id, [])))

    # Greedy deterministic dispersion over domain, pattern, and modules
    remaining = sorted(eligible, key=lambda d: d.candidate_id)
    chosen_domains: set[str] = set()
    chosen_patterns: set[str] = set()
    chosen_modules: set[str] = set()

    rank = 1
    while remaining:
        def dispersion_key(item: EligibilityDecision) -> tuple[int, int, int, str]:
            p = item.diversity_profile
            new_domain = 0 if p.functional_domain not in chosen_domains else 1
            new_pattern = 0 if p.implementation_pattern not in chosen_patterns else 1
            shared_mods = len(set(p.affected_modules) & chosen_modules)
            return (new_domain, new_pattern, shared_mods, item.candidate_id)

        remaining.sort(key=dispersion_key)
        pick = remaining.pop(0)
        pick.diversity_rank = rank
        rank += 1
        chosen_domains.add(pick.diversity_profile.functional_domain)
        chosen_patterns.add(pick.diversity_profile.implementation_pattern)
        chosen_modules.update(pick.diversity_profile.affected_modules)
