from pathlib import Path
import json
from repoforge.generate.engine import prepare_generation_context
from repoforge.generate.models import HumanDesignDecision, build_human_design_decisions_file

HEAD = 'cf19179e8e2fd54c601378cec9e0d21bb12b6fb1'
ROOT = Path('fixtures/milestone6')
ASSESSMENT = Path('artifacts/assessment_v1_1')
SNAPSHOTS = [Path(f'artifacts/{stream}/github_snapshot.json') for stream in ('demand', 'demand_search_open')]
DEMAND = [Path(f'artifacts/{stream}/candidates.json') for stream in ('demand_v2_1', 'demand_search_open')]
TASKS = {
    2683: ('Substitute the command path in help and epilog', [
        'Replace %(prog)s with the current Context.command_path in full help and epilog for root, nested, and renamed invocations.',
        'Preserve unknown placeholders, version placeholders, literal percentages, short help, wrapping, and indentation.',
    ], ['Command.format_help_text', 'Command.format_epilog']),
    1428: ('Reject existing paths with an opt-in Path check', [
        'Path must_not_exist=False preserves the existing default. When enabled, reject existing files, directories, and symlinks, including dangling symlinks.',
        'Accept missing paths under the existing applicable checks. Reject conflicting exists=True configuration and clearly report errors that prevent reliable existence checks.',
    ], ['Path.__init__', 'Path.convert']),
    3788: ('Hide positional arguments from generated help', [
        'Argument hidden=False preserves default help. When enabled, omit the argument help row and generated usage metavar while preserving explicit custom usage.',
        'Preserve parsing and required validation, callback values, error diagnostics, shell completion, and introspection for hidden arguments.',
    ], ['Argument.__init__', 'Argument.get_usage_pieces', 'Command.format_arguments']),
    2992: ('Include rendered usage in command information', [
        'Add a usage field to command and group information dictionaries using get_usage(ctx), preserving the Usage: prefix for root and nested contexts.',
        'Honor custom usage formatting hooks and preserve existing dictionary keys and values.',
    ], ['Command.to_info_dict']),
}
FLAGS = {1428: ('src/click/types.py', 'Path.__init__', 'must_not_exist'), 3788: ('src/click/core.py', 'Argument.__init__', 'hidden')}


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def get_context(number, contract):
    return prepare_generation_context('target/click', expected_head=HEAD,
        candidate_id=f'cand-pallets-click-{number}', repo_index_path=Path('artifacts/repo_index.json'),
        snapshot_paths=SNAPSHOTS, eligible_path=ASSESSMENT / 'eligible_candidates.json',
        novelty_path=ASSESSMENT / 'novelty_assessments.json', feasibility_path=ASSESSMENT / 'feasibility_assessments.json',
        impact_path=ASSESSMENT / 'impact_analysis.json', review_required_path=ASSESSMENT / 'review_required.json',
        include_review_required=True, demand_manifest_paths=DEMAND, human_decisions_path=contract,
        max_chars=200000, max_source_files=24, max_test_files=10, max_prompt_chars=280000, max_request_bytes=360000)


def contract_data(number, requirements):
    guard = 'Keep changes scoped to the approved commands and parameters. Preserve dependencies, existing tests, and the pinned original repository.'
    if number == 1428:
        guard += ' The Path check performs no filesystem writes and provides no race-free overwrite prevention.'
    decisions = []
    for idx, statement in enumerate([*requirements, guard], 1):
        is_guard = idx > len(requirements)
        scope = [statement]
        if idx == 1 and number in FLAGS:
            path, symbol, flag = FLAGS[number]
            scope.append(f'{path}::{symbol} accepts keyword-only {flag}: bool = False.')
        decisions.append(dict(decision_id=f'HD-{idx:03}', clause_id=f'CL-CLICK-{number}-{idx:03}',
            statement=statement, decision_category='scope_guard' if is_guard else 'behavioral', authorized_scope=scope,
            behavioral_dimensions=['scope' if is_guard else 'observable_behavior'],
            required_verification_method='static_check' if is_guard else 'unit_test', specification_revision='1',
            applies_to_requirement_ids=[], applies_to_question_ids=[], applies_to_assumption_topics=[],
            rationale=f'Benchmark decisions for preserved Click issue #{number}.', approved_by='RepoForge AI project owner, explicit Milestone 6 approval'))
    return build_human_design_decisions_file(schema_version='1.2.0', candidate_id=f'cand-pallets-click-{number}',
        baseline_head_sha=HEAD, specification_revision='1',
        decisions=[HumanDesignDecision.model_validate(item) for item in decisions]).model_dump(mode='json')


if __name__ == '__main__':
    for number, (_, requirements, _) in TASKS.items():
        directory = ROOT / str(number)
        directory.mkdir(exist_ok=True)
        contract = directory / 'contract.json'
        if not contract.exists() or 'decision_set_fingerprint' not in json.loads(contract.read_text(encoding='utf-8')):
            write(contract, contract_data(number, requirements))
        _, _, verified, context = get_context(number, contract)
        print(number, verified.decision.outcome, context.has_critical_omissions)
        print([(e.evidence_id, e.file_path, e.symbol_name, e.line_start, e.line_end) for e in context.evidence_items])




def draft_data(number, title, requirements, symbols, context, contract, repo_index):
    evidence = {e.symbol_name: e for e in reversed(context.evidence_items)}
    path = 'src/click/types.py' if number == 1428 else 'src/click/core.py'
    module = next(item for item in repo_index.modules if item.relative_path == path)
    indexed = {item.qualname: item for item in module.symbols}
    excerpts = [item for item in context.evidence_items if item.file_path == path and item.line_start is not None]
    refs = []
    for symbol in symbols:
        fact = indexed[symbol]
        ev = evidence.get(symbol) or min(excerpts, key=lambda item: max(
            item.line_start - fact.end_lineno, fact.lineno - item.line_end, 0))
        refs.append(dict(file_path=path, symbol_name=symbol, line_start=fact.lineno, line_end=fact.end_lineno,
            role='Indexed baseline implementation surface with repository context', evidence_id=ev.evidence_id))
    functional, acceptance, scenarios = [], [], []
    for idx, statement in enumerate(requirements, 1):
        req, ac, hd = f'REQ-{idx:03}', f'AC-{idx:03}', f'HD-{idx:03}'
        ids = [refs[0]['evidence_id']]
        functional.append(dict(req_id=req, title=title, description=statement,
            source_kind='human_approved_decision', human_decision_ids=[hd], source_evidence_ids=ids))
        acceptance.append(dict(ac_id=ac, requirement_ids=[req], criterion=statement,
            verification_type='unit_test', observable_outcome=statement, evidence_ids=ids))
        scenarios.append(dict(scenario_id=f'TS-{idx:03}', title=title, requirement_ids=[req],
            acceptance_criterion_ids=[ac], scenario_kind='feature' if idx == 1 else 'compatibility',
            setup_summary='Exercise the public Click interface in a fresh invocation or context.', expected_behavior=statement))
    guard = contract['decisions'][-1]
    return dict(task_title=title, problem_statement=title + '.', functional_requirements=functional,
        acceptance_criteria=acceptance, relevant_files_and_symbols=refs, test_scenarios=scenarios,
        non_goals=['Changes outside the approved benchmark scope.'],
        approved_constraint_bindings=[dict(constraint_id='CONS-001', category='scope_guard', statement=guard['statement'],
            clause_ids=[guard['clause_id']], verification_method='static_check')],
        constraint_verification_plans=[dict(plan_id='CVP-001', constraint_ids=['CONS-001'], clause_ids=[guard['clause_id']],
            verification_method='static_check', inspection_target='Reference diff and original tracked-file hashes.',
            pass_condition=guard['statement'])], evidence_ids_used=sorted({ref['evidence_id'] for ref in refs}))


def author_drafts(numbers):
    for number in numbers:
        title, requirements, symbols = TASKS[number]
        directory = ROOT / str(number)
        contract = directory / 'contract.json'
        _, _, verified, context = get_context(number, contract)
        write(directory / 'spec_response_v2.json', draft_data(number, title, requirements, symbols, context,
            json.loads(contract.read_text(encoding='utf-8')), verified.repo_index))


def generate_spec_from_fixture(number, response_name='spec_response_v2.json'):
    from repoforge.generate.engine import generate_task_specification
    from repoforge.generate.providers import MockProvider
    from repoforge.generate.reporter import validate_task_package_paths, write_task_package_staged
    from repoforge.intel.engine import verify_post_write_integrity

    directory = ROOT / str(number)
    contract = directory / 'contract.json'
    prepared = get_context(number, contract)
    repo, baseline, _, _ = prepared
    provider = MockProvider(raw_response=(directory / response_name).read_text(encoding='utf-8'),
                            model_id='codex-offline-fixture-v2')
    index = Path('artifacts/repo_index.json')
    eligible = ASSESSMENT / 'eligible_candidates.json'
    novelty = ASSESSMENT / 'novelty_assessments.json'
    feasibility = ASSESSMENT / 'feasibility_assessments.json'
    impact = ASSESSMENT / 'impact_analysis.json'
    review = ASSESSMENT / 'review_required.json'
    result = generate_task_specification(repo, expected_head=HEAD, candidate_id=f'cand-pallets-click-{number}',
        provider=provider, repo_index_path=index, snapshot_paths=SNAPSHOTS, eligible_path=eligible,
        novelty_path=novelty, feasibility_path=feasibility, impact_path=impact, prepared=prepared)
    spec = result.task_spec
    output = Path('artifacts/milestone6/specifications-expanded') / spec.task_id / spec.generation_id
    files = validate_task_package_paths(output, repo_root=repo, workspace_root=Path.cwd(),
        allow_custom_output_dir=False, protected_input_paths=[index, eligible, novelty, feasibility, impact, review,
            *SNAPSHOTS, *DEMAND, contract, directory / response_name])
    write_task_package_staged(result, resolved_files=files)
    verify_post_write_integrity(repo, baseline, expected_head=HEAD)
    print(output, result.validation_report.final_disposition)


