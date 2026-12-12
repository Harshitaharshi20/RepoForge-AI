"""Behavioral requirement extraction and structural evidence-based novelty assessment."""

from __future__ import annotations

import re

from repoforge.assess.baseline_reader import AstSymbolFact
from repoforge.assess.baseline_reader import BaselineFacts
from repoforge.assess.models import BehaviorNoveltyResult
from repoforge.assess.models import NoveltyAssessment
from repoforge.assess.models import NoveltyEvidence
from repoforge.assess.models import NoveltyStatus
from repoforge.assess.models import RequirementAnalysis
from repoforge.assess.models import RequirementBehavior
from repoforge.assess.provenance import VerifiedCandidateBundle
from repoforge.intel.models import RepoIndex

_FENCED_CODE_RE = re.compile(r"```.*?```", re.S)
_PERCENT_PLACEHOLDER_RE = re.compile(
    r"%\(([A-Za-z_][A-Za-z0-9_]*)\)[#0\- +]*[\d.*]*[diouxXeEfFgGcrsa]"
)
_BACKTICK_RE = re.compile(r"`([^`\n]{2,90})`")
_CLI_FLAG_RE = re.compile(r"(?<![A-Za-z0-9_.-])(--[a-z][a-z0-9-]{1,35})")
_KWARG_ASSIGN_RE = re.compile(r"\b([a-z_][a-z0-9_]{2,35})\s*=\s*([-A-Za-z0-9_.]+)")
_HYPHEN_KWARG_RE = re.compile(r"\b([a-z][a-z0-9]*-[a-z0-9-]{2,35})\s*=\s*([-A-Za-z0-9_.]+)")
_ENVVAR_TOKEN_RE = re.compile(r"\b([A-Z][A-Z0-9_]{2,35})\b")
_ENV_CONTEXT_RE = re.compile(r"\b(env|envvar|environment|environ|variable)\b", re.I)
_IDENT_TOKEN_RE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_.]{2,55})\b")
_GENERIC_REQUEST_RE = re.compile(
    r"`?([A-Za-z_][A-Za-z0-9_.]*)`?\s+should\s+be\s+generic\s+on\s+`?([a-z_][a-z0-9_]*)`?",
    re.I,
)
_WORD_RE = re.compile(r"[a-zA-Z_][a-zA-Z0-9_]{2,}")

_FILENAME_SUFFIXES = (
    ".py",
    ".pyi",
    ".toml",
    ".yaml",
    ".yml",
    ".json",
    ".md",
    ".rst",
    ".txt",
    ".sh",
    ".cfg",
    ".ini",
    ".bat",
    ".ps1",
    ".exe",
)

_STOP_ENVVARS = frozenset(
    {
        "ANSI",
        "API",
        "ASCII",
        "CLI",
        "CI",
        "CPU",
        "HTML",
        "HTTP",
        "HTTPS",
        "ID",
        "IO",
        "JSON",
        "MRE",
        "OS",
        "PEP",
        "POSIX",
        "PR",
        "RGB",
        "TTY",
        "UI",
        "UNIX",
        "URL",
        "UTF",
        "WIN",
        "WIP",
        "WSL",
        "WSL2",
    }
)
_STOP_PARAMS = frozenset(
    {"type", "default", "name", "value", "cls", "self", "args", "kwargs", "true", "false", "none"}
)
# Lowercase-only unqualified prose words that must not masquerade as API names.
# Qualified names (e.g. 'click.Path') and PascalCase names (e.g. 'Path', 'Command')
# are NOT discarded by this filter.
_STOP_LOWER_API_WORDS = frozenset(
    {
        "main",
        "edit",
        "name",
        "type",
        "path",
        "test",
        "cli",
        "app",
        "file",
        "str",
        "int",
        "bool",
        "dict",
        "list",
        "command",
        "option",
        "options",
        "argument",
        "arguments",
        "parameter",
        "parameters",
        "param",
        "help",
        "epilog",
        "usage",
        "color",
        "colors",
        "width",
        "range",
        "default",
        "value",
        "values",
        "string",
        "format",
        "check",
        "print",
        "write",
        "read",
        "show",
        "hide",
        "none",
        "true",
        "false",
        "python",
    }
)
_STOP_DOMAIN_WORDS = frozenset(
    {
        "add",
        "allow",
        "already",
        "also",
        "could",
        "currently",
        "default",
        "does",
        "dont",
        "doesn",
        "each",
        "example",
        "feature",
        "from",
        "have",
        "into",
        "issue",
        "like",
        "make",
        "more",
        "must",
        "need",
        "only",
        "parameter",
        "please",
        "possibly",
        "provide",
        "request",
        "should",
        "some",
        "support",
        "supported",
        "than",
        "that",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "this",
        "used",
        "using",
        "want",
        "when",
        "where",
        "which",
        "while",
        "with",
        "without",
        "would",
    }
)
_SUGGESTION_HEADINGS = ("design suggestion", "potential solution", "workaround")
_SUGGESTION_CUES = re.compile(
    r"^\s*(?:perhaps|maybe|probably|optionally|potentially|imo)\b", re.I
)
_CONSTRAINT_CUES = re.compile(
    r"\b(default should|continue to|must not|backward|must remain|without breaking|cannot|only when)\b",
    re.I,
)
_AMBIGUOUS_CUES = re.compile(
    r"\b(etc\.?|not sure|maybe i'm misreading|maybe|wip|unclear|tbd|whatever|or similar|something like)\b",
    re.I,
)
_DESIGN_CHOICE_PATTERNS = (
    re.compile(r"\b([a-z][a-z0-9_]*)\s+or\s+([a-z][a-z0-9_]*)\b(?:\s+(?:parameter|option|flag|argument|api|hook|method))?", re.I),
    re.compile(r"`([A-Za-z_][A-Za-z0-9_]*)`\s*/\s*`([A-Za-z_][A-Za-z0-9_]*)`"),
    re.compile(r"\b(?:either|whether)\b[^.!?\n]{3,90}\bor\b", re.I),
    re.compile(r"\b(?:replace|rename)\s+`?([A-Za-z_][A-Za-z0-9_]*)`?\s+(?:with|to)\b", re.I),
    re.compile(r"\b(?:or\s+similar|something\s+like)\b", re.I),
)
_HEADING_RE = re.compile(r"^#{1,6}\s+(.+)$")
_EXAMPLE_CODE_CUE_RE = re.compile(r"\b(?:def |class |if __name__|import |from )\b")
_PLACEHOLDER_STRIP_RE = re.compile(r"%\([A-Za-z_][A-Za-z0-9_]*\)[#0\- +]*[\d.*]*[diouxXeEfFgGcrsa]")


def _clean_identifier(raw: str) -> str:
    stripped = raw.strip().lstrip("@").strip()
    if "(" in stripped:
        stripped = stripped.split("(", 1)[0].strip()
    return stripped


def _is_valid_api_token(tok: str) -> bool:
    """Distinguish real Python/dotted/PascalCase identifiers from filenames or ordinary prose."""
    if not tok or tok.startswith(("-", "%", "/")) or " " in tok:
        return False
    low = tok.lower()
    if low.endswith(_FILENAME_SUFFIXES):
        return False
    if "." in tok:
        parts = [p for p in tok.split(".") if p]
        if not parts or any(not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", p) for p in parts):
            return False
        # Qualified name like click.Path or pkg.Foo.bar is preserved even if leaf looks common.
        return len(parts) >= 2 and not all(p.islower() and p in _STOP_LOWER_API_WORDS for p in parts)
    if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", tok):
        return False
    if tok.isupper() and "_" in tok:
        return False
    if tok.islower() and low in _STOP_LOWER_API_WORDS:
        return False
    # Single PascalCase or snake_case identifier with underscore or mixed case
    return tok[0].isupper() or "_" in tok


def _extract_dict_keys_from_prose(text: str) -> list[str]:
    """Identify explicitly quoted/backticked dictionary key names when prose discusses dict/json payloads."""
    if not re.search(r"\b(?:dict|dictionary|[a-z0-9_]*_dict|json\s+keys?|dict\s+keys?)\b", text, re.I):
        return []
    keys: list[str] = []
    seen: set[str] = set()
    for match in re.finditer(
        r"(?:include|add|missing|contain|return|key|field)\w*\s+(?:`['\"]?([a-z_][a-z0-9_]*)['\"]?`|['\"]([a-z_][a-z0-9_]*)['\"])",
        text,
        re.I,
    ):
        cand = next((g for g in match.groups() if g), "")
        if cand and cand.lower() not in {"none", "true", "false"}:
            if cand not in seen:
                seen.add(cand)
                keys.append(cand)
    return keys


def _stem_token(tok: str) -> str:
    low = tok.lower()
    for suffix in ("izing", "ising", "ation", "ments", "ed", "ing", "es", "s"):
        if len(low) > len(suffix) + 3 and low.endswith(suffix):
            return low[: -len(suffix)]
    return low


def extract_requirement_analysis(
    bundle: VerifiedCandidateBundle,
    *,
    repo_packages: list[str] | None = None,
) -> RequirementAnalysis:
    """Extract structured behavioral requirements while separating examples and ambiguities."""
    title = bundle.title.strip()
    body = bundle.description.strip()

    # Extract formatting placeholders before stripping or scanning identifiers.
    full_text = f"{title}\n{body}".strip()
    requested_placeholders: list[str] = []
    seen_placeholders: set[str] = set()
    for ph in _PERCENT_PLACEHOLDER_RE.findall(full_text):
        rendered = f"%({ph})s"
        if rendered not in seen_placeholders:
            seen_placeholders.add(rendered)
            requested_placeholders.append(rendered)

    fenced_blocks = _FENCED_CODE_RE.findall(body)
    prose_body = _FENCED_CODE_RE.sub("\n", body)
    prose_sanitized = _PLACEHOLDER_STRIP_RE.sub(" ", f"{title}\n{prose_body}").strip()
    packages = {p.lower() for p in (repo_packages or []) if p}

    requested_apis: list[str] = []
    seen_apis: set[str] = set()
    requested_params: list[str] = []
    seen_params: set[str] = set()
    example_params: list[str] = []
    seen_ex_params: set[str] = set()
    requested_flags: list[str] = []
    seen_flags: set[str] = set()
    requested_envvars: list[str] = []
    seen_envs: set[str] = set()
    unresolved_design_choices: list[str] = []

    # 1. APIs from inline backticks (prose only, plus explicit decorators)
    for snippet in _BACKTICK_RE.findall(prose_sanitized):
        if snippet.startswith("--"):
            continue
        cleaned = _clean_identifier(snippet)
        if _is_valid_api_token(cleaned) and cleaned not in seen_apis:
            seen_apis.add(cleaned)
            requested_apis.append(cleaned)
        for p_name, _ in _KWARG_ASSIGN_RE.findall(snippet):
            if p_name not in _STOP_PARAMS and p_name not in seen_params and len(p_name) >= 3:
                seen_params.add(p_name)
                requested_params.append(p_name)

    # 2. Qualified dotted APIs and PascalCase class tokens in prose
    for tok in _IDENT_TOKEN_RE.findall(prose_sanitized):
        if "." in tok:
            low_head = tok.split(".", 1)[0].lower()
            if (
                not tok.lower().endswith(_FILENAME_SUFFIXES)
                and (low_head in packages or low_head == bundle.repo.lower())
                and _is_valid_api_token(tok)
                and tok not in seen_apis
            ):
                seen_apis.add(tok)
                requested_apis.append(tok)
        elif re.match(r"^[A-Z][a-z]+[A-Z][A-Za-z0-9]*$", tok):
            # True multi-word PascalCase identifier (e.g., IntRange, ChoiceOption)
            if tok not in seen_apis:
                seen_apis.add(tok)
                requested_apis.append(tok)

    # 3. Inline prose kwargs & hyphenated flag/param suggestions
    for p_name, _ in _KWARG_ASSIGN_RE.findall(prose_sanitized):
        if p_name not in _STOP_PARAMS and p_name not in seen_params and len(p_name) >= 3:
            seen_params.add(p_name)
            requested_params.append(p_name)
    for hy_name, _ in _HYPHEN_KWARG_RE.findall(prose_sanitized):
        unresolved_design_choices.append(
            f"Proposed syntax '{hy_name}=...' uses hyphens and is not a valid Python keyword argument without naming/flag normalization."
        )

    # 4. Separate example-block parameters from directly requested parameters
    for block in fenced_blocks:
        block_clean = _PLACEHOLDER_STRIP_RE.sub(" ", block)
        is_example_script = bool(_EXAMPLE_CODE_CUE_RE.search(block_clean)) or len(block_clean.splitlines()) > 4
        for m in _KWARG_ASSIGN_RE.finditer(block_clean):
            p_name = m.group(1)
            if p_name in _STOP_PARAMS or len(p_name) < 3:
                continue
            if p_name in seen_params:
                continue
            if is_example_script:
                if p_name not in seen_ex_params:
                    seen_ex_params.add(p_name)
                    example_params.append(p_name)
            else:
                # Short proposed snippet (e.g. `@pkg.argument(..., hidden=True)`)
                line_start = block_clean.rfind("\n", 0, m.start()) + 1
                line_text = block_clean[line_start : block_clean.find("\n", m.start())]
                if line_text.strip().startswith("@") or re.search(
                    r"\b(would like|propose|support|add)\b", prose_sanitized, re.I
                ):
                    seen_params.add(p_name)
                    requested_params.append(p_name)
                elif p_name not in seen_ex_params:
                    seen_ex_params.add(p_name)
                    example_params.append(p_name)

    for flag in _CLI_FLAG_RE.findall(prose_sanitized):
        if flag not in seen_flags:
            seen_flags.add(flag)
            requested_flags.append(flag)

    has_env_ctx = bool(_ENV_CONTEXT_RE.search(prose_sanitized))
    for match in _ENVVAR_TOKEN_RE.finditer(prose_sanitized):
        tok = match.group(1)
        if tok in _STOP_ENVVARS or len(tok) < 4:
            continue
        if ("_" in tok or has_env_ctx) and tok not in seen_envs:
            window = prose_sanitized[
                max(0, match.start() - 50) : min(len(prose_sanitized), match.end() + 50)
            ]
            if "_" in tok and ("`" in window or _ENV_CONTEXT_RE.search(window)):
                seen_envs.add(tok)
                requested_envvars.append(tok)

    # 5. Detect unresolved material design choices in prose
    for pat in _DESIGN_CHOICE_PATTERNS:
        for match in pat.finditer(prose_sanitized):
            snippet = match.group(0).strip()
            low_snip = snippet.lower()
            # Filter benign English "A or B" phrases unless they name API/design constructs
            if pat is _DESIGN_CHOICE_PATTERNS[0]:
                g1, g2 = match.group(1).lower(), match.group(2).lower()
                api_design_terms = {
                    "parameter",
                    "option",
                    "argument",
                    "flag",
                    "method",
                    "hook",
                    "attribute",
                    "property",
                    "class",
                    "environment",
                    "envvar",
                }
                if g1 not in api_design_terms and g2 not in api_design_terms and not (
                    "_" in g1 or "_" in g2
                ):
                    continue
            if snippet and f"Unresolved design alternative: '{snippet[:80]}'" not in unresolved_design_choices:
                unresolved_design_choices.append(f"Unresolved design alternative: '{snippet[:80]}'")

    # Check if two distinct target classes/APIs are both proposed as placement candidates ("X or Y")
    if len(requested_apis) >= 2 and re.search(
        r"\b(misreading|where|belong|on\s+`?[A-Za-z_]+`?\s+or\s+`?[A-Za-z_]+`?)\b",
        prose_sanitized,
        re.I,
    ):
        unresolved_design_choices.append(
            f"Multiple candidate APIs/locations referenced without settled ownership: {requested_apis[:4]}"
        )

    # 6. Clauses -> behaviors / constraints / ambiguities
    behaviors: list[RequirementBehavior] = []
    explicit_constraints: list[str] = []
    ambiguous_requirements: list[str] = []
    in_code_block = False
    current_section = ""

    raw_lines = [ln.strip() for ln in body.splitlines()] if body else []
    candidate_clauses: list[tuple[str, str]] = [(title, "root")]
    for ln in raw_lines:
        if ln.startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block or not ln or ln.startswith("<!--"):
            continue
        h_match = _HEADING_RE.match(ln)
        if h_match:
            current_section = h_match.group(1).strip().lower()
            continue
        cleaned_ln = ln.lstrip("-*• ").strip()
        if len(cleaned_ln) < 12:
            continue
        sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z`\"'])", cleaned_ln)
        for sent in sentences:
            sent_clean = sent.strip()
            if len(sent_clean) >= 12:
                candidate_clauses.append((sent_clean, current_section))

    for idx, (clause, section) in enumerate(candidate_clauses[:12], start=1):
        is_suggestion = any(h in section for h in _SUGGESTION_HEADINGS) or bool(
            _SUGGESTION_CUES.search(clause)
        )
        source_kind = "inferred_suggestion" if is_suggestion else "directly_stated"
        if _CONSTRAINT_CUES.search(clause):
            kind = "explicit_constraint"
            explicit_constraints.append(clause)
        elif _AMBIGUOUS_CUES.search(clause):
            kind = "ambiguous_clause"
            ambiguous_requirements.append(clause)
        else:
            kind = "requested_behavior"

        refs = [
            ref
            for ref in (*requested_apis, *requested_params, *requested_envvars, *requested_flags)
            if ref in clause
        ]
        behaviors.append(
            RequirementBehavior(
                behavior_id=f"beh-{bundle.issue_number}-{idx}",
                kind=kind,
                source_kind=source_kind,
                statement=clause[:280],
                referenced_identifiers=refs[:8],
            )
        )

    uncertainties: list[str] = []
    if not (
        requested_apis
        or requested_params
        or requested_envvars
        or requested_flags
        or requested_placeholders
    ):
        uncertainties.append(
            "No explicit API identifier, parameter, placeholder, CLI flag, or envvar token extracted."
        )
    if title.upper().startswith("WIP"):
        uncertainties.append("Title starts with 'WIP'; final behavioral contract may still be fluid.")
    if ambiguous_requirements:
        uncertainties.append(
            "Issue text contains open-ended or tentative wording requiring human refinement."
        )
    if unresolved_design_choices:
        uncertainties.extend(unresolved_design_choices[:4])
    if bundle.has_conflicting_snapshots:
        uncertainties.extend(bundle.conflict_notes)

    return RequirementAnalysis(
        candidate_id=bundle.candidate_id,
        owner=bundle.owner,
        repo=bundle.repo,
        issue_number=bundle.issue_number,
        url=bundle.url,
        original_title=bundle.title,
        original_description=bundle.description,
        labels=list(bundle.labels),
        requested_apis=requested_apis[:12],
        requested_parameters=requested_params[:10],
        example_parameters=example_params[:10],
        requested_envvars=requested_envvars[:10],
        requested_cli_flags=requested_flags[:10],
        requested_placeholders=requested_placeholders[:10],
        behaviors=behaviors,
        explicit_constraints=explicit_constraints[:8],
        ambiguous_requirements=ambiguous_requirements[:8],
        unresolved_design_choices=unresolved_design_choices[:6],
        uncertainties=list(dict.fromkeys(uncertainties)),
        has_conflicting_snapshots=bundle.has_conflicting_snapshots,
        snapshot_conflict_notes=list(bundle.conflict_notes),
        source_provenances=list(bundle.source_provenances),
    )


def _resolve_qualified_or_named_symbols(
    api_token: str,
    facts: BaselineFacts,
) -> list[AstSymbolFact]:
    """Resolve qualified ('pkg.mod.Sym', 'Cls.method') or exact PascalCase/snake_case symbols."""
    cleaned = _clean_identifier(api_token)
    if not _is_valid_api_token(cleaned):
        return []

    matches: list[AstSymbolFact] = []
    seen: set[tuple[str, int]] = set()

    def add_sym(s: AstSymbolFact) -> None:
        key = (s.relative_path, s.lineno)
        if key not in seen:
            seen.add(key)
            matches.append(s)

    if "." in cleaned:
        # Try exact Class.method qualname first
        for sym in facts.symbols_by_qualname.get(cleaned.lower(), []):
            add_sym(sym)
        parts = cleaned.split(".")
        leaf = parts[-1].lower()
        mod_hint = parts[-2].lower() if len(parts) >= 2 else ""
        # Check module.Symbol matching
        for sym in facts.symbols_by_name.get(leaf, []):
            mod_parts = sym.module_name.lower().split(".")
            if mod_hint in mod_parts or parts[0].lower() in mod_parts:
                add_sym(sym)
        if not matches:
            for sym in facts.symbols_by_name.get(leaf, []):
                add_sym(sym)
    else:
        for sym in facts.symbols_by_qualname.get(cleaned.lower(), []):
            add_sym(sym)
        for sym in facts.symbols_by_name.get(cleaned.lower(), []):
            add_sym(sym)

    matches.sort(key=lambda s: (s.relative_path, s.lineno))
    return matches


def _find_alias_symbols(api_token: str, facts: BaselineFacts) -> list[AstSymbolFact]:
    """Find close method/function aliases such as get_foo -> to_foo when exact name is absent."""
    leaf = _clean_identifier(api_token).rsplit(".", 1)[-1].lower()
    if not leaf or "_" not in leaf:
        return []
    prefixes = (("get_", "to_"), ("to_", "get_"), ("make_", "create_"), ("build_", "create_"))
    candidates: list[str] = []
    for src_p, dst_p in prefixes:
        if leaf.startswith(src_p):
            candidates.append(dst_p + leaf[len(src_p) :])
    found: list[AstSymbolFact] = []
    for cand in candidates:
        found.extend(facts.symbols_by_name.get(cand, []))
    found.sort(key=lambda s: (s.relative_path, s.lineno))
    return found


def _split_symbol_stems(qualname: str) -> set[str]:
    """Split qualname on punctuation and CamelCase boundaries and normalize stems."""
    parts: set[str] = set()
    for seg in re.split(r"[._]+", qualname):
        if not seg:
            continue
        subparts = re.findall(r"[A-Z]+(?=[A-Z][a-z]|$)|[A-Z]?[a-z]+|[0-9]+", seg)
        for p in (subparts or [seg]):
            if len(p) >= 3:
                parts.add(_stem_token(p))
    return parts


def _match_target_symbols(
    req: RequirementAnalysis,
    facts: BaselineFacts,
    module_hints: list[str],
) -> tuple[list[AstSymbolFact], list[AstSymbolFact], list[tuple[AstSymbolFact, int, list[str]]]]:
    """Resolve primary symbols and structurally scored domain anchors without naive word matching."""
    primary_matches: list[AstSymbolFact] = []
    seen_keys: set[tuple[str, int]] = set()

    def add_primary(sym: AstSymbolFact) -> None:
        key = (sym.relative_path, sym.lineno)
        if key not in seen_keys:
            seen_keys.add(key)
            primary_matches.append(sym)

    for api in req.requested_apis:
        for sym in _resolve_qualified_or_named_symbols(api, facts):
            add_primary(sym)

    # Probe explicit PascalCase symbols present in title/prose (e.g. Option, IntRange)
    prose = f"{req.original_title}\n{_FENCED_CODE_RE.sub(' ', req.original_description)}"
    for tok in re.findall(r"\b([A-Z][A-Za-z0-9_]{2,})\b", prose):
        if _is_valid_api_token(tok):
            for sym in _resolve_qualified_or_named_symbols(tok, facts):
                add_primary(sym)

    # Score candidate behavioral symbols structurally across AST + docstring tokens
    hint_set = set(module_hints)
    raw_terms = [
        t.lower()
        for t in _WORD_RE.findall(prose)
        if t.lower() not in _STOP_DOMAIN_WORDS and len(t) >= 4
    ]
    stems = {_stem_token(t) for t in raw_terms}
    title_stems = {
        _stem_token(t)
        for t in _WORD_RE.findall(req.original_title)
        if t.lower() not in _STOP_DOMAIN_WORDS and len(t) >= 4
    }

    structural_candidates: list[tuple[AstSymbolFact, int, list[str]]] = []
    for sym in facts.symbols:
        sym_name_parts = _split_symbol_stems(sym.qualname)
        doc_tokens = (
            {
                _stem_token(w)
                for w in _WORD_RE.findall(sym.docstring or "")
                if len(w) >= 4
            }
            if sym.docstring
            else set()
        )
        ast_tokens = {
            _stem_token(w)
            for blob in (*sym.context_managers, *sym.calls_made, *sym.dict_return_keys)
            for w in _WORD_RE.findall(blob)
            if len(w) >= 4
        }
        overlap_title = title_stems & sym_name_parts
        name_overlap = stems & sym_name_parts
        doc_overlap = stems & doc_tokens
        ast_overlap = stems & ast_tokens
        overlap_body = name_overlap | doc_overlap | ast_overlap
        # Prioritize symbol-name & AST overlap over verbose docstrings so large classes do not drown helpers.
        score = (
            len(overlap_title) * 5
            + len(name_overlap) * 2
            + len(ast_overlap) * 2
            + min(len(doc_overlap), 4)
        )
        if sym.module_name in hint_set:
            score += 2
        if sym.uses_percent_formatting and req.requested_placeholders:
            score += 2
        # Require title stem alignment, domain hint alignment, or direct qualname overlap
        # so incidental prose overlap with long docstrings does not attach unrelated functions.
        if (
            (len(overlap_title) >= 1 and len(overlap_body) >= 2)
            or (sym.module_name in hint_set and len(overlap_body) >= 3)
            or len(name_overlap) >= 2
        ):
            structural_candidates.append((sym, score, sorted(overlap_body)))

    structural_candidates.sort(key=lambda item: (-item[1], item[0].relative_path, item[0].lineno))

    secondary_matches: list[AstSymbolFact] = []
    for sym, _, _ in structural_candidates[:8]:
        key = (sym.relative_path, sym.lineno)
        if key not in seen_keys:
            seen_keys.add(key)
            secondary_matches.append(sym)

    primary_matches.sort(key=lambda s: (s.relative_path, s.lineno))
    secondary_matches.sort(key=lambda s: (s.relative_path, s.lineno))
    return primary_matches, secondary_matches, structural_candidates[:8]


def _resolve_param_across_bases(
    sym: AstSymbolFact,
    param_name: str,
    facts: BaselineFacts,
) -> tuple[bool, AstSymbolFact | None]:
    """Check whether a parameter or constructor attribute exists on sym or a base class."""
    if (
        param_name in sym.params
        or param_name in sym.kwonly_params
        or param_name in sym.attribute_assigns
    ):
        return True, sym
    for base_expr in sym.bases:
        base_name = base_expr.split("[", 1)[0].rsplit(".", 1)[-1].lower()
        for base_sym in facts.symbols_by_name.get(base_name, []):
            if (
                param_name in base_sym.params
                or param_name in base_sym.kwonly_params
                or param_name in base_sym.attribute_assigns
            ):
                return True, base_sym
    return False, None


def _class_methods(sym: AstSymbolFact, facts: BaselineFacts) -> list[AstSymbolFact]:
    prefix = f"{sym.qualname}."
    methods = [
        s
        for s in facts.symbols
        if s.relative_path == sym.relative_path and s.qualname.startswith(prefix)
    ]
    methods.sort(key=lambda s: s.lineno)
    return methods


def _collect_changelog_and_typing_evidence(
    req: RequirementAnalysis,
    facts: BaselineFacts,
    matched_symbols: list[AstSymbolFact],
) -> tuple[list[NoveltyEvidence], list[str]]:
    evidence: list[NoveltyEvidence] = []
    uncertainties: list[str] = []

    changelog_hits = facts.changelog_by_issue.get(req.issue_number, [])
    for ch in changelog_hits:
        evidence.append(
            NoveltyEvidence(
                evidence_type="changelog_issue_ref",
                file_path=ch.relative_path,
                line_start=ch.line_start,
                line_end=ch.line_end,
                symbol_name=None,
                observed_behavior=f"Changelog entry in '{ch.version_heading}' references #{req.issue_number}.",
                relationship_to_request="related_partial",
                snippet_summary=f"{ch.version_heading}: {ch.text[:140]}",
                supports_status="already_implemented",
                weight=0.45,
                uncertainty_note="Changelog reference alone requires corroboration in tracked source or typing tests.",
            )
        )

    prose_lower = f"{req.original_title}\n{_FENCED_CODE_RE.sub(' ', req.original_description)}".lower()
    title_lower = req.original_title.lower()
    generic_match = _GENERIC_REQUEST_RE.search(title_lower) or _GENERIC_REQUEST_RE.search(prose_lower)
    if generic_match:
        target_hint = generic_match.group(1).rsplit(".", 1)[-1].lower()
        param_hint = generic_match.group(2).lower()
        for sym in matched_symbols:
            if sym.kind == "class" and sym.name.lower() == target_hint:
                has_generic = any("Generic[" in b or "ParamType[" in b for b in sym.bases)
                if has_generic:
                    evidence.append(
                        NoveltyEvidence(
                            evidence_type="source_symbol_match",
                            file_path=sym.relative_path,
                            line_start=sym.lineno,
                            line_end=sym.lineno + 1,
                            symbol_name=sym.qualname,
                            observed_behavior=f"Class '{sym.qualname}' inherits {sym.bases}.",
                            relationship_to_request="implements_requested",
                            snippet_summary=f"Class '{sym.qualname}' already declares generic bases {sym.bases}",
                            supports_status="already_implemented",
                            weight=0.70,
                        )
                    )
                else:
                    evidence.append(
                        NoveltyEvidence(
                            evidence_type="missing_symbol_or_hook",
                            file_path=sym.relative_path,
                            line_start=sym.lineno,
                            line_end=sym.lineno + 1,
                            symbol_name=sym.qualname,
                            observed_behavior=f"Class '{sym.qualname}' bases {sym.bases} lack Generic parameterization.",
                            relationship_to_request="missing_in_target",
                            snippet_summary=f"Class '{sym.qualname}' bases {sym.bases} do not declare Generic",
                            supports_status="novel",
                            weight=0.70,
                        )
                    )

        for tf in facts.test_facts:
            if tf.category != "typing_check":
                continue
            for call_expr, ln in tf.assert_type_calls:
                low_call = call_expr.lower()
                if target_hint in low_call and param_hint in low_call:
                    evidence.append(
                        NoveltyEvidence(
                            evidence_type="typing_assertion",
                            file_path=tf.relative_path,
                            line_start=ln,
                            line_end=ln,
                            symbol_name=None,
                            observed_behavior=f"Typing check asserts assert_type({call_expr[:100]}).",
                            relationship_to_request="implements_requested",
                            snippet_summary=f"Typing test already asserts: assert_type({call_expr[:110]})",
                            supports_status="already_implemented",
                            weight=0.70,
                        )
                    )
                    break

    return evidence, uncertainties


def _collect_guard_and_parameter_evidence(
    req: RequirementAnalysis,
    facts: BaselineFacts,
    primary_syms: list[AstSymbolFact],
    matched_symbols: list[AstSymbolFact],
) -> tuple[list[NoveltyEvidence], list[str], set[str]]:
    evidence: list[NoveltyEvidence] = []
    uncertainties: list[str] = []
    guarded_params: set[str] = set()

    prose_lower = f"{req.original_title}\n{_FENCED_CODE_RE.sub(' ', req.original_description)}".lower()
    title_lower = req.original_title.lower()

    # 1. Explicit AST rejection guards & linked test assertions
    for guard in facts.guards:
        cond_low = guard.condition_text.lower()
        msg_low = guard.message_text.lower()
        matched_tokens = [
            p
            for p in req.requested_parameters
            if p.lower() in cond_low and p.lower() in msg_low
        ]
        # Also detect guard matching title class/symbol + literal value (e.g. nargs == -1)
        literal_match = "-1" in guard.condition_text and "-1" in prose_lower
        reject_cue = any(
            t in prose_lower for t in ("not supported", "disallow", "prohibit", "rejects", "unlimited")
        )
        if matched_tokens and (literal_match or reject_cue):
            guarded_params.update(p.lower() for p in matched_tokens)
            evidence.append(
                NoveltyEvidence(
                    evidence_type="ast_explicit_rejection",
                    file_path=guard.relative_path,
                    line_start=guard.lineno,
                    line_end=guard.lineno,
                    symbol_name=guard.enclosing_qualname,
                    observed_behavior=(
                        f"Conditional guard `if {guard.condition_text}: raise {guard.exception_type}({guard.message_text})`."
                    ),
                    relationship_to_request="explicitly_blocks",
                    snippet_summary=(
                        f"Guard 'if {guard.condition_text}: raise {guard.exception_type}({guard.message_text})' "
                        "explicitly blocks requested behavior"
                    ),
                    supports_status="novel",
                    weight=0.85,
                )
            )
            for tf in facts.test_facts:
                for exc_name, match_pat, ln in tf.raises_assertions:
                    if exc_name == guard.exception_type and match_pat and match_pat.lower()[:16] in msg_low:
                        evidence.append(
                            NoveltyEvidence(
                                evidence_type="test_assertion",
                                file_path=tf.relative_path,
                                line_start=ln,
                                line_end=ln,
                                symbol_name=None,
                                observed_behavior=f"Test invariant asserts {exc_name}(match={match_pat!r}).",
                                relationship_to_request="explicitly_blocks",
                                snippet_summary=f"Existing test asserts {exc_name}(match={match_pat!r})",
                                supports_status="novel",
                                weight=0.75,
                            )
                        )

    # 2. Target class/function parameter & attribute presence/absence
    title_target_syms = [
        s
        for s in matched_symbols
        if s.name.lower() in title_lower
        or any(
            api.rsplit(".", 1)[-1].lower() == s.name.lower()
            for api in req.requested_apis
        )
    ]
    probe_classes = [s for s in title_target_syms if s.kind == "class"] or [
        s for s in primary_syms if s.kind == "class"
    ]
    probe_callables = [s for s in title_target_syms if s.kind in {"function", "method"}] or [
        s for s in primary_syms if s.kind in {"function", "method"}
    ]
    probe_syms = probe_classes or probe_callables

    generic_match = _GENERIC_REQUEST_RE.search(title_lower) or _GENERIC_REQUEST_RE.search(prose_lower)
    if req.requested_parameters and probe_syms and not generic_match:
        multi_target = len({s.name for s in probe_syms}) >= 2
        if multi_target and req.unresolved_design_choices:
            uncertainties.append(
                f"Multiple plausible target symbols matched {[s.qualname for s in probe_syms[:4]]}; parameter placement remains ambiguous."
            )

        for param in req.requested_parameters:
            if param.lower() in guarded_params:
                continue
            found_on: list[tuple[AstSymbolFact, AstSymbolFact, str]] = []
            missing_on: list[AstSymbolFact] = []
            for sym in probe_syms[:4]:
                has_param, owner_sym = _resolve_param_across_bases(sym, param, facts)
                if has_param and owner_sym is not None:
                    label = sym.qualname if owner_sym == sym else f"{sym.qualname} (via {owner_sym.qualname})"
                    found_on.append((sym, owner_sym, label))
                else:
                    missing_on.append(sym)

            if missing_on and not found_on:
                target = missing_on[0]
                uncertainty_note = (
                    f"Candidate parameter placement unresolved across {[s.qualname for s in probe_syms[:3]]}"
                    if len(missing_on) > 1
                    else None
                )
                evidence.append(
                    NoveltyEvidence(
                        evidence_type="missing_symbol_or_hook",
                        file_path=target.relative_path,
                        line_start=target.lineno,
                        line_end=min(target.end_lineno, target.lineno + 30),
                        symbol_name=target.qualname,
                        observed_behavior=(
                            f"Target '{target.qualname}' accepts params {target.params + target.kwonly_params} without '{param}'."
                        ),
                        relationship_to_request="missing_in_target",
                        snippet_summary=(
                            f"Target '{target.qualname}' defines params {target.params + target.kwonly_params} "
                            f"without '{param}'"
                        ),
                        supports_status="novel",
                        weight=0.70,
                        uncertainty_note=uncertainty_note,
                    )
                )
            elif found_on and missing_on:
                sub_sym, owner_sym, owner_lbl = found_on[0]
                miss_sym = missing_on[0]
                # Distinguish contextual example kwarg (e.g. IntRange(0, 3, clamp=True) alongside new param)
                # from explicit parity request ("Argument lacks hidden like Option").
                prose_raw = f"{req.original_title}\n{req.original_description}"
                is_contextual_usage = any(
                    re.search(rf"\b{re.escape(cand_name)}\([^)]*\b{re.escape(param)}\b", prose_raw)
                    for cand_name in (sub_sym.name, owner_sym.name)
                ) and not re.search(rf"\b(?:add|support|hide|hiding|extend)\b[^.\n]*\b{re.escape(param)}\b", prose_lower)
                if is_contextual_usage:
                    continue
                if any(k in prose_lower for k in ("currently not", "does currently not", "prohibit", "hide", "like option")):
                    evidence.append(
                        NoveltyEvidence(
                            evidence_type="missing_symbol_or_hook",
                            file_path=miss_sym.relative_path,
                            line_start=miss_sym.lineno,
                            line_end=min(miss_sym.end_lineno, miss_sym.lineno + 30),
                            symbol_name=miss_sym.qualname,
                            observed_behavior=(
                                f"'{miss_sym.qualname}' lacks '{param}', while '{owner_lbl}' defines it."
                            ),
                            relationship_to_request="missing_in_target",
                            snippet_summary=(
                                f"'{miss_sym.qualname}' lacks '{param}' (present on sibling '{owner_lbl}')."
                            ),
                            supports_status="novel",
                            weight=0.65,
                        )
                    )
                evidence.append(
                    NoveltyEvidence(
                        evidence_type="source_parameter_match",
                        file_path=owner_sym.relative_path,
                        line_start=owner_sym.lineno,
                        line_end=min(owner_sym.end_lineno, owner_sym.lineno + 30),
                        symbol_name=owner_sym.qualname,
                        observed_behavior=f"'{owner_lbl}' already implements parameter '{param}'.",
                        relationship_to_request="related_partial",
                        snippet_summary=f"Parameter '{param}' already exists on {owner_lbl}",
                        supports_status="already_implemented",
                        weight=0.50,
                    )
                )
            elif found_on:
                # Found everywhere probed; ensure this isn't an existing feature being *replaced* or renamed
                _, owner_sym, owner_lbl = found_on[0]
                is_replacement = bool(
                    re.search(
                        rf"\b(?:replace|replacing|rename|renaming|deprecate|change|changing|instead\s+of|in\s+place\s+of)\s+(?:\w+\s+){{0,2}}`?{re.escape(param)}`?",
                        prose_lower,
                    )
                ) or any(
                    alt != param and alt.startswith(param) and alt.endswith("_okay")
                    for alt in req.requested_parameters
                )
                if is_replacement:
                    evidence.append(
                        NoveltyEvidence(
                            evidence_type="source_parameter_match",
                            file_path=owner_sym.relative_path,
                            line_start=owner_sym.lineno,
                            line_end=min(owner_sym.end_lineno, owner_sym.lineno + 30),
                            symbol_name=owner_sym.qualname,
                            observed_behavior=f"'{owner_lbl}' currently implements '{param}' which request proposes changing.",
                            relationship_to_request="contradicts_request",
                            snippet_summary=f"Existing API '{owner_lbl}' uses parameter '{param}' that the request seeks to rename/replace.",
                            supports_status="novel",
                            weight=0.65,
                        )
                    )
                elif not any(k in prose_lower for k in ("currently not", "does currently not", "prohibit")):
                    evidence.append(
                        NoveltyEvidence(
                            evidence_type="source_parameter_match",
                            file_path=owner_sym.relative_path,
                            line_start=owner_sym.lineno,
                            line_end=min(owner_sym.end_lineno, owner_sym.lineno + 30),
                            symbol_name=owner_sym.qualname,
                            observed_behavior=f"'{owner_lbl}' already declares '{param}'.",
                            relationship_to_request="implements_requested",
                            snippet_summary=f"Parameter '{param}' already exists on {', '.join(lbl for _, _, lbl in found_on)}",
                            supports_status="already_implemented",
                            weight=0.55,
                        )
                    )

    # 3. Structured docstring constraint checks on matched classes & their methods
    class_prefixes = tuple(f"{s.qualname}." for s in [*title_target_syms, *probe_classes] if s.kind == "class")
    doc_check_syms = list(
        {
            (s.relative_path, s.lineno): s
            for s in (
                *title_target_syms,
                *(m for m in facts.symbols if class_prefixes and m.qualname.startswith(class_prefixes)),
            )
        }.values()
    )
    doc_check_syms.sort(key=lambda s: (s.relative_path, s.lineno))
    for sym in doc_check_syms:
        doc = (sym.docstring or "").lower()
        if not doc:
            continue
        doc_first = doc.splitlines()[0][:120]
        if any(phrase in doc for phrase in ("cannot be hidden", "not hidden")):
            # Only bind visibility constraints when request concerns visibility/hiding/display
            if any(w in prose_lower for w in ("hid", "visib", "omit", "suppress")):
                evidence.append(
                    NoveltyEvidence(
                        evidence_type="ast_behavior_pattern",
                        file_path=sym.relative_path,
                        line_start=sym.lineno,
                        line_end=min(sym.end_lineno, sym.lineno + 20),
                        symbol_name=sym.qualname,
                        observed_behavior=f"Docstring on '{sym.qualname}' states limitation: {doc_first}",
                        relationship_to_request="explicitly_blocks",
                        snippet_summary=f"Baseline docstring constraint on '{sym.qualname}': {doc_first}",
                        supports_status="novel",
                        weight=0.65,
                        is_docstring_constraint=True,
                        constraint_subject=sym.qualname,
                    )
                )
        elif any(phrase in doc for phrase in ("is not supported", "not supported for")):
            if any(
                p.lower() in doc
                for p in (*req.requested_parameters, *req.requested_cli_flags)
            ):
                evidence.append(
                    NoveltyEvidence(
                        evidence_type="ast_behavior_pattern",
                        file_path=sym.relative_path,
                        line_start=sym.lineno,
                        line_end=min(sym.end_lineno, sym.lineno + 20),
                        symbol_name=sym.qualname,
                        observed_behavior=f"Docstring on '{sym.qualname}' states limitation: {doc_first}",
                        relationship_to_request="explicitly_blocks",
                        snippet_summary=f"Baseline docstring constraint on '{sym.qualname}': {doc_first}",
                        supports_status="novel",
                        weight=0.65,
                        is_docstring_constraint=True,
                        constraint_subject=sym.qualname,
                    )
                )

    return evidence, uncertainties, guarded_params


def _collect_envvar_evidence(
    req: RequirementAnalysis,
    repo_index: RepoIndex,
    facts: BaselineFacts,
    matched_symbols: list[AstSymbolFact],
) -> list[NoveltyEvidence]:
    if not req.requested_envvars:
        return []
    evidence: list[NoveltyEvidence] = []
    env_map = {e.envvar_name: e for e in facts.envvar_reads}
    all_source_blob = "\n".join("\n".join(lines) for lines in facts.source_texts.values())

    for envvar in req.requested_envvars:
        if envvar in env_map:
            hit = env_map[envvar]
            evidence.append(
                NoveltyEvidence(
                    evidence_type="envvar_read",
                    file_path=hit.relative_path,
                    line_start=hit.lineno,
                    line_end=hit.lineno,
                    symbol_name=hit.module_name,
                    observed_behavior=f"Source reads envvar '{envvar}' via '{hit.snippet}'.",
                    relationship_to_request="implements_requested",
                    snippet_summary=f"Source already reads envvar {envvar}: {hit.snippet}",
                    supports_status="already_implemented",
                    weight=0.85,
                )
            )
        elif envvar in all_source_blob:
            evidence.append(
                NoveltyEvidence(
                    evidence_type="envvar_read",
                    file_path="src",
                    line_start=None,
                    line_end=None,
                    symbol_name=None,
                    observed_behavior=f"String literal '{envvar}' exists in source text.",
                    relationship_to_request="related_partial",
                    snippet_summary=f"String literal '{envvar}' appears in tracked source; verify semantics",
                    supports_status="uncertain",
                    weight=0.45,
                )
            )
        else:
            anchor = matched_symbols[0] if matched_symbols else None
            anchor_path = (
                anchor.relative_path
                if anchor
                else (repo_index.modules[0].relative_path if repo_index.modules else "pyproject.toml")
            )
            evidence.append(
                NoveltyEvidence(
                    evidence_type="missing_symbol_or_hook",
                    file_path=anchor_path,
                    line_start=anchor.lineno if anchor else None,
                    line_end=anchor.end_lineno if anchor else None,
                    symbol_name=anchor.qualname if anchor else None,
                    observed_behavior=f"AST scan across {len(facts.source_texts)} source files found zero reads of '{envvar}'.",
                    relationship_to_request="missing_in_target",
                    snippet_summary=(
                        f"Envvar '{envvar}' is not read in any of {len(facts.source_texts)} tracked source files"
                    ),
                    supports_status="novel",
                    weight=0.75,
                )
            )

    for doc_file in facts.doc_files:
        for envvar in req.requested_envvars:
            for idx, ln in enumerate(doc_file.lines, start=1):
                if envvar in ln:
                    evidence.append(
                        NoveltyEvidence(
                            evidence_type="doc_reference",
                            file_path=doc_file.relative_path,
                            line_start=idx,
                            line_end=idx,
                            symbol_name=None,
                            observed_behavior=f"Documentation mentions '{envvar}'.",
                            relationship_to_request="implements_requested",
                            snippet_summary=f"Documentation mentions '{envvar}': {ln.strip()[:100]}",
                            supports_status="already_implemented",
                            weight=0.50,
                        )
                    )
                    break
    return evidence


def _collect_structural_ast_evidence(
    req: RequirementAnalysis,
    facts: BaselineFacts,
    primary_syms: list[AstSymbolFact],
    secondary_syms: list[AstSymbolFact],
    structural_candidates: list[tuple[AstSymbolFact, int, list[str]]],
) -> tuple[list[NoveltyEvidence], list[str]]:
    """Verify concrete AST behaviors (formatting placeholders, dict keys, context managers, call/slice structure)."""
    evidence: list[NoveltyEvidence] = []
    uncertainties: list[str] = []

    prose_lower = f"{req.original_title}\n{_FENCED_CODE_RE.sub(' ', req.original_description)}".lower()
    req_stems = {
        _stem_token(w)
        for w in _WORD_RE.findall(prose_lower)
        if w.lower() not in _STOP_DOMAIN_WORDS and len(w) >= 4
    }

    # Combine primary symbols (+ their methods) and top structural behavioral candidates
    inspect_pool: list[AstSymbolFact] = []
    seen_pool: set[tuple[str, int]] = set()
    for s in primary_syms:
        k = (s.relative_path, s.lineno)
        if k not in seen_pool:
            seen_pool.add(k)
            inspect_pool.append(s)
        if s.kind == "class":
            for meth in _class_methods(s, facts):
                mk = (meth.relative_path, meth.lineno)
                if mk not in seen_pool:
                    seen_pool.add(mk)
                    inspect_pool.append(meth)
    for s, _, _ in structural_candidates:
        k = (s.relative_path, s.lineno)
        if k not in seen_pool:
            seen_pool.add(k)
            inspect_pool.append(s)

    title_stems = {
        _stem_token(w)
        for w in _WORD_RE.findall(req.original_title)
        if w.lower() not in _STOP_DOMAIN_WORDS and len(w) >= 4
    }

    # A. Formatting placeholders inspection (e.g. %(prog)s, %(version)s)
    if req.requested_placeholders:
        primary_formatters = [
            s
            for s in primary_syms
            if s.kind in {"function", "method"}
            and any(w in s.qualname.lower() for w in ("format", "help", "epilog", "render", "text"))
        ]
        target_formatters = primary_formatters or [
            s
            for s in inspect_pool
            if s.kind in {"function", "method"}
            and any(w in s.qualname.lower() for w in ("format", "help", "epilog", "render", "text"))
        ]
        target_formatters.sort(
            key=lambda s: (
                0 if s.name.startswith(("format_", "render_")) else 1,
                0 if any(t in s.qualname.lower() for t in title_stems) else 1,
                s.relative_path,
                s.lineno,
            )
        )
        sibling_percent_users = [
            s for s in facts.symbols if s.uses_percent_formatting and s.formatting_placeholders
        ]
        for sym in target_formatters[:4]:
            missing_phs = [p for p in req.requested_placeholders if p not in sym.formatting_placeholders]
            if not sym.uses_percent_formatting or missing_phs:
                sib_note = (
                    f" Sibling '{sibling_percent_users[0].qualname}' uses % formatting with {sibling_percent_users[0].formatting_placeholders}."
                    if sibling_percent_users
                    else ""
                )
                evidence.append(
                    NoveltyEvidence(
                        evidence_type="ast_behavior_pattern",
                        file_path=sym.relative_path,
                        line_start=sym.lineno,
                        line_end=sym.end_lineno,
                        symbol_name=sym.qualname,
                        observed_behavior=(
                            f"'{sym.qualname}' has uses_percent_formatting={sym.uses_percent_formatting}, "
                            f"placeholders={sym.formatting_placeholders}.{sib_note}"
                        ),
                        relationship_to_request="missing_in_target",
                        snippet_summary=(
                            f"'{sym.qualname}' does not interpolate placeholders {missing_phs}.{sib_note}"
                        ),
                        supports_status="novel",
                        weight=0.75,
                    )
                )
            else:
                evidence.append(
                    NoveltyEvidence(
                        evidence_type="ast_behavior_pattern",
                        file_path=sym.relative_path,
                        line_start=sym.lineno,
                        line_end=sym.end_lineno,
                        symbol_name=sym.qualname,
                        observed_behavior=f"'{sym.qualname}' already formats placeholders {sym.formatting_placeholders}.",
                        relationship_to_request="implements_requested",
                        snippet_summary=f"'{sym.qualname}' already supports requested placeholders",
                        supports_status="already_implemented",
                        weight=0.80,
                    )
                )

    # B. Returned dictionary key inspection (with explicit alias awareness like get_info_dict -> to_info_dict)
    dict_keys_wanted = _extract_dict_keys_from_prose(f"{req.original_title}\n{req.original_description}")
    if not dict_keys_wanted and any("dict" in api.lower() for api in req.requested_apis):
        for api in req.requested_apis:
            leaf = _clean_identifier(api).rsplit(".", 1)[-1]
            if leaf.startswith("get_") and "dict" not in leaf.lower():
                derived_key = leaf[4:]
                if derived_key and derived_key not in _STOP_PARAMS:
                    dict_keys_wanted.append(derived_key)
    if dict_keys_wanted or any(s.dict_return_keys for s in inspect_pool if "dict" in s.name.lower()):
        dict_funcs = [s for s in inspect_pool if s.dict_return_keys]
        used_alias = False
        if not dict_funcs:
            for api in req.requested_apis:
                aliases = _find_alias_symbols(api, facts)
                alias_with_dicts = [a for a in aliases if a.dict_return_keys]
                if alias_with_dicts:
                    dict_funcs.extend(alias_with_dicts)
                    used_alias = True
        for sym in dict_funcs[:4]:
            missing_keys = [k for k in dict_keys_wanted if k not in sym.dict_return_keys]
            if missing_keys:
                alias_note = (
                    f"Matched alias symbol '{sym.qualname}' differing from request API name."
                    if used_alias
                    else None
                )
                if alias_note:
                    uncertainties.append(alias_note)
                evidence.append(
                    NoveltyEvidence(
                        evidence_type="ast_behavior_pattern",
                        file_path=sym.relative_path,
                        line_start=sym.lineno,
                        line_end=sym.end_lineno,
                        symbol_name=sym.qualname,
                        observed_behavior=(
                            f"'{sym.qualname}' returns dict keys {sym.dict_return_keys}, lacking {missing_keys}."
                        ),
                        relationship_to_request="missing_in_target",
                        snippet_summary=(
                            f"'{sym.qualname}' dict keys {sym.dict_return_keys} omit {missing_keys}"
                        ),
                        supports_status="novel",
                        weight=0.75,
                        uncertainty_note=alias_note,
                    )
                )
            elif dict_keys_wanted:
                evidence.append(
                    NoveltyEvidence(
                        evidence_type="ast_behavior_pattern",
                        file_path=sym.relative_path,
                        line_start=sym.lineno,
                        line_end=sym.end_lineno,
                        symbol_name=sym.qualname,
                        observed_behavior=f"'{sym.qualname}' dict return already includes {dict_keys_wanted}.",
                        relationship_to_request="implements_requested",
                        snippet_summary=f"'{sym.qualname}' already includes keys {dict_keys_wanted}",
                        supports_status="already_implemented",
                        weight=0.80,
                    )
                )

    # C. Context-manager wrapping inspection (only when symbol anchors title/primary AND opt-out/config is requested)
    wants_ctx_control = bool(
        re.search(
            r"\b(?:without|disable|optional|skip|omit|toggle|configurable|prevent)\b",
            prose_lower,
        )
    )
    if wants_ctx_control:
        primary_keys = {(s.relative_path, s.lineno) for s in primary_syms}
        for sym in inspect_pool:
            if not sym.context_managers:
                continue
            sym_stems = _split_symbol_stems(sym.qualname)
            if not ((sym_stems & title_stems) or (sym.relative_path, sym.lineno) in primary_keys):
                continue
            for ctx in sym.context_managers:
                ctx_stems = {_stem_token(w) for w in _WORD_RE.findall(ctx) if len(w) >= 4}
                if ctx_stems & req_stems:
                    ctx_guarded = any(
                        any(stem in br.lower() for stem in ctx_stems)
                        for br in sym.conditional_branches
                    )
                    if not ctx_guarded and not (set(req.requested_parameters) & set(sym.params + sym.kwonly_params)):
                        evidence.append(
                            NoveltyEvidence(
                                evidence_type="ast_behavior_pattern",
                                file_path=sym.relative_path,
                                line_start=sym.lineno,
                                line_end=sym.end_lineno,
                                symbol_name=sym.qualname,
                                observed_behavior=(
                                    f"'{sym.qualname}' enters context manager '{ctx}' unconditionally; "
                                    f"conditional_branches={sym.conditional_branches}, params={sym.params}."
                                ),
                                relationship_to_request="missing_in_target",
                                snippet_summary=(
                                    f"'{sym.qualname}' unconditionally uses '{ctx}' without a configuration parameter or guard"
                                ),
                                supports_status="novel",
                                weight=0.70,
                            )
                        )

    # D. Conditional-branch / call / slicing behavior checks on title-anchored structural symbols
    if not evidence:
        d_candidates = [
            (sym, score, matched_stems)
            for sym, score, matched_stems in structural_candidates
            if sym.kind in {"function", "method"} and (_split_symbol_stems(sym.qualname) & title_stems)
        ]
        # Prefer methods containing string/slice indexing or conditional branches over simple constructors
        d_candidates.sort(
            key=lambda item: (
                0 if item[0].subscript_or_slice_targets else 1,
                0 if item[0].conditional_branches else 1,
                -item[1],
                item[0].relative_path,
                item[0].lineno,
            )
        )
        added_d = 0
        for sym, score, matched_stems in d_candidates[:4]:
            body_signals: list[str] = []
            if sym.subscript_or_slice_targets:
                body_signals.append(f"slices={sym.subscript_or_slice_targets[:3]}")
            if sym.calls_made:
                body_signals.append(f"calls={sym.calls_made[:4]}")
            if sym.conditional_branches:
                body_signals.append(f"branches={sym.conditional_branches[:3]}")
            if not body_signals or len(matched_stems) < 2:
                continue

            requests_control = bool(
                re.search(
                    r"\b(?:prohibit|prohibiting|disallow|disable|without|split|stopping|delimiter|separate|prevent|configurable|instead\s+of|rename|replace)\b",
                    prose_lower,
                )
            )
            has_requested_param = bool(req.requested_parameters) and all(
                p in (sym.params + sym.kwonly_params + sym.attribute_assigns)
                for p in req.requested_parameters
            )
            if requests_control and not has_requested_param:
                evidence.append(
                    NoveltyEvidence(
                        evidence_type="ast_behavior_pattern",
                        file_path=sym.relative_path,
                        line_start=sym.lineno,
                        line_end=sym.end_lineno,
                        symbol_name=sym.qualname,
                        observed_behavior=(
                            f"Matched structural anchor '{sym.qualname}' ({', '.join(body_signals)}) "
                            f"without requested control/parameter {req.requested_parameters or matched_stems}."
                        ),
                        relationship_to_request="missing_in_target",
                        snippet_summary=(
                            f"'{sym.qualname}' executes {', '.join(body_signals)} without requested opt-in/delimiter handling"
                        ),
                        supports_status="novel",
                        weight=0.65,
                        uncertainty_note=(
                            "Matched via AST structure and title stems without explicit symbol naming in issue; "
                            "verify full control-flow semantics."
                        ),
                    )
                )
                added_d += 1
                if added_d >= 2:
                    break

    # E. If primary symbol exists and has relevant child calls, inspect calls_made (e.g. Option.get_help_extra -> _describe_range)
    if not evidence and primary_syms:
        for sym in primary_syms:
            if sym.kind != "class":
                continue
            for meth in _class_methods(sym, facts):
                meth_stems = {_stem_token(w) for w in _WORD_RE.findall(meth.qualname) if len(w) >= 4}
                call_stems = {
                    _stem_token(w)
                    for c in meth.calls_made
                    for w in _WORD_RE.findall(c)
                    if len(w) >= 4
                }
                if (meth_stems | call_stems) & req_stems and meth.calls_made:
                    if req.requested_parameters and not any(
                        p in (sym.params + sym.kwonly_params + meth.params + meth.kwonly_params)
                        for p in req.requested_parameters
                    ):
                        evidence.append(
                            NoveltyEvidence(
                                evidence_type="ast_behavior_pattern",
                                file_path=meth.relative_path,
                                line_start=meth.lineno,
                                line_end=meth.end_lineno,
                                symbol_name=meth.qualname,
                                observed_behavior=(
                                    f"Method '{meth.qualname}' calls {meth.calls_made[:5]} with branches {meth.conditional_branches[:4]}."
                                ),
                                relationship_to_request="missing_in_target",
                                snippet_summary=(
                                    f"'{meth.qualname}' invokes {meth.calls_made[:4]} without parameters {req.requested_parameters}"
                                ),
                                supports_status="novel",
                                weight=0.65,
                            )
                        )
                        break

    return evidence, uncertainties


def assess_novelty(
    req: RequirementAnalysis,
    repo_index: RepoIndex,
    facts: BaselineFacts,
    *,
    baseline_head_sha: str,
    module_hints: list[str] | None = None,
) -> NoveltyAssessment:
    """Perform evidence-backed structural novelty assessment at the pinned baseline commit."""
    evidence: list[NoveltyEvidence] = []
    uncertainties = list(req.uncertainties)

    primary_syms, secondary_syms, structural_candidates = _match_target_symbols(
        req, facts, list(module_hints or ())
    )
    matched_symbols = [*primary_syms, *secondary_syms]

    ch_ev, ch_unc = _collect_changelog_and_typing_evidence(req, facts, matched_symbols)
    evidence.extend(ch_ev)
    uncertainties.extend(ch_unc)

    gp_ev, gp_unc, _ = _collect_guard_and_parameter_evidence(
        req, facts, primary_syms, matched_symbols
    )
    evidence.extend(gp_ev)
    uncertainties.extend(gp_unc)

    evidence.extend(_collect_envvar_evidence(req, repo_index, facts, matched_symbols))

    # Structural AST body checks (only if not yet contradicted/resolved by guards/envvars/generic checks)
    has_decisive_ev = any(
        ev.evidence_type in {"ast_explicit_rejection", "envvar_read", "typing_assertion", "source_symbol_match"}
        for ev in evidence
    )
    if not has_decisive_ev:
        st_ev, st_unc = _collect_structural_ast_evidence(
            req, facts, primary_syms, secondary_syms, structural_candidates
        )
        evidence.extend(st_ev)
        uncertainties.extend(st_unc)

    if facts.skipped_files:
        uncertainties.append(
            f"Incomplete baseline inspection: {len(facts.skipped_files)} tracked file(s) skipped due to safety/size/syntax limits."
        )

    # Record honest uncertainty when an existing symbol matched superficially without AST proof of absence
    if not evidence and matched_symbols:
        uncertainties.append(
            f"Matched baseline symbols {[s.qualname for s in matched_symbols[:3]]} do not show missing parameter/hook or structural mismatch via static AST alone."
        )

    novel_weight = sum(e.weight for e in evidence if e.supports_status == "novel")
    impl_weight = sum(e.weight for e in evidence if e.supports_status == "already_implemented")
    changelog_hits = facts.changelog_by_issue.get(req.issue_number, [])
    has_changelog_only = bool(changelog_hits) and not any(
        e.supports_status == "already_implemented" and e.evidence_type != "changelog_issue_ref"
        for e in evidence
    )
    if has_changelog_only:
        uncertainties.append(
            "Issue number appears in changelog without corroborated source/typing implementation of all requested behaviors."
        )

    novelty_status: NoveltyStatus
    score: float
    has_symbol_backed_evidence = any(
        e.evidence_type
        in {
            "ast_behavior_pattern",
            "ast_explicit_rejection",
            "source_symbol_match",
            "source_parameter_match",
            "missing_symbol_or_hook",
            "typing_assertion",
        }
        for e in evidence
    )
    if not evidence or (
        not matched_symbols
        and not req.requested_envvars
        and not req.requested_placeholders
        and not has_symbol_backed_evidence
    ):
        novelty_status = "uncertain"
        score = 0.25
        uncertainties.append(
            "Insufficient baseline symbol/behavior evidence; absence of keyword alone does not establish novelty."
        )
        rationale = "Insufficient corroborated baseline evidence to establish novelty or existing support."
    elif has_changelog_only:
        novelty_status = "uncertain"
        score = 0.40
        rationale = (
            "Changelog references issue number without corroborating source/test evidence; "
            "conflicting signals remain uncertain."
        )
    elif impl_weight >= 0.75 and novel_weight == 0.0:
        novelty_status = "already_implemented"
        score = round(min(0.95, 0.55 + 0.15 * impl_weight), 2)
        rationale = "Corroborated by baseline source/typing/changelog evidence showing capability is already shipped."
    elif impl_weight >= 0.45 and novel_weight >= 0.55:
        novelty_status = "partially_implemented"
        score = 0.50
        uncertainties.append(
            "Baseline contains both implemented related pieces and unimplemented requested extensions."
        )
        rationale = "Mixed evidence: related parameter/base exists, while specific requested behavior remains unimplemented or conflicted."
    elif novel_weight >= 0.60 and impl_weight < 0.45:
        novelty_status = "novel"
        score = round(min(0.95, 0.45 + 0.20 * novel_weight), 2)
        rationale = "Tracked baseline source/AST structures/guards inspected; requested capability is confirmed absent at the pinned commit."
    else:
        novelty_status = "uncertain"
        score = 0.45
        uncertainties.append("Evidence strength below decisive novelty threshold.")
        rationale = "Available static signals remain inconclusive."

    behavior_results: list[BehaviorNoveltyResult] = []
    ev_types = sorted({e.evidence_type for e in evidence})
    for beh in req.behaviors:
        behavior_results.append(
            BehaviorNoveltyResult(
                behavior_id=beh.behavior_id,
                statement=beh.statement,
                status=novelty_status,
                supporting_evidence_types=ev_types[:6],
                note=f"Evaluated against baseline via {beh.source_kind} clause.",
            )
        )

    evidence.sort(key=lambda e: (e.file_path, e.line_start or 0, e.evidence_type))
    dedup_uncertainties = list(dict.fromkeys(uncertainties))
    return NoveltyAssessment(
        candidate_id=req.candidate_id,
        issue_number=req.issue_number,
        baseline_head_sha=baseline_head_sha,
        novelty_status=novelty_status,
        assessment_score=score,
        behavior_assessments=behavior_results,
        evidence=evidence,
        uncertainties=dedup_uncertainties,
        rationale=rationale,
    )
