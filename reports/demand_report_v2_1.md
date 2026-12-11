# Developer Demand Mining Report v1 — `pallets/click`

> [!IMPORTANT]
> Classification and scoring are deterministic heuristics (heuristic confidence is not a calibrated probability); novelty and feasibility statuses remain `pending` until Engine 03 verification. Community reactions/comments do not imply technical validity.

## 1. Provenance, Baseline & Classifier Versioning

- **GitHub Repository**: `pallets/click`
- **Local Repository Name**: `click`
- **Pinned Baseline HEAD**: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Snapshot Fingerprint (SHA-256)**: `4117b39e1c77d85bf5ec2a115a2361475009c1a69679454657b5d2768de93705`
- **Classifier**: `2.1.0` (`deterministic-multi-signal-v2.1`, threshold=0.60, config=`f6f74eb3abcf...`)

## 2. Collection, Intent & Disposition Summary

| Metric | Value |
| --- | ---: |
| Non-PR Issues Processed | 72 |
| Pull Requests Excluded | 428 |
| Accepted Candidates (`accepted`) | 4 |
| Review Required (`review_required`) | 2 |
| Rejected Requirements (`rejected`) | 66 |
| Near-Duplicate Relationships Preserved | 0 |
| Exact Duplicates Rejected | 0 |

### Intent Category Breakdown

- `ambiguous`: 21
- `bug_fix`: 30
- `documentation`: 6
- `enhancement`: 3
- `feature_request`: 1
- `maintenance`: 11

### 3-Way Disposition Breakdown

- `accepted`: 4
- `review_required`: 2
- `rejected`: 66

## 3. Ranked Feature Candidates (`accepted`, `novelty=pending`, `feasibility=pending`)

| Candidate ID | Issue | Intent | Score | Near-Dup Links | Title |
| --- | ---: | --- | ---: | ---: | --- |
| `cand-pallets-click-3882` | #3882 | `enhancement` (0.80) | 73.55 | 0 | Support redirecting '--help' to a man page |
| `cand-pallets-click-3788` | #3788 | `enhancement` (0.80) | 68.45 | 0 | support @click.argument(hidden=True) |
| `cand-pallets-click-3628` | #3628 | `feature_request` (0.80) | 61.85 | 0 | Native colorized help text |
| `cand-pallets-click-3888` | #3888 | `enhancement` (0.70) | 56.15 | 0 | use the path_type to perform the other click.Path checks |

## 4. Review-Required Requirements (`review_required`)

| Issue | Intent | Score | Disposition Reason | Title |
| ---: | --- | ---: | --- | --- |
| #3822 | `ambiguous` (0.35) | 80.40 | `ambiguous_feature_or_triage_requires_review` | 'click.Path' should be generic on 'path_type' |
| #3497 | `ambiguous` (0.25) | 46.25 | `ambiguous_feature_or_triage_requires_review` | heyy their |

## 5. Rejected / Excluded Requirements (`rejected`)

| Issue | Intent | Rejection Reason | Title |
| ---: | --- | --- | --- |
| #3458 | `ambiguous` | `ambiguous_insufficient_signals` | 'get_parameter_source()' returns 'None' in 8.4.0 |
| #3547 | `ambiguous` | `ambiguous_insufficient_signals` | FloatRange with clamp=True returns int when the boundary was given as an int |
| #3572 | `ambiguous` | `ambiguous_insufficient_signals` | ANSI codes not stripped from click.confirm after upgrading to click 8.4 |
| #3652 | `ambiguous` | `ambiguous_insufficient_signals` | Automatically append ellipsis ('...') to metavars when 'multiple=True' in options |
| #3662 | `ambiguous` | `ambiguous_insufficient_signals` | 8.4.x: prompt/confirm(err=True) leaks prompt tail and CliRunner reply echo to stdout on Windows |
| #3740 | `ambiguous` | `ambiguous_insufficient_signals` | [Bug] On Windows, get_pager_file returns a typing.BinaryIO object NOT typing.TextIO |
| #3847 | `ambiguous` | `ambiguous_insufficient_signals` | More private utilities that need to be marked and public api deprecated |
| #3416 | `bug_fix` | `definitive_rejection_label:rejected AI` | _pipepager mis-detects raw-mode flag, enabling color from any 'r'/'R' substring in $LESS or filename args |
| #3417 | `bug_fix` | `definitive_rejection_label:rejected AI` | _pipepager mis-detects raw-mode flag, enabling color from any 'r'/'R' substring in $LESS or filename args |
| #3702 | `ambiguous` | `definitive_rejection_label:rejected AI` | confirmation_prompt with a non-empty default loops forever (default can never be confirmed) |
| #3716 | `ambiguous` | `definitive_rejection_label:rejected AI` | AI junk |
| #3718 | `ambiguous` | `definitive_rejection_label:rejected AI` | AI junk |
| #3731 | `bug_fix` | `definitive_rejection_label:rejected AI` | echo_via_pager on Windows fails with WinError 32, masking a TypeError from writing str to a binary temp file (8.4.0 r... |
| #3759 | `ambiguous` | `definitive_rejection_label:rejected AI` | AI junk |
| #3760 | `ambiguous` | `definitive_rejection_label:rejected AI` | AI junk |
| #3766 | `documentation` | `definitive_rejection_label:rejected AI` | docs/contributing.md describes .github/workflows/test-flask.yaml, which was removed in 97b300c |
| #3824 | `bug_fix` | `definitive_rejection_label:rejected AI` | [rejected AI] Atomic 'open_file': path-based 'chmod' can follow a symlink, and a failed 'chmod' leaks the fd |
| #3838 | `ambiguous` | `definitive_rejection_label:rejected AI` | [rejected AI] Literal mutable default silently accumulates mutations across CliRunner.invoke() calls with a pass-thro... |
| #3841 | `ambiguous` | `definitive_rejection_label:rejected AI` | [rejected AI] count=True ignores non-zero default when counting flags |
| #3843 | `bug_fix` | `definitive_rejection_label:rejected AI` | [rejected AI] Envvar for multiple=True + nargs>1 silently drops incomplete trailing tokens |
| #3846 | `bug_fix` | `definitive_rejection_label:rejected AI` | [rejected AI] 'BOOL' raises 'AttributeError' on numeric input since 8.2.2 |
| #3879 | `bug_fix` | `definitive_rejection_label:rejected AI` | [rejected AI] Case-insensitive Choice completion misses Unicode case-folding matches |
| #3881 | `ambiguous` | `definitive_rejection_label:rejected AI` | [rejected AI] click.Path.to_info_dict() and PathInfoDict omit resolve_path and executable |
| #3890 | `ambiguous` | `definitive_rejection_label:rejected AI` | [rejected AI] Test explicit envvar list priority when multiple names are set |
| #3891 | `bug_fix` | `definitive_rejection_label:rejected AI` | [rejected AI] 'wrap_text' collapses paragraphs into a single line when blank lines contain whitespace |
| #3892 | `bug_fix` | `definitive_rejection_label:rejected AI` | [rejected AI] 'HelpFormatter.write_dl': raises 'TypeError: Expected two columns for definition list' on empty sequence |
| #3893 | `bug_fix` | `definitive_rejection_label:rejected AI` | [rejected AI] 'click.Path.to_info_dict()' omits 'executable' and 'resolve_path' configurations |
| #3894 | `bug_fix` | `definitive_rejection_label:rejected AI` | [rejected AI] Short options with attached '=' (e.g. '-u=admin') corrupt the parsed value to include the '=' sign |
| #3895 | `bug_fix` | `definitive_rejection_label:rejected AI` | [rejected AI] 'Choice.shell_complete' Unicode case-folding mismatch under 'case_sensitive=False' |
| #3904 | `bug_fix` | `definitive_rejection_label:rejected AI` | [rejected AI] 'IntRange'/'INT'/'FLOAT' leak 'TypeError' and 'OverflowError' instead of refusing with 'BadParameter' |
| #3922 | `bug_fix` | `definitive_rejection_label:rejected AI` | [rejected AI] PowerShell completion breaks when a completion value contains newlines |
| #3923 | `bug_fix` | `definitive_rejection_label:rejected AI` | [rejected AI] Choice fails with unhashable choices such as dataclasses |
| #3925 | `ambiguous` | `definitive_rejection_label:rejected AI` | [rejected AI] Accidental test issue (please ignore/delete) |
| #3926 | `ambiguous` | `definitive_rejection_label:rejected AI` | [rejected AI] __probe__ |
| #3875 | `ambiguous` | `definitive_rejection_title_marker` | [rejected AI] test permission probe please ignore |
| #3449 | `bug_fix` | `excluded_category:bug_fix` | "I/O operation on closed file" error with CliRunner and echo_via_pager under 8.4 |
| #3487 | `bug_fix` | `excluded_category:bug_fix` | Echoing empty bytes or bytearray raises TypeError |
| #3501 | `bug_fix` | `excluded_category:bug_fix` | 'isolated_filesystem()' is not thread safe |
| #3502 | `bug_fix` | `excluded_category:bug_fix` | fish completion is broken in 8.4.1 |
| #3571 | `bug_fix` | `excluded_category:bug_fix` | 'click.progressbar' doesn't show full completion when using 'show_pos=True' combined with 'update_min_steps' |
| #3732 | `bug_fix` | `excluded_category:bug_fix` | echo_via_pager broken on Windows since 8.4.0 |
| #3802 | `bug_fix` | `excluded_category:bug_fix` | 'KeyboardInterrupt' during 'click.prompt()' can race |
| #3832 | `bug_fix` | `excluded_category:bug_fix` | Terminal escape-sequence injection in error messages |
| #3840 | `bug_fix` | `excluded_category:bug_fix` | 'click.edit' on Windows throws WinError 14001 or 87 |
| #3885 | `bug_fix` | `excluded_category:bug_fix` | Click shell completion can trigger parameter callbacks unexpectedly |
| #3887 | `bug_fix` | `excluded_category:bug_fix` | ANSI escape codes break style() |
| #3903 | `bug_fix` | `excluded_category:bug_fix` | Atomic file writes replace the original file when the context exits with an exception |
| #3914 | `bug_fix` | `excluded_category:bug_fix` | 'show_envvar=True' Drops Environment Variable from Error Messages When Using 'auto_envvar_prefix' |
| #3915 | `bug_fix` | `excluded_category:bug_fix` | PowerShell completion mangles Windows paths: arguments are split with POSIX rules |
| #3928 | `bug_fix` | `excluded_category:bug_fix` | issues with variadics and optional arguments after them |
| #3489 | `documentation` | `excluded_category:documentation` | Advanced Patterns example uses Python 2 'urllib.urlopen' |
| #3696 | `documentation` | `excluded_category:documentation` | Increasing utilities quality and documentation |
| #3756 | `documentation` | `excluded_category:documentation` | Unable to view documentation of released versions |
| #3886 | `documentation` | `excluded_category:documentation` | Prevent Click from terminating when less is interrupted |
| #3927 | `documentation` | `excluded_category:documentation` | Document about optional argument before variadatics |
| #3435 | `maintenance` | `excluded_category:maintenance` | Release 8.4.0 |
| #3476 | `maintenance` | `excluded_category:maintenance` | 'test_flag_group_competition_duplicate_option_name' relies on '-Werror' |
| #3481 | `maintenance` | `excluded_category:maintenance` | Remove Python 2 utilities and little used utilities |
| #3612 | `maintenance` | `excluded_category:maintenance` | Release 8.4.2 |
| #3700 | `maintenance` | `excluded_category:maintenance` | Deprecate 'isolated_filesystem()' |
| #3786 | `maintenance` | `excluded_category:maintenance` | release 8.5.0 |
| #3831 | `maintenance` | `excluded_category:maintenance` | Nightly "Stress" jobs run the normal test suite; the stress tests never execute |
| #3907 | `maintenance` | `excluded_category:maintenance` | Release 8.5.1 |
| #3930 | `maintenance` | `excluded_category:maintenance` | Cleanups for 9.0 |
| #3931 | `maintenance` | `excluded_category:maintenance` | Move from sphinx pallets theme owning click:example and click:run to separate package |
| #3932 | `maintenance` | `excluded_category:maintenance` | Release 9.0 |
