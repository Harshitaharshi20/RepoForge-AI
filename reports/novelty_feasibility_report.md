# Novelty & Feasibility Assessment Report v1 — `pallets/click`

> [!IMPORTANT]
> All novelty and feasibility assessments are deterministic static estimates (`runtime_verified=false`). Assessment scores are uncalibrated rule balances, not statistical probabilities. Issue state does not establish novelty.

## 1. Provenance & Reproducibility

- **GitHub Repository**: `pallets/click`
- **Local Repository Name**: `click`
- **Pinned Baseline HEAD**: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`
- **Assessment Engine**: `1.0.0` (`deterministic-static-novelty-feasibility-v1`, config=`8a8f02778ce0...`)
- **Review-Required Inputs Included**: `True`
- **Verified Source Snapshot Fingerprints**:
  - `4117b39e1c77d85bf5ec2a115a2361475009c1a69679454657b5d2768de93705`
  - `464ad4b12521b7a8f42267f7790f665a5fac9b6b515b1b05d871ef4859732c53`

## 2. Reconciled Assessment Summary

| Metric | Count |
| --- | ---: |
| Raw Candidate Records Loaded | 24 |
| Unique Canonical Candidates | 24 |
| Cross-Snapshot Duplicates Merged | 0 |
| Conflicting Snapshot Descriptions | 0 |
| Eligible (`eligible`) | 4 |
| Review Required (`review_required`) | 15 |
| Excluded (`excluded`) | 5 |

### Breakdown Distributions

- **Novelty**: `{'already_implemented': 1, 'novel': 7, 'partially_implemented': 1, 'uncertain': 15}`
- **Feasibility**: `{'conditional': 4, 'feasible': 4, 'uncertain': 16}`
- **Feature Scope**: `{'documentation': 2, 'enhancement': 12, 'maintenance': 2, 'new_feature': 2, 'uncertain': 6}`
- **Eligibility Outcome**: `{'eligible': 4, 'excluded': 5, 'review_required': 15}`

## 3. Eligible Candidates (Ranked by Diversity Dispersion)

| Rank | Issue | Domain | API Surface | Modules | Tests | Title |
| ---: | ---: | --- | --- | --- | ---: | --- |
| 1 | [#2679](https://github.com/pallets/click/issues/2679) | `help_and_formatting` | `parameter_kwarg:clamp,show_range` | `click.core, click.types` | 8 | Allow Hiding of Range Values for IntRange Option in --help |
| 2 | [#3022](https://github.com/pallets/click/issues/3022) | `terminal_color_and_output` | `environment_variable_config` | `click.termui, click.types, click.utils` | 8 | Support 'FORCE_COLOR' and 'NO_COLOR' environment variables |
| 3 | [#742](https://github.com/pallets/click/issues/742) | `cli_option_and_argument_parsing` | `api_symbol:cmd.py` | `click.core, click.decorators, click.parser` | 8 | Allow for prohibiting the no-blank way of specifying short option with option argu... |
| 4 | [#2683](https://github.com/pallets/click/issues/2683) | `help_and_formatting` | `help_formatter_or_callback` | `click.core, click.testing` | 8 | feature: allow substituting command_path in command help and epilog text |

## 4. Review-Required Candidates

| Issue | Candidate | Novelty | Feasibility | Scope | Domain | Reason | Title |
| ---: | --- | --- | --- | --- | --- | --- | --- |
| #1428 | `cand-pallets-click-1428` | `uncertain` | `uncertain` | `enhancement` | `terminal_color_and_output` | `review_required:uncertain_uncertain_uncertain` | allow checking for path non-existance |
| #2360 | `cand-pallets-click-2360` | `uncertain` | `uncertain` | `uncertain` | `terminal_color_and_output` | `review_required:uncertain_uncertain_uncertain` | [Feature] embedding Click inside asyncio-based apps |
| #2768 | `cand-pallets-click-2768` | `uncertain` | `uncertain` | `uncertain` | `cli_option_and_argument_parsing` | `review_required:uncertain_uncertain_uncertain` | Unexposed option name is 'None' when the parameter name is not a python identifier |
| #2771 | `cand-pallets-click-2771` | `uncertain` | `uncertain` | `enhancement` | `cli_option_and_argument_parsing` | `review_required:uncertain_uncertain_uncertain` | Allow 'nargs=-1' in options with a non-whitespace separator |
| #2783 | `cand-pallets-click-2783` | `uncertain` | `uncertain` | `enhancement` | `cli_option_and_argument_parsing` | `review_required:uncertain_uncertain_uncertain` | Allow attaching dynamic parameters to contexts |
| #2881 | `cand-pallets-click-2881` | `uncertain` | `uncertain` | `enhancement` | `help_and_formatting` | `review_required:uncertain_uncertain_uncertain` | Allow epilog without indentation. |
| #2882 | `cand-pallets-click-2882` | `uncertain` | `uncertain` | `enhancement` | `help_and_formatting` | `review_required:uncertain_uncertain_uncertain` | Add help string formatters that don't use escaped characters. |
| #2992 | `cand-pallets-click-2992` | `uncertain` | `uncertain` | `enhancement` | `help_and_formatting` | `review_required:uncertain_uncertain_uncertain` | Add output of get_usage() to get_info_dict() |
| #3036 | `cand-pallets-click-3036` | `uncertain` | `uncertain` | `enhancement` | `api_introspection_and_types` | `review_required:uncertain_uncertain_uncertain` | Add support for 'set' and 'frozenset' (and 'dict'?) as native Click types |
| #3097 | `cand-pallets-click-3097` | `novel` | `uncertain` | `uncertain` | `terminal_color_and_output` | `review_required:uncertain_novel_uncertain` | WIP: Help page customization low level api |
| #3497 | `cand-pallets-click-3497` | `uncertain` | `uncertain` | `uncertain` | `terminal_color_and_output` | `review_required:uncertain_uncertain_uncertain` | heyy their |
| #3628 | `cand-pallets-click-3628` | `novel` | `conditional` | `new_feature` | `terminal_color_and_output` | `review_required:conditional_or_compatibility_risks` | Native colorized help text |
| #3788 | `cand-pallets-click-3788` | `partially_implemented` | `conditional` | `enhancement` | `cli_option_and_argument_parsing` | `review_required:partially_implemented_requires_scope_isolation` | support @click.argument(hidden=True) |
| #3882 | `cand-pallets-click-3882` | `novel` | `conditional` | `enhancement` | `terminal_color_and_output` | `review_required:conditional_or_compatibility_risks` | Support redirecting '--help' to a man page |
| #3888 | `cand-pallets-click-3888` | `uncertain` | `uncertain` | `uncertain` | `path_type_validation` | `review_required:uncertain_uncertain_uncertain` | use the path_type to perform the other click.Path checks |

## 5. Excluded Candidates

| Issue | Candidate | Novelty | Feasibility | Scope | Domain | Reason | Title |
| ---: | --- | --- | --- | --- | --- | --- | --- |
| #2917 | `cand-pallets-click-2917` | `uncertain` | `uncertain` | `maintenance` | `general_runtime` | `excluded:non_feature_scope:maintenance` | Add e2e completion testing |
| #3077 | `cand-pallets-click-3077` | `uncertain` | `uncertain` | `documentation` | `general_runtime` | `excluded:non_feature_scope:documentation` | Add glossary of terms to click reference docs |
| #3081 | `cand-pallets-click-3081` | `uncertain` | `uncertain` | `documentation` | `general_runtime` | `excluded:non_feature_scope:documentation` | Add Screenshot workflow |
| #3406 | `cand-pallets-click-3406` | `uncertain` | `uncertain` | `maintenance` | `general_runtime` | `excluded:non_feature_scope:maintenance` | Migrate sentinels to use Python 3.15's PEP 661 'sentinel' built-in with typing_extensio... |
| #3822 | `cand-pallets-click-3822` | `already_implemented` | `conditional` | `uncertain` | `terminal_color_and_output` | `excluded:already_implemented_at_baseline` | 'click.Path' should be generic on 'path_type' |

## 6. Diversity Overlap Summary

| Candidate A | Candidate B | Relationship | Similarity | Shared Modules |
| --- | --- | --- | ---: | --- |
| `cand-pallets-click-1428` | `cand-pallets-click-2360` | `shared_infrastructure_only` | 0.22 | `click.core, click.termui` |
| `cand-pallets-click-1428` | `cand-pallets-click-2679` | `shared_infrastructure_only` | 0.28 | `click.core, click.types` |
| `cand-pallets-click-1428` | `cand-pallets-click-2683` | `shared_infrastructure_only` | 0.20 | `click.core` |
| `cand-pallets-click-1428` | `cand-pallets-click-2768` | `shared_infrastructure_only` | 0.19 | `click.core` |
| `cand-pallets-click-1428` | `cand-pallets-click-2771` | `shared_infrastructure_only` | 0.22 | `click.core` |
| `cand-pallets-click-1428` | `cand-pallets-click-2881` | `shared_infrastructure_only` | 0.20 | `click.core` |
| `cand-pallets-click-1428` | `cand-pallets-click-2882` | `shared_infrastructure_only` | 0.25 | `click.core, click.types` |
| `cand-pallets-click-1428` | `cand-pallets-click-2917` | `shared_infrastructure_only` | 0.20 | `click.core` |
| `cand-pallets-click-1428` | `cand-pallets-click-2992` | `shared_infrastructure_only` | 0.22 | `click.core` |
| `cand-pallets-click-1428` | `cand-pallets-click-3022` | `shared_infrastructure_only` | 0.25 | `click.termui, click.types` |
| `cand-pallets-click-1428` | `cand-pallets-click-3036` | `shared_infrastructure_only` | 0.28 | `click.core, click.types` |
| `cand-pallets-click-1428` | `cand-pallets-click-3077` | `shared_infrastructure_only` | 0.22 | `click.core` |
| `cand-pallets-click-1428` | `cand-pallets-click-3097` | `shared_infrastructure_only` | 0.25 | `click.core, click.types` |
| `cand-pallets-click-1428` | `cand-pallets-click-3497` | `shared_infrastructure_only` | 0.22 | `click.termui` |
| `cand-pallets-click-1428` | `cand-pallets-click-3628` | `shared_infrastructure_only` | 0.20 | `click.core` |
| `cand-pallets-click-1428` | `cand-pallets-click-3788` | `shared_infrastructure_only` | 0.22 | `click.core` |
| `cand-pallets-click-1428` | `cand-pallets-click-3822` | `behavioral_overlap` | 0.56 | `click.core, click.termui, click.types` |
| `cand-pallets-click-1428` | `cand-pallets-click-3882` | `shared_infrastructure_only` | 0.28 | `click.core, click.termui` |
| `cand-pallets-click-1428` | `cand-pallets-click-3888` | `shared_infrastructure_only` | 0.22 | `click.types` |
| `cand-pallets-click-1428` | `cand-pallets-click-742` | `shared_infrastructure_only` | 0.18 | `click.core` |
| `cand-pallets-click-2360` | `cand-pallets-click-2679` | `shared_infrastructure_only` | 0.18 | `click.core` |
| `cand-pallets-click-2360` | `cand-pallets-click-2683` | `shared_infrastructure_only` | 0.18 | `click.core` |
| `cand-pallets-click-2360` | `cand-pallets-click-2768` | `shared_infrastructure_only` | 0.27 | `click.core, click.decorators, click.utils` |
| `cand-pallets-click-2360` | `cand-pallets-click-2771` | `shared_infrastructure_only` | 0.19 | `click.core` |
| `cand-pallets-click-2360` | `cand-pallets-click-2881` | `shared_infrastructure_only` | 0.23 | `click.core, click.exceptions` |
| `cand-pallets-click-2360` | `cand-pallets-click-2882` | `shared_infrastructure_only` | 0.18 | `click.core` |
| `cand-pallets-click-2360` | `cand-pallets-click-2917` | `shared_infrastructure_only` | 0.18 | `click.core` |
| `cand-pallets-click-2360` | `cand-pallets-click-2992` | `shared_infrastructure_only` | 0.19 | `click.core` |
| `cand-pallets-click-2360` | `cand-pallets-click-3022` | `shared_infrastructure_only` | 0.22 | `click.termui, click.utils` |
| `cand-pallets-click-2360` | `cand-pallets-click-3036` | `shared_infrastructure_only` | 0.18 | `click.core` |
| `cand-pallets-click-2360` | `cand-pallets-click-3077` | `shared_infrastructure_only` | 0.19 | `click.core` |
| `cand-pallets-click-2360` | `cand-pallets-click-3097` | `behavioral_overlap` | 0.45 | `click.core` |
| `cand-pallets-click-2360` | `cand-pallets-click-3497` | `shared_infrastructure_only` | 0.19 | `click.termui` |
| `cand-pallets-click-2360` | `cand-pallets-click-3628` | `shared_infrastructure_only` | 0.23 | `click.core, click.utils` |
| `cand-pallets-click-2360` | `cand-pallets-click-3788` | `shared_infrastructure_only` | 0.19 | `click.core` |
| `cand-pallets-click-2360` | `cand-pallets-click-3822` | `shared_infrastructure_only` | 0.22 | `click.core, click.termui` |
| `cand-pallets-click-2360` | `cand-pallets-click-3882` | `behavioral_overlap` | 0.45 | `click.core, click.termui` |
| `cand-pallets-click-2360` | `cand-pallets-click-742` | `shared_infrastructure_only` | 0.21 | `click.core, click.decorators` |
| `cand-pallets-click-2679` | `cand-pallets-click-2683` | `shared_infrastructure_only` | 0.22 | `click.core` |
| `cand-pallets-click-2679` | `cand-pallets-click-2768` | `shared_infrastructure_only` | 0.20 | `click.core` |

