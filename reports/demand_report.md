# Developer Demand Mining Report v1 — `pallets/click`

> [!IMPORTANT]
> Classification and scoring are deterministic heuristics; novelty and feasibility statuses remain `pending` until Engine 03 verification. Community reactions/comments do not imply technical validity.

## 1. Provenance & Baseline Binding

- **GitHub Repository**: `pallets/click`
- **Local Repository Name**: `click`
- **Pinned Baseline HEAD**: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Snapshot Fingerprint (SHA-256)**: `4117b39e1c77d85bf5ec2a115a2361475009c1a69679454657b5d2768de93705`

## 2. Collection & Classification Summary

| Metric | Value |
| --- | ---: |
| Non-PR Issues Processed | 72 |
| Pull Requests Excluded | 428 |
| Feature/Enhancement Candidates Accepted | 0 |
| Requirements Rejected / Excluded | 72 |
| Near-Duplicate Relationships Preserved | 0 |
| Exact Duplicates Rejected | 0 |

### Category Breakdown

- `ambiguous`: 31
- `bug_fix`: 29
- `documentation`: 9
- `maintenance`: 3

## 3. Ranked Feature Candidates (`novelty=pending`, `feasibility=pending`)

_No feature or enhancement candidates accepted._

## 4. Rejected / Excluded / Ambiguous Requirements

| Issue | Category | Rejection Reason | Title |
| ---: | --- | --- | --- |
| #3416 | `ambiguous` | `ambiguous_requires_human_review` | _pipepager mis-detects raw-mode flag, enabling color from any 'r'/'R' substring in $LESS or filename args |
| #3417 | `ambiguous` | `ambiguous_requires_human_review` | _pipepager mis-detects raw-mode flag, enabling color from any 'r'/'R' substring in $LESS or filename args |
| #3458 | `ambiguous` | `ambiguous_requires_human_review` | 'get_parameter_source()' returns 'None' in 8.4.0 |
| #3476 | `ambiguous` | `ambiguous_requires_human_review` | 'test_flag_group_competition_duplicate_option_name' relies on '-Werror' |
| #3481 | `ambiguous` | `ambiguous_requires_human_review` | Remove Python 2 utilities and little used utilities |
| #3501 | `ambiguous` | `ambiguous_requires_human_review` | 'isolated_filesystem()' is not thread safe |
| #3571 | `ambiguous` | `ambiguous_requires_human_review` | 'click.progressbar' doesn't show full completion when using 'show_pos=True' combined with 'update_min_steps' |
| #3628 | `ambiguous` | `ambiguous_requires_human_review` | Native colorized help text |
| #3662 | `ambiguous` | `ambiguous_requires_human_review` | 8.4.x: prompt/confirm(err=True) leaks prompt tail and CliRunner reply echo to stdout on Windows |
| #3700 | `ambiguous` | `ambiguous_requires_human_review` | Deprecate 'isolated_filesystem()' |
| #3718 | `ambiguous` | `ambiguous_requires_human_review` | AI junk |
| #3759 | `ambiguous` | `ambiguous_requires_human_review` | AI junk |
| #3760 | `ambiguous` | `ambiguous_requires_human_review` | AI junk |
| #3786 | `ambiguous` | `ambiguous_requires_human_review` | release 8.5.0 |
| #3788 | `ambiguous` | `ambiguous_requires_human_review` | support @click.argument(hidden=True) |
| #3824 | `ambiguous` | `ambiguous_requires_human_review` | [rejected AI] Atomic 'open_file': path-based 'chmod' can follow a symlink, and a failed 'chmod' leaks the fd |
| #3831 | `ambiguous` | `ambiguous_requires_human_review` | Nightly "Stress" jobs run the normal test suite; the stress tests never execute |
| #3832 | `ambiguous` | `ambiguous_requires_human_review` | Terminal escape-sequence injection in error messages |
| #3838 | `ambiguous` | `ambiguous_requires_human_review` | [rejected AI] Literal mutable default silently accumulates mutations across CliRunner.invoke() calls with a pass-thro... |
| #3875 | `ambiguous` | `ambiguous_requires_human_review` | [rejected AI] test permission probe please ignore |
| #3885 | `ambiguous` | `ambiguous_requires_human_review` | Click shell completion can trigger parameter callbacks unexpectedly |
| #3887 | `ambiguous` | `ambiguous_requires_human_review` | ANSI escape codes break style() |
| #3888 | `ambiguous` | `ambiguous_requires_human_review` | use the path_type to perform the other click.Path checks |
| #3890 | `ambiguous` | `ambiguous_requires_human_review` | [rejected AI] Test explicit envvar list priority when multiple names are set |
| #3904 | `ambiguous` | `ambiguous_requires_human_review` | [rejected AI] 'IntRange'/'INT'/'FLOAT' leak 'TypeError' and 'OverflowError' instead of refusing with 'BadParameter' |
| #3907 | `ambiguous` | `ambiguous_requires_human_review` | Release 8.5.1 |
| #3925 | `ambiguous` | `ambiguous_requires_human_review` | [rejected AI] Accidental test issue (please ignore/delete) |
| #3926 | `ambiguous` | `ambiguous_requires_human_review` | [rejected AI] __probe__ |
| #3930 | `ambiguous` | `ambiguous_requires_human_review` | Cleanups for 9.0 |
| #3931 | `ambiguous` | `ambiguous_requires_human_review` | Move from sphinx pallets theme owning click:example and click:run to separate package |
| #3932 | `ambiguous` | `ambiguous_requires_human_review` | Release 9.0 |
| #3449 | `bug_fix` | `excluded_category:bug_fix` | "I/O operation on closed file" error with CliRunner and echo_via_pager under 8.4 |
| #3487 | `bug_fix` | `excluded_category:bug_fix` | Echoing empty bytes or bytearray raises TypeError |
| #3497 | `bug_fix` | `excluded_category:bug_fix` | heyy their |
| #3502 | `bug_fix` | `excluded_category:bug_fix` | fish completion is broken in 8.4.1 |
| #3547 | `bug_fix` | `excluded_category:bug_fix` | FloatRange with clamp=True returns int when the boundary was given as an int |
| #3572 | `bug_fix` | `excluded_category:bug_fix` | ANSI codes not stripped from click.confirm after upgrading to click 8.4 |
| #3652 | `bug_fix` | `excluded_category:bug_fix` | Automatically append ellipsis ('...') to metavars when 'multiple=True' in options |
| #3702 | `bug_fix` | `excluded_category:bug_fix` | confirmation_prompt with a non-empty default loops forever (default can never be confirmed) |
| #3716 | `bug_fix` | `excluded_category:bug_fix` | AI junk |
| #3731 | `bug_fix` | `excluded_category:bug_fix` | echo_via_pager on Windows fails with WinError 32, masking a TypeError from writing str to a binary temp file (8.4.0 r... |
| #3732 | `bug_fix` | `excluded_category:bug_fix` | echo_via_pager broken on Windows since 8.4.0 |
| #3802 | `bug_fix` | `excluded_category:bug_fix` | 'KeyboardInterrupt' during 'click.prompt()' can race |
| #3840 | `bug_fix` | `excluded_category:bug_fix` | 'click.edit' on Windows throws WinError 14001 or 87 |
| #3841 | `bug_fix` | `excluded_category:bug_fix` | [rejected AI] count=True ignores non-zero default when counting flags |
| #3843 | `bug_fix` | `excluded_category:bug_fix` | [rejected AI] Envvar for multiple=True + nargs>1 silently drops incomplete trailing tokens |
| #3846 | `bug_fix` | `excluded_category:bug_fix` | [rejected AI] 'BOOL' raises 'AttributeError' on numeric input since 8.2.2 |
| #3879 | `bug_fix` | `excluded_category:bug_fix` | [rejected AI] Case-insensitive Choice completion misses Unicode case-folding matches |
| #3881 | `bug_fix` | `excluded_category:bug_fix` | [rejected AI] click.Path.to_info_dict() and PathInfoDict omit resolve_path and executable |
| #3891 | `bug_fix` | `excluded_category:bug_fix` | [rejected AI] 'wrap_text' collapses paragraphs into a single line when blank lines contain whitespace |
| #3892 | `bug_fix` | `excluded_category:bug_fix` | [rejected AI] 'HelpFormatter.write_dl': raises 'TypeError: Expected two columns for definition list' on empty sequence |
| #3893 | `bug_fix` | `excluded_category:bug_fix` | [rejected AI] 'click.Path.to_info_dict()' omits 'executable' and 'resolve_path' configurations |
| #3894 | `bug_fix` | `excluded_category:bug_fix` | [rejected AI] Short options with attached '=' (e.g. '-u=admin') corrupt the parsed value to include the '=' sign |
| #3895 | `bug_fix` | `excluded_category:bug_fix` | [rejected AI] 'Choice.shell_complete' Unicode case-folding mismatch under 'case_sensitive=False' |
| #3903 | `bug_fix` | `excluded_category:bug_fix` | Atomic file writes replace the original file when the context exits with an exception |
| #3914 | `bug_fix` | `excluded_category:bug_fix` | 'show_envvar=True' Drops Environment Variable from Error Messages When Using 'auto_envvar_prefix' |
| #3915 | `bug_fix` | `excluded_category:bug_fix` | PowerShell completion mangles Windows paths: arguments are split with POSIX rules |
| #3922 | `bug_fix` | `excluded_category:bug_fix` | [rejected AI] PowerShell completion breaks when a completion value contains newlines |
| #3923 | `bug_fix` | `excluded_category:bug_fix` | [rejected AI] Choice fails with unhashable choices such as dataclasses |
| #3928 | `bug_fix` | `excluded_category:bug_fix` | issues with variadics and optional arguments after them |
| #3435 | `documentation` | `excluded_category:documentation` | Release 8.4.0 |
| #3489 | `documentation` | `excluded_category:documentation` | Advanced Patterns example uses Python 2 'urllib.urlopen' |
| #3612 | `documentation` | `excluded_category:documentation` | Release 8.4.2 |
| #3696 | `documentation` | `excluded_category:documentation` | Increasing utilities quality and documentation |
| #3756 | `documentation` | `excluded_category:documentation` | Unable to view documentation of released versions |
| #3766 | `documentation` | `excluded_category:documentation` | docs/contributing.md describes .github/workflows/test-flask.yaml, which was removed in 97b300c |
| #3882 | `documentation` | `excluded_category:documentation` | Support redirecting '--help' to a man page |
| #3886 | `documentation` | `excluded_category:documentation` | Prevent Click from terminating when less is interrupted |
| #3927 | `documentation` | `excluded_category:documentation` | Document about optional argument before variadatics |
| #3740 | `maintenance` | `excluded_category:maintenance` | [Bug] On Windows, get_pager_file returns a typing.BinaryIO object NOT typing.TextIO |
| #3822 | `maintenance` | `excluded_category:maintenance` | 'click.Path' should be generic on 'path_type' |
| #3847 | `maintenance` | `excluded_category:maintenance` | More private utilities that need to be marked and public api deprecated |
