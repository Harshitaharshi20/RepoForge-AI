# Developer Demand Mining Report v1 — `pallets/click`

> [!IMPORTANT]
> Classification and scoring are deterministic heuristics (heuristic confidence is not a calibrated probability); novelty and feasibility statuses remain `pending` until Engine 03 verification. Community reactions/comments do not imply technical validity.

## 1. Provenance, Baseline & Classifier Versioning

- **GitHub Repository**: `pallets/click`
- **Local Repository Name**: `click`
- **Pinned Baseline HEAD**: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Snapshot Fingerprint (SHA-256)**: `464ad4b12521b7a8f42267f7790f665a5fac9b6b515b1b05d871ef4859732c53`
- **Classifier**: `2.1.0` (`deterministic-multi-signal-v2.1`, threshold=0.60, config=`f6f74eb3abcf...`)

## 2. Collection, Intent & Disposition Summary

| Metric | Value |
| --- | ---: |
| Non-PR Issues Processed | 76 |
| Pull Requests Excluded | 0 |
| Accepted Candidates (`accepted`) | 3 |
| Review Required (`review_required`) | 15 |
| Rejected Requirements (`rejected`) | 58 |
| Near-Duplicate Relationships Preserved | 0 |
| Exact Duplicates Rejected | 0 |

### Intent Category Breakdown

- `ambiguous`: 38
- `bug_fix`: 14
- `documentation`: 9
- `enhancement`: 11
- `feature_request`: 1
- `maintenance`: 3

### 3-Way Disposition Breakdown

- `accepted`: 3
- `review_required`: 15
- `rejected`: 58

## 3. Ranked Feature Candidates (`accepted`, `novelty=pending`, `feasibility=pending`)

| Candidate ID | Issue | Intent | Score | Near-Dup Links | Title |
| --- | ---: | --- | ---: | ---: | --- |
| `cand-pallets-click-2771` | #2771 | `enhancement` (0.80) | 91.70 | 0 | Allow 'nargs=-1' in options with a non-whitespace separator |
| `cand-pallets-click-742` | #742 | `enhancement` (0.80) | 85.75 | 0 | Allow for prohibiting the no-blank way of specifying short option with option argument |
| `cand-pallets-click-3022` | #3022 | `enhancement` (0.80) | 77.30 | 0 | Support 'FORCE_COLOR' and 'NO_COLOR' environment variables |

## 4. Review-Required Requirements (`review_required`)

| Issue | Intent | Score | Disposition Reason | Title |
| ---: | --- | ---: | --- | --- |
| #2679 | `enhancement` (0.45) | 82.40 | `feature_below_acceptance_threshold:0.45` | Allow Hiding of Range Values for IntRange Option in --help |
| #2683 | `feature_request` (0.55) | 81.00 | `feature_below_acceptance_threshold:0.55` | feature: allow substituting command_path in command help and epilog text |
| #2881 | `enhancement` (0.45) | 79.35 | `feature_below_acceptance_threshold:0.45` | Allow epilog without indentation. |
| #3097 | `ambiguous` (0.35) | 79.10 | `ambiguous_feature_or_triage_requires_review` | WIP: Help page customization low level api |
| #2360 | `ambiguous` (0.35) | 78.20 | `ambiguous_feature_or_triage_requires_review` | [Feature] embedding Click inside asyncio-based apps |
| #2768 | `ambiguous` (0.35) | 78.20 | `ambiguous_feature_or_triage_requires_review` | Unexposed option name is 'None' when the parameter name is not a python identifier |
| #2882 | `enhancement` (0.45) | 73.95 | `feature_below_acceptance_threshold:0.45` | Add help string formatters that don't use escaped characters. |
| #2992 | `enhancement` (0.45) | 72.75 | `feature_below_acceptance_threshold:0.45` | Add output of get_usage() to get_info_dict() |
| #1428 | `enhancement` (0.45) | 69.55 | `feature_below_acceptance_threshold:0.45` | allow checking for path non-existance |
| #3036 | `enhancement` (0.45) | 69.30 | `feature_below_acceptance_threshold:0.45` | Add support for 'set' and 'frozenset' (and 'dict'?) as native Click types |
| #3077 | `ambiguous` (0.33) | 59.90 | `ambiguous_feature_or_triage_requires_review` | Add glossary of terms to click reference docs |
| #3406 | `ambiguous` (0.35) | 59.65 | `ambiguous_feature_or_triage_requires_review` | Migrate sentinels to use Python 3.15's PEP 661 'sentinel' built-in with typing_extensions backport |
| #2917 | `enhancement` (0.45) | 57.65 | `feature_below_acceptance_threshold:0.45` | Add e2e completion testing |
| #3081 | `ambiguous` (0.33) | 56.95 | `ambiguous_feature_or_triage_requires_review` | Add Screenshot workflow |
| #2783 | `enhancement` (0.45) | 42.75 | `feature_below_acceptance_threshold:0.45` | Allow attaching dynamic parameters to contexts |

## 5. Rejected / Excluded Requirements (`rejected`)

| Issue | Intent | Rejection Reason | Title |
| ---: | --- | --- | --- |
| #304 | `ambiguous` | `ambiguous_insufficient_signals` | Should prompts work when the input file is stdin? |
| #373 | `ambiguous` | `ambiguous_insufficient_signals` | Equivalent of argparse's add_argument_group, help sections |
| #473 | `ambiguous` | `ambiguous_insufficient_signals` | The leftover arguments are empty in Click 6.0 Context |
| #531 | `ambiguous` | `ambiguous_insufficient_signals` | customizable augment_usage_errors |
| #561 | `ambiguous` | `ambiguous_insufficient_signals` | [Feature] Add Custom Formatter System |
| #590 | `ambiguous` | `ambiguous_insufficient_signals` | Click Processing Pipeline Rewrite |
| #730 | `ambiguous` | `ambiguous_insufficient_signals` | [Feature] Allow client to specify declaration order for parameter-handling precedence |
| #928 | `ambiguous` | `ambiguous_insufficient_signals` | dynamic choice options |
| #944 | `ambiguous` | `ambiguous_insufficient_signals` | [Feature] Color support for Exceptions |
| #1269 | `ambiguous` | `ambiguous_insufficient_signals` | Chained command with argument and option results in "No such command" |
| #1279 | `ambiguous` | `ambiguous_insufficient_signals` | provide access to a normalized list of args that will result in the same params |
| #1322 | `ambiguous` | `ambiguous_insufficient_signals` | Subcommands prefixed with a forward slash are seemingly ignored |
| #1378 | `ambiguous` | `ambiguous_insufficient_signals` | Feature to only update atomic file when changed |
| #1574 | `ambiguous` | `ambiguous_insufficient_signals` | Context.params isn't setup in the MultiCommand.list_commands method |
| #1997 | `ambiguous` | `ambiguous_insufficient_signals` | Testing output is dependent on terminal width |
| #2033 | `ambiguous` | `ambiguous_insufficient_signals` | [Feature] Basic 'async' support |
| #2184 | `ambiguous` | `ambiguous_insufficient_signals` | Click option completion callback doesn't have access to context.params for parsed values of already typed arguments. |
| #2361 | `ambiguous` | `ambiguous_insufficient_signals` | [Feature] for embedding Click with custom stdout/stderr instances |
| #2493 | `ambiguous` | `ambiguous_insufficient_signals` | Make 'click.Context' generic for 'obj' |
| #2614 | `ambiguous` | `ambiguous_insufficient_signals` | Click evaluates default callbacks during tab-completion |
| #2706 | `ambiguous` | `ambiguous_insufficient_signals` | Better i18n with gettext: use class-based API |
| #2740 | `ambiguous` | `ambiguous_insufficient_signals` | Display exception notes when raising 'ClickException' |
| #2778 | `ambiguous` | `ambiguous_insufficient_signals` | Indicate multiple use options in help |
| #2786 | `ambiguous` | `ambiguous_insufficient_signals` | Multi-value options override the value returned from 'callback' when not all specified |
| #2801 | `ambiguous` | `ambiguous_insufficient_signals` | Invoking a command does not fail on missing arguments |
| #2824 | `ambiguous` | `ambiguous_insufficient_signals` | Opinion: Arguments should not be required for Variadics |
| #3010 | `ambiguous` | `ambiguous_insufficient_signals` | Impossible to get single newlines in help text |
| #3016 | `ambiguous` | `ambiguous_insufficient_signals` | Improve text wrapping |
| #3089 | `ambiguous` | `ambiguous_insufficient_signals` | Help (--help) page customization high level design |
| #3154 | `ambiguous` | `ambiguous_insufficient_signals` | Click 9.0 |
| #3652 | `ambiguous` | `ambiguous_insufficient_signals` | Automatically append ellipsis ('...') to metavars when 'multiple=True' in options |
| #3847 | `ambiguous` | `ambiguous_insufficient_signals` | More private utilities that need to be marked and public api deprecated |
| #680 | `bug_fix` | `excluded_category:bug_fix` | Subcommand path from a top/root context |
| #1370 | `bug_fix` | `excluded_category:bug_fix` | click.confirm fails when piping input |
| #2303 | `bug_fix` | `excluded_category:bug_fix` | Context different in 'click.pass_context'  and 'shell_complete' |
| #2402 | `bug_fix` | `excluded_category:bug_fix` | resolve_command fails if cmd is None |
| #2429 | `bug_fix` | `excluded_category:bug_fix` | for argument type File, 'lazy' does not work on Windows |
| #2645 | `bug_fix` | `excluded_category:bug_fix` | Eager open/close of a LazyFile for error handling can make fifo reading fail |
| #2753 | `bug_fix` | `excluded_category:bug_fix` | get_parameter_source does not work with invoke or forward |
| #2847 | `bug_fix` | `excluded_category:bug_fix` | Long option completion with = broken |
| #2853 | `bug_fix` | `excluded_category:bug_fix` | The call stack is displayed when an exception is returned when an invalid parameter is displayed during command line... |
| #2875 | `bug_fix` | `excluded_category:bug_fix` | Method used to build prompts under the hood does not allow for full format customization |
| #3840 | `bug_fix` | `excluded_category:bug_fix` | 'click.edit' on Windows throws WinError 14001 or 87 |
| #3914 | `bug_fix` | `excluded_category:bug_fix` | 'show_envvar=True' Drops Environment Variable from Error Messages When Using 'auto_envvar_prefix' |
| #3915 | `bug_fix` | `excluded_category:bug_fix` | PowerShell completion mangles Windows paths: arguments are split with POSIX rules |
| #3928 | `bug_fix` | `excluded_category:bug_fix` | issues with variadics and optional arguments after them |
| #2154 | `documentation` | `excluded_category:documentation` | xdg-open zombie process remains by default in WSL2 after click.launch() |
| #2299 | `documentation` | `excluded_category:documentation` | missing documentation: testing of shell completion |
| #2823 | `documentation` | `excluded_category:documentation` | Meta Issue for Project Opinions |
| #2834 | `documentation` | `excluded_category:documentation` | Meta Issue for Future Parser Changes |
| #2835 | `documentation` | `excluded_category:documentation` | Document existing parser fully |
| #3076 | `documentation` | `excluded_category:documentation` | Introduction to the command line tutorial |
| #3094 | `documentation` | `excluded_category:documentation` | Document help page generation for maintainers |
| #3696 | `documentation` | `excluded_category:documentation` | Increasing utilities quality and documentation |
| #3927 | `documentation` | `excluded_category:documentation` | Document about optional argument before variadatics |
| #3930 | `maintenance` | `excluded_category:maintenance` | Cleanups for 9.0 |
| #3931 | `maintenance` | `excluded_category:maintenance` | Move from sphinx pallets theme owning click:example and click:run to separate package |
| #3932 | `maintenance` | `excluded_category:maintenance` | Release 9.0 |
