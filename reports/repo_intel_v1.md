# Repository Intelligence Report v1 — `click`

> [!IMPORTANT]
> Test-to-source mappings are inferred via static AST and naming heuristics and do NOT represent runtime code coverage.

## 1. Repository Provenance & Integrity Verification

- **Repository Root**: `C:/Users/harsh/RepoForgeAI/target/click`
- **HEAD Commit**: `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1` (`HEAD`)
- **Working Tree Dirty (Before)**: `False`
- **Tracked Files Hashed (SHA-256)**: `179`
- **Integrity Verified**: `True`
- **Verification Detail**: Verified clean read-only integrity: HEAD cf19179e8e2fd54c601378cec9e0d21bb12b6fb1 unchanged, 179 tracked files SHA-256 identical before and after analysis.

## 2. Summary Metrics

| Metric | Value |
| --- | ---: |
| Discovered Packages | 1 |
| Source Modules | 17 |
| Source Lines | 12706 |
| Indexed Symbols | 684 |
| Internal Import Edges | 179 |
| Test Directory `.py` Files | 59 |
| Pytest Test Files | 43 |
| Static Typing Check Files | 12 |
| Indexed Test Cases (`def test_*`) | 568 |
| Heuristic Test-to-Module Mappings | 165 |
| Parse/Read Errors | 0 |

## 3. Project Configuration

- **Config Found**: `True` (pyproject.toml)
- **Version**: `8.5.1`
- **Requires Python**: `>=3.10`
- **Build Backend**: `flit_core.buildapi`
- **Detected Layout**: `src`
- **Source Roots**: `src`
- **Test Paths**: `tests`
- **Typing Check Paths**: `tests/typing`
- **Runtime Dependencies**: `none`
- **Pytest `addopts`**: `-m 'not stress'`
- **Dependency Groups**:
  - `dev`: ruff, tox, tox-uv
  - `docs`: myst-parser, pallets-sphinx-themes, sphinx, sphinx-tabs, sphinxcontrib-log-cabinet
  - `docs-auto`: sphinx-autobuild
  - `gha-update`: gha-update ; python_full_version >= '3.12'
  - `pre-commit`: pre-commit, pre-commit-uv
  - `tests`: pytest
  - `tests-random`: pytest, pytest-randomly, pytest-xdist
  - `typing`: mypy, pyright, pytest

## 4. Source Module Inventory

| Module | Path | Lines | Symbols | Internal Imports | External Roots |
| --- | --- | ---: | ---: | ---: | ---: |
| `click` | `src/click/__init__.py` | 144 | 65 | 8 | 1 |
| `click._compat` | `src/click/_compat.py` | 590 | 46 | 1 | 10 |
| `click._termui_impl` | `src/click/_termui_impl.py` | 970 | 43 | 3 | 16 |
| `click._textwrap` | `src/click/_textwrap.py` | 188 | 6 | 1 | 4 |
| `click._utils` | `src/click/_utils.py` | 45 | 5 | 0 | 3 |
| `click._winconsole` | `src/click/_winconsole.py` | 292 | 23 | 1 | 10 |
| `click.core` | `src/click/core.py` | 3825 | 154 | 9 | 15 |
| `click.decorators` | `src/click/decorators.py` | 625 | 22 | 3 | 6 |
| `click.exceptions` | `src/click/exceptions.py` | 378 | 35 | 4 | 4 |
| `click.formatting` | `src/click/formatting.py` | 320 | 17 | 2 | 4 |
| `click.globals` | `src/click/globals.py` | 67 | 6 | 1 | 3 |
| `click.parser` | `src/click/parser.py` | 533 | 24 | 3 | 4 |
| `click.shell_completion` | `src/click/shell_completion.py` | 796 | 40 | 2 | 7 |
| `click.termui` | `src/click/termui.py` | 1024 | 27 | 7 | 11 |
| `click.testing` | `src/click/testing.py` | 796 | 41 | 3 | 12 |
| `click.types` | `src/click/types.py` | 1437 | 96 | 5 | 12 |
| `click.utils` | `src/click/utils.py` | 676 | 34 | 2 | 10 |

## 5. Internal Import Graph Hotspots (Fan-In)

| Target Module | Incoming Internal Import Edges |
| --- | ---: |
| `click.core` | 32 |
| `click._compat` | 26 |
| `click.exceptions` | 26 |
| `click.utils` | 20 |
| `click.types` | 17 |
| `click.termui` | 16 |
| `click.decorators` | 12 |
| `click.globals` | 7 |
| `click` | 6 |
| `click._utils` | 6 |
| `click.formatting` | 4 |
| `click.parser` | 3 |
| `click.shell_completion` | 2 |
| `click._termui_impl` | 1 |
| `click._winconsole` | 1 |

## 6. Test Suite & Heuristic Mapping Summary

_Note: The mappings below are inferred statically from imports, re-exports, symbol references, and naming conventions. They do not represent runtime coverage._

- **Test File Categories**: `conftest`: 1, `helper`: 3, `pytest`: 43, `typing_check`: 12
- **Mapping Methods**: `direct_module_import`: 9, `naming_convention`: 31, `reexport_resolution`: 4, `symbol_import`: 29, `symbol_reference`: 92
- **Confidence Tiers**: `high`: 42, `medium`: 31, `low`: 92
- **Unmapped Non-Init Source Modules**: `click._winconsole`

| Test File | Target Module | Method | Confidence | Evidence Summary |
| --- | --- | --- | --- | --- |
| `tests/test_abort_interrupt.py` | `click.decorators` | `symbol_reference` | 0.55 (low) | attribute reference click.command (line 122) resolved to click.decorators.command; attribute reference click.command (line 157) resolved to click.decorators.command (+3 more) |
| `tests/test_abort_interrupt.py` | `click.exceptions` | `symbol_reference` | 0.55 (low) | attribute reference click.Abort (line 137) resolved to click.exceptions.Abort; attribute reference click.ClickException (line 116) resolved to click.exceptions.ClickException |
| `tests/test_abort_interrupt.py` | `click.utils` | `symbol_reference` | 0.55 (low) | attribute reference click.echo (line 159) resolved to click.utils.echo; attribute reference click.echo (line 59) resolved to click.utils.echo |
| `tests/test_arguments.py` | `click._utils` | `symbol_import` | 0.90 (high) | from click._utils import UNSET (line 7) |
| `tests/test_arguments.py` | `click.core` | `symbol_reference` | 0.55 (low) | attribute reference click.Argument (line 272) resolved to click.core.Argument; attribute reference click.Argument (line 415) resolved to click.core.Argument (+11 more) |
| `tests/test_arguments.py` | `click.decorators` | `symbol_reference` | 0.55 (low) | attribute reference click.argument (line 107) resolved to click.decorators.argument; attribute reference click.argument (line 108) resolved to click.decorators.argument (+100 more) |
| `tests/test_arguments.py` | `click.exceptions` | `symbol_reference` | 0.55 (low) | attribute reference click.BadParameter (line 195) resolved to click.exceptions.BadParameter; attribute reference click.MissingParameter (line 275) resolved to click.exceptions.MissingParameter |
| `tests/test_arguments.py` | `click.types` | `symbol_reference` | 0.55 (low) | attribute reference click.Choice (line 707) resolved to click.types.Choice; attribute reference click.File (line 107) resolved to click.types.File (+7 more) |
| `tests/test_arguments.py` | `click.utils` | `symbol_reference` | 0.55 (low) | attribute reference click.echo (line 131) resolved to click.utils.echo; attribute reference click.echo (line 15) resolved to click.utils.echo (+23 more) |
| `tests/test_basic.py` | `click._utils` | `symbol_import` | 0.90 (high) | from click._utils import UNSET (line 9) |
| `tests/test_basic.py` | `click.core` | `symbol_reference` | 0.55 (low) | attribute reference click.Argument (line 35) resolved to click.core.Argument; attribute reference click.Argument (line 971) resolved to click.core.Argument (+11 more) |
| `tests/test_basic.py` | `click.decorators` | `symbol_reference` | 0.55 (low) | attribute reference click.argument (line 538) resolved to click.decorators.argument; attribute reference click.argument (line 564) resolved to click.decorators.argument (+87 more) |
| `tests/test_basic.py` | `click.types` | `symbol_reference` | 0.55 (low) | attribute reference click.Choice (line 517) resolved to click.types.Choice; attribute reference click.Choice (line 538) resolved to click.types.Choice (+18 more) |
| `tests/test_basic.py` | `click.utils` | `symbol_reference` | 0.55 (low) | attribute reference click.echo (line 141) resolved to click.utils.echo; attribute reference click.echo (line 146) resolved to click.utils.echo (+25 more) |
| `tests/test_chain.py` | `click.decorators` | `symbol_reference` | 0.55 (low) | attribute reference click.argument (line 113) resolved to click.decorators.argument; attribute reference click.argument (line 118) resolved to click.decorators.argument (+17 more) |
| `tests/test_chain.py` | `click.globals` | `symbol_reference` | 0.55 (low) | attribute reference click.get_current_context (line 11) resolved to click.globals.get_current_context |
| `tests/test_chain.py` | `click.types` | `symbol_reference` | 0.55 (low) | attribute reference click.File (line 137) resolved to click.types.File |
| `tests/test_chain.py` | `click.utils` | `symbol_reference` | 0.55 (low) | attribute reference click.echo (line 101) resolved to click.utils.echo; attribute reference click.echo (line 115) resolved to click.utils.echo (+11 more) |
| `tests/test_command_decorators.py` | `click.core` | `symbol_reference` | 0.55 (low) | attribute reference click.Argument (line 63) resolved to click.core.Argument; attribute reference click.Command (line 17) resolved to click.core.Command (+1 more) |
| `tests/test_command_decorators.py` | `click.decorators` | `symbol_reference` | 0.55 (low) | attribute reference click.argument (line 66) resolved to click.decorators.argument; attribute reference click.command (line 65) resolved to click.decorators.command (+4 more) |
| `tests/test_command_decorators.py` | `click.utils` | `symbol_reference` | 0.55 (low) | attribute reference click.echo (line 29) resolved to click.utils.echo; attribute reference click.echo (line 39) resolved to click.utils.echo (+5 more) |
| `tests/test_commands.py` | `click.core` | `symbol_reference` | 0.55 (low) | attribute reference click.Command (line 151) resolved to click.core.Command; attribute reference click.Command (line 351) resolved to click.core.Command (+18 more) |
| `tests/test_commands.py` | `click.decorators` | `symbol_reference` | 0.55 (low) | attribute reference click.argument (line 131) resolved to click.decorators.argument; attribute reference click.argument (line 15) resolved to click.decorators.argument (+51 more) |
| `tests/test_commands.py` | `click.types` | `symbol_reference` | 0.55 (low) | attribute reference click.BOOL (line 241) resolved to click.types.BOOL; attribute reference click.BOOL (line 242) resolved to click.types.BOOL (+8 more) |
| `tests/test_commands.py` | `click.utils` | `symbol_reference` | 0.55 (low) | attribute reference click.echo (line 112) resolved to click.utils.echo; attribute reference click.echo (line 133) resolved to click.utils.echo (+16 more) |
| `tests/test_compat.py` | `click._compat` | `symbol_import` | 0.90 (high) | from click._compat import _ansi_re (line 9); from click._compat import strip_ansi (line 10) (+1 more) |
| `tests/test_compat.py` | `click._textwrap` | `symbol_import` | 0.90 (high) | from click._textwrap import _truncate_visible (line 12) |
| `tests/test_context.py` | `click.core` | `symbol_import` | 0.98 (high) | attribute reference click.Command (line 527) resolved to click.core.Command; attribute reference click.Command (line 566) resolved to click.core.Command (+17 more) |
| `tests/test_context.py` | `click.decorators` | `symbol_import` | 0.93 (high) | attribute reference click.argument (line 236) resolved to click.decorators.argument; attribute reference click.command (line 113) resolved to click.decorators.command (+52 more) |
| `tests/test_context.py` | `click.globals` | `symbol_reference` | 0.55 (low) | attribute reference click.get_current_context (line 134) resolved to click.globals.get_current_context; attribute reference click.get_current_context (line 136) resolved to click.globals.get_current_context (+10 more) |
| `tests/test_context.py` | `click.utils` | `symbol_reference` | 0.55 (low) | attribute reference click.echo (line 188) resolved to click.utils.echo; attribute reference click.echo (line 189) resolved to click.utils.echo (+30 more) |
| `tests/test_custom_classes.py` | `click.core` | `symbol_reference` | 0.55 (low) | attribute reference click.Command (line 12) resolved to click.core.Command; attribute reference click.Command (line 28) resolved to click.core.Command (+14 more) |
| `tests/test_custom_classes.py` | `click.decorators` | `symbol_reference` | 0.55 (low) | attribute reference click.argument (line 32) resolved to click.decorators.argument; attribute reference click.command (line 31) resolved to click.decorators.command (+3 more) |
| `tests/test_custom_classes.py` | `click.formatting` | `symbol_reference` | 0.55 (low) | attribute reference click.HelpFormatter (line 52) resolved to click.formatting.HelpFormatter |
| `tests/test_custom_classes.py` | `click.termui` | `symbol_reference` | 0.55 (low) | attribute reference click.style (line 54) resolved to click.termui.style |
| `tests/test_defaults.py` | `click._utils` | `symbol_import` | 0.90 (high) | from click._utils import UNSET (line 7) |
| `tests/test_defaults.py` | `click.core` | `symbol_import` | 0.93 (high) | attribute reference click.Command (line 195) resolved to click.core.Command; attribute reference click.Command (line 213) resolved to click.core.Command (+4 more) |
| `tests/test_defaults.py` | `click.decorators` | `symbol_reference` | 0.55 (low) | attribute reference click.command (line 147) resolved to click.decorators.command; attribute reference click.command (line 153) resolved to click.decorators.command (+43 more) |
| `tests/test_defaults.py` | `click.globals` | `symbol_reference` | 0.55 (low) | attribute reference click.get_current_context (line 330) resolved to click.globals.get_current_context |
| `tests/test_defaults.py` | `click.types` | `reexport_resolution` | 0.88 (high) | attribute reference click.BOOL (line 18) resolved to click.types.BOOL; attribute reference click.BOOL (line 19) resolved to click.types.BOOL (+8 more) |
| `tests/test_defaults.py` | `click.utils` | `symbol_reference` | 0.55 (low) | attribute reference click.echo (line 120) resolved to click.utils.echo; attribute reference click.echo (line 151) resolved to click.utils.echo (+16 more) |
| `tests/test_deprecations.py` | `click.core` | `direct_module_import` | 0.98 (high) | attribute reference click.Command (line 64) resolved to click.core.Command; attribute reference click.Context (line 64) resolved to click.core.Context (+1 more) |
| `tests/test_deprecations.py` | `click.parser` | `direct_module_import` | 0.95 (high) | import click.parser (line 7) |
| `tests/test_deprecations.py` | `click.shell_completion` | `direct_module_import` | 0.95 (high) | import click.shell_completion (line 8) |
| `tests/test_deprecations.py` | `click.utils` | `direct_module_import` | 0.95 (high) | import click.utils (line 9) |
| `tests/test_exceptions/test_FileError.py` | `click.exceptions` | `naming_convention` | 0.68 (medium) | attribute reference click.FileError (line 5) resolved to click.exceptions.FileError; parent test directory 'test_exceptions' matches module 'click.exceptions' (+1 more) |
| `tests/test_formatting.py` | `click._compat` | `symbol_import` | 0.90 (high) | from click._compat import strip_ansi (line 4) |
| `tests/test_formatting.py` | `click.core` | `symbol_reference` | 0.55 (low) | attribute reference click.Argument (line 421) resolved to click.core.Argument; attribute reference click.Command (line 421) resolved to click.core.Command (+3 more) |
| `tests/test_formatting.py` | `click.decorators` | `symbol_reference` | 0.55 (low) | attribute reference click.argument (line 100) resolved to click.decorators.argument; attribute reference click.argument (line 101) resolved to click.decorators.argument (+42 more) |
| `tests/test_formatting.py` | `click.formatting` | `naming_convention` | 0.73 (medium) | attribute reference click.HelpFormatter (line 428) resolved to click.formatting.HelpFormatter; attribute reference click.HelpFormatter (line 509) resolved to click.formatting.HelpFormatter (+3 more) |
| `tests/test_formatting.py` | `click.types` | `symbol_reference` | 0.55 (low) | attribute reference click.INT (line 186) resolved to click.types.INT; attribute reference click.ParamType (line 315) resolved to click.types.ParamType |
| `tests/test_formatting.py` | `click.utils` | `symbol_reference` | 0.55 (low) | attribute reference click.echo (line 152) resolved to click.utils.echo; attribute reference click.echo (line 208) resolved to click.utils.echo (+2 more) |
| `tests/test_imports.py` | `click._compat` | `symbol_import` | 0.90 (high) | from click._compat import WIN (line 5) |
| `tests/test_info_dict.py` | `click.types` | `direct_module_import` | 0.95 (high) | import click.types (line 3) |
| `tests/test_normalization.py` | `click.decorators` | `symbol_reference` | 0.55 (low) | attribute reference click.command (line 19) resolved to click.decorators.command; attribute reference click.command (line 7) resolved to click.decorators.command (+4 more) |
| `tests/test_normalization.py` | `click.types` | `symbol_reference` | 0.55 (low) | attribute reference click.Choice (line 22) resolved to click.types.Choice |
| `tests/test_normalization.py` | `click.utils` | `symbol_reference` | 0.55 (low) | attribute reference click.echo (line 11) resolved to click.utils.echo; attribute reference click.echo (line 12) resolved to click.utils.echo (+2 more) |
| `tests/test_options.py` | `click._utils` | `symbol_import` | 0.90 (high) | from click._utils import UNSET (line 17) |
| `tests/test_options.py` | `click.core` | `reexport_resolution` | 0.88 (high) | attribute reference click.Argument (line 1120) resolved to click.core.Argument; attribute reference click.Argument (line 1509) resolved to click.core.Argument (+86 more) |
| `tests/test_options.py` | `click.decorators` | `symbol_reference` | 0.55 (low) | attribute reference click.argument (line 1126) resolved to click.decorators.argument; attribute reference click.argument (line 1495) resolved to click.decorators.argument (+185 more) |
| `tests/test_options.py` | `click.exceptions` | `symbol_reference` | 0.55 (low) | attribute reference click.BadParameter (line 889) resolved to click.exceptions.BadParameter; attribute reference click.BadParameter (line 907) resolved to click.exceptions.BadParameter (+1 more) |
| `tests/test_options.py` | `click.termui` | `symbol_reference` | 0.55 (low) | attribute reference click.secho (line 1730) resolved to click.termui.secho |
| `tests/test_options.py` | `click.testing` | `symbol_import` | 0.90 (high) | from click.testing import CliRunner (line 18) |
| `tests/test_options.py` | `click.types` | `reexport_resolution` | 0.88 (high) | attribute reference click.BOOL (line 1549) resolved to click.types.BOOL; attribute reference click.BOOL (line 1550) resolved to click.types.BOOL (+45 more) |
| `tests/test_options.py` | `click.utils` | `symbol_reference` | 0.55 (low) | attribute reference click.echo (line 1052) resolved to click.utils.echo; attribute reference click.echo (line 106) resolved to click.utils.echo (+60 more) |
| `tests/test_parser.py` | `click.core` | `symbol_reference` | 0.55 (low) | attribute reference click.Command (line 28) resolved to click.core.Command; attribute reference click.Context (line 28) resolved to click.core.Context (+2 more) |
| `tests/test_parser.py` | `click.parser` | `symbol_import` | 0.93 (high) | from click.parser import _OptionParser (line 4); test filename 'test_parser.py' matches module 'click.parser' |
| `tests/test_parser.py` | `click.shell_completion` | `symbol_import` | 0.90 (high) | from click.shell_completion import split_arg_string (line 5) |
| `tests/test_shell_completion.py` | `click.core` | `symbol_import` | 0.90 (high) | from click.core import Argument (line 9); from click.core import Command (line 10) (+2 more) |
| `tests/test_shell_completion.py` | `click.shell_completion` | `direct_module_import` | 0.98 (high) | from click.shell_completion import CompletionItem (line 14); from click.shell_completion import FishComplete (line 15) (+6 more) |
| `tests/test_shell_completion.py` | `click.types` | `symbol_import` | 0.90 (high) | from click.types import Choice (line 19); from click.types import File (line 20) (+1 more) |
| `tests/test_stream_lifecycle.py` | `click.decorators` | `symbol_reference` | 0.55 (low) | attribute reference click.argument (line 234) resolved to click.decorators.argument; attribute reference click.argument (line 349) resolved to click.decorators.argument (+24 more) |
| `tests/test_stream_lifecycle.py` | `click.testing` | `symbol_import` | 0.90 (high) | from click.testing import BytesIOCopy (line 57); from click.testing import CliRunner (line 58) (+2 more) |
| `tests/test_stream_lifecycle.py` | `click.utils` | `symbol_reference` | 0.55 (low) | attribute reference click.echo (line 148) resolved to click.utils.echo; attribute reference click.echo (line 149) resolved to click.utils.echo (+20 more) |
| `tests/test_termui.py` | `click._compat` | `symbol_import` | 0.90 (high) | from click._compat import WIN (line 19) |
| `tests/test_termui.py` | `click._termui_impl` | `direct_module_import` | 0.98 (high) | from click._termui_impl import Editor (line 20); import click._termui_impl (line 18) |
| `tests/test_termui.py` | `click._utils` | `symbol_import` | 0.90 (high) | from click._utils import UNSET (line 21) |
| `tests/test_termui.py` | `click.decorators` | `symbol_reference` | 0.55 (low) | attribute reference click.command (line 102) resolved to click.decorators.command; attribute reference click.command (line 1051) resolved to click.decorators.command (+32 more) |
| `tests/test_termui.py` | `click.exceptions` | `symbol_import` | 0.93 (high) | attribute reference click.ClickException (line 610) resolved to click.exceptions.ClickException; attribute reference click.ClickException (line 616) resolved to click.exceptions.ClickException (+2 more) |
| `tests/test_termui.py` | `click.termui` | `naming_convention` | 0.73 (medium) | attribute reference click.confirm (line 1398) resolved to click.termui.confirm; attribute reference click.confirm (line 1405) resolved to click.termui.confirm (+54 more) |
| `tests/test_termui.py` | `click.types` | `symbol_reference` | 0.55 (low) | attribute reference click.Choice (line 260) resolved to click.types.Choice; attribute reference click.Choice (line 268) resolved to click.types.Choice (+12 more) |
| `tests/test_termui.py` | `click.utils` | `symbol_reference` | 0.55 (low) | attribute reference click.echo (line 1327) resolved to click.utils.echo; attribute reference click.echo (line 1496) resolved to click.utils.echo (+8 more) |
| `tests/test_testing.py` | `click.decorators` | `symbol_reference` | 0.55 (low) | attribute reference click.argument (line 433) resolved to click.decorators.argument; attribute reference click.argument (line 468) resolved to click.decorators.argument (+55 more) |
| `tests/test_testing.py` | `click.exceptions` | `symbol_import` | 0.90 (high) | from click.exceptions import ClickException (line 11) |
| `tests/test_testing.py` | `click.termui` | `symbol_reference` | 0.55 (low) | attribute reference click.echo_via_pager (line 263) resolved to click.termui.echo_via_pager; attribute reference click.getchar (line 140) resolved to click.termui.getchar (+6 more) |
| `tests/test_testing.py` | `click.testing` | `symbol_import` | 0.93 (high) | from click.testing import CliRunner (line 12); test filename 'test_testing.py' matches module 'click.testing' |
| `tests/test_testing.py` | `click.types` | `symbol_reference` | 0.55 (low) | attribute reference click.File (line 433) resolved to click.types.File; attribute reference click.Path (line 468) resolved to click.types.Path |
| `tests/test_testing.py` | `click.utils` | `symbol_import` | 0.93 (high) | attribute reference click.echo (line 119) resolved to click.utils.echo; attribute reference click.echo (line 129) resolved to click.utils.echo (+40 more) |
| `tests/test_types/test_Choice.py` | `click.types` | `naming_convention` | 0.68 (medium) | attribute reference click.Choice (line 5) resolved to click.types.Choice; parent test directory 'test_types' matches module 'click.types' (+1 more) |
| `tests/test_types/test_File.py` | `click.exceptions` | `symbol_reference` | 0.55 (low) | attribute reference click.BadParameter (line 31) resolved to click.exceptions.BadParameter |
| `tests/test_types/test_File.py` | `click.types` | `naming_convention` | 0.68 (medium) | attribute reference click.File (line 10) resolved to click.types.File; attribute reference click.File (line 9) resolved to click.types.File (+2 more) |
| `tests/test_types/test_FloatRange.py` | `click.exceptions` | `symbol_reference` | 0.55 (low) | attribute reference click.BadParameter (line 28) resolved to click.exceptions.BadParameter |
| `tests/test_types/test_FloatRange.py` | `click.types` | `naming_convention` | 0.68 (medium) | attribute reference click.FloatRange (line 10) resolved to click.types.FloatRange; attribute reference click.FloatRange (line 11) resolved to click.types.FloatRange (+9 more) |
| `tests/test_types/test_FuncParamType.py` | `click.exceptions` | `symbol_reference` | 0.55 (low) | attribute reference click.BadParameter (line 19) resolved to click.exceptions.BadParameter |
| `tests/test_types/test_FuncParamType.py` | `click.types` | `naming_convention` | 0.65 (medium) | parent test directory 'test_types' matches module 'click.types'; test filename 'test_FuncParamType.py' matches unique symbol 'FuncParamType' in 'click.types' |
| `tests/test_types/test_IntRange.py` | `click.exceptions` | `symbol_reference` | 0.55 (low) | attribute reference click.BadParameter (line 35) resolved to click.exceptions.BadParameter |
| `tests/test_types/test_IntRange.py` | `click.types` | `naming_convention` | 0.68 (medium) | attribute reference click.IntRange (line 10) resolved to click.types.IntRange; attribute reference click.IntRange (line 11) resolved to click.types.IntRange (+14 more) |
| `tests/test_types/test_ParamType.py` | `click.types` | `naming_convention` | 0.68 (medium) | attribute reference click.ParamType (line 11) resolved to click.types.ParamType; attribute reference click.ParamType (line 12) resolved to click.types.ParamType (+3 more) |
| `tests/test_types/test_Path.py` | `click.core` | `symbol_reference` | 0.55 (low) | attribute reference click.Argument (line 181) resolved to click.core.Argument; attribute reference click.Argument (line 59) resolved to click.core.Argument (+3 more) |
| `tests/test_types/test_Path.py` | `click.exceptions` | `symbol_reference` | 0.55 (low) | attribute reference click.BadParameter (line 102) resolved to click.exceptions.BadParameter; attribute reference click.BadParameter (line 109) resolved to click.exceptions.BadParameter (+5 more) |
| `tests/test_types/test_Path.py` | `click.types` | `naming_convention` | 0.68 (medium) | attribute reference click.Path (line 106) resolved to click.types.Path; attribute reference click.Path (line 123) resolved to click.types.Path (+10 more) |
| `tests/test_types/test_convert_type.py` | `click.exceptions` | `symbol_reference` | 0.55 (low) | attribute reference click.BadParameter (line 95) resolved to click.exceptions.BadParameter |
| `tests/test_types/test_convert_type.py` | `click.types` | `naming_convention` | 0.68 (medium) | attribute reference click.BOOL (line 54) resolved to click.types.BOOL; attribute reference click.FLOAT (line 53) resolved to click.types.FLOAT (+21 more) |
| `tests/test_utils/test_KeepOpenFile.py` | `click.utils` | `naming_convention` | 0.65 (medium) | parent test directory 'test_utils' matches module 'click.utils' |
| `tests/test_utils/test_LazyFile.py` | `click.utils` | `naming_convention` | 0.65 (medium) | parent test directory 'test_utils' matches module 'click.utils' |
| `tests/test_utils/test__detect_program_name.py` | `click.utils` | `naming_convention` | 0.65 (medium) | parent test directory 'test_utils' matches module 'click.utils' |
| `tests/test_utils/test__expand_args.py` | `click.utils` | `naming_convention` | 0.65 (medium) | parent test directory 'test_utils' matches module 'click.utils' |
| `tests/test_utils/test_confirm.py` | `click.core` | `symbol_reference` | 0.55 (low) | attribute reference click.Command (line 45) resolved to click.core.Command; attribute reference click.Option (line 46) resolved to click.core.Option |
| `tests/test_utils/test_confirm.py` | `click.decorators` | `symbol_reference` | 0.55 (low) | attribute reference click.command (line 24) resolved to click.decorators.command; attribute reference click.command (line 5) resolved to click.decorators.command |
| `tests/test_utils/test_confirm.py` | `click.termui` | `naming_convention` | 0.68 (medium) | attribute reference click.confirm (line 26) resolved to click.termui.confirm; attribute reference click.confirm (line 7) resolved to click.termui.confirm (+1 more) |
| `tests/test_utils/test_confirm.py` | `click.utils` | `naming_convention` | 0.68 (medium) | attribute reference click.echo (line 10) resolved to click.utils.echo; attribute reference click.echo (line 27) resolved to click.utils.echo (+3 more) |
| `tests/test_utils/test_echo.py` | `click._compat` | `symbol_import` | 0.90 (high) | from click._compat import WIN (line 9) |
| `tests/test_utils/test_echo.py` | `click._termui_impl` | `direct_module_import` | 0.95 (high) | import click._termui_impl (line 7) |
| `tests/test_utils/test_echo.py` | `click.utils` | `direct_module_import` | 0.98 (high) | import click.utils (line 8); parent test directory 'test_utils' matches module 'click.utils' (+1 more) |
| `tests/test_utils/test_echo_via_pager.py` | `click._compat` | `symbol_import` | 0.90 (high) | from click._compat import WIN (line 12) |
| `tests/test_utils/test_echo_via_pager.py` | `click.termui` | `naming_convention` | 0.68 (medium) | attribute reference click.echo_via_pager (line 176) resolved to click.termui.echo_via_pager; attribute reference click.echo_via_pager (line 221) resolved to click.termui.echo_via_pager (+2 more) |
| `tests/test_utils/test_echo_via_pager.py` | `click.utils` | `naming_convention` | 0.68 (medium) | attribute reference click.echo (line 46) resolved to click.utils.echo; parent test directory 'test_utils' matches module 'click.utils' |
| `tests/test_utils/test_format_filename.py` | `click.utils` | `naming_convention` | 0.68 (medium) | attribute reference click.format_filename (line 5) resolved to click.utils.format_filename; attribute reference click.format_filename (line 6) resolved to click.utils.format_filename (+5 more) |
| `tests/test_utils/test_make_default_short_help.py` | `click.utils` | `naming_convention` | 0.65 (medium) | parent test directory 'test_utils' matches module 'click.utils' |
| `tests/test_utils/test_open_file.py` | `click._compat` | `symbol_import` | 0.90 (high) | from click._compat import WIN (line 8) |
| `tests/test_utils/test_open_file.py` | `click.decorators` | `symbol_reference` | 0.55 (low) | attribute reference click.argument (line 103) resolved to click.decorators.argument; attribute reference click.argument (line 13) resolved to click.decorators.argument (+8 more) |
| `tests/test_utils/test_open_file.py` | `click.types` | `symbol_reference` | 0.55 (low) | attribute reference click.Path (line 35) resolved to click.types.Path |
| `tests/test_utils/test_open_file.py` | `click.utils` | `naming_convention` | 0.68 (medium) | attribute reference click.echo (line 16) resolved to click.utils.echo; attribute reference click.echo (line 18) resolved to click.utils.echo (+13 more) |
| `tests/test_utils/test_prompt.py` | `click._compat` | `symbol_import` | 0.90 (high) | from click._compat import WIN (line 7) |
| `tests/test_utils/test_prompt.py` | `click.decorators` | `symbol_reference` | 0.55 (low) | attribute reference click.command (line 90) resolved to click.decorators.command |
| `tests/test_utils/test_prompt.py` | `click.exceptions` | `symbol_reference` | 0.55 (low) | attribute reference click.Abort (line 52) resolved to click.exceptions.Abort |
| `tests/test_utils/test_prompt.py` | `click.termui` | `symbol_reference` | 0.55 (low) | attribute reference click.confirm (line 67) resolved to click.termui.confirm; attribute reference click.prompt (line 12) resolved to click.termui.prompt (+7 more) |
| `tests/test_utils/test_prompt.py` | `click.types` | `symbol_reference` | 0.55 (low) | attribute reference click.IntRange (line 38) resolved to click.types.IntRange; attribute reference click.ParamType (line 22) resolved to click.types.ParamType |
| `tests/test_utils/test_prompt.py` | `click.utils` | `naming_convention` | 0.68 (medium) | attribute reference click.echo (line 53) resolved to click.utils.echo; attribute reference click.echo (line 93) resolved to click.utils.echo (+1 more) |
| `tests/test_utils/test_sentinel.py` | `click._utils` | `symbol_import` | 0.93 (high) | from click._utils import Sentinel (line 9); from click._utils import UNSET (line 10) (+1 more) |
| `tests/test_utils/test_sentinel.py` | `click.core` | `symbol_reference` | 0.55 (low) | attribute reference click.Option (line 92) resolved to click.core.Option |
| `tests/test_utils/test_sentinel.py` | `click.utils` | `naming_convention` | 0.65 (medium) | parent test directory 'test_utils' matches module 'click.utils' |
| `tests/test_utils/test_style.py` | `click.exceptions` | `symbol_reference` | 0.55 (low) | attribute reference click.ClickException (line 143) resolved to click.exceptions.ClickException |
| `tests/test_utils/test_style.py` | `click.termui` | `naming_convention` | 0.68 (medium) | attribute reference click.style (line 107) resolved to click.termui.style; attribute reference click.style (line 138) resolved to click.termui.style (+5 more) |
| `tests/test_utils/test_style.py` | `click.utils` | `naming_convention` | 0.65 (medium) | parent test directory 'test_utils' matches module 'click.utils' |
| `tests/typing/typing_aliased_group.py` | `click.core` | `symbol_reference` | 0.55 (low) | attribute reference click.Command (line 11) resolved to click.core.Command; attribute reference click.Command (line 24) resolved to click.core.Command (+5 more) |
| `tests/typing/typing_aliased_group.py` | `click.decorators` | `symbol_reference` | 0.55 (low) | attribute reference click.command (line 31) resolved to click.decorators.command |
| `tests/typing/typing_confirmation_option.py` | `click.core` | `symbol_reference` | 0.55 (low) | attribute reference click.Command (line 14) resolved to click.core.Command |
| `tests/typing/typing_confirmation_option.py` | `click.decorators` | `naming_convention` | 0.68 (medium) | attribute reference click.command (line 8) resolved to click.decorators.command; attribute reference click.confirmation_option (line 9) resolved to click.decorators.confirmation_option (+1 more) |
| `tests/typing/typing_confirmation_option.py` | `click.utils` | `symbol_reference` | 0.55 (low) | attribute reference click.echo (line 11) resolved to click.utils.echo |
| `tests/typing/typing_edit.py` | `click.termui` | `symbol_reference` | 0.55 (low) | attribute reference click.edit (line 10) resolved to click.termui.edit; attribute reference click.edit (line 8) resolved to click.termui.edit (+1 more) |
| `tests/typing/typing_group_kw_options.py` | `click.core` | `symbol_reference` | 0.55 (low) | attribute reference click.Group (line 11) resolved to click.core.Group |
| `tests/typing/typing_group_kw_options.py` | `click.decorators` | `symbol_reference` | 0.55 (low) | attribute reference click.group (line 6) resolved to click.decorators.group |
| `tests/typing/typing_help_option.py` | `click.core` | `symbol_reference` | 0.55 (low) | attribute reference click.Command (line 13) resolved to click.core.Command |
| `tests/typing/typing_help_option.py` | `click.decorators` | `naming_convention` | 0.68 (medium) | attribute reference click.command (line 6) resolved to click.decorators.command; attribute reference click.help_option (line 7) resolved to click.decorators.help_option (+1 more) |
| `tests/typing/typing_help_option.py` | `click.utils` | `symbol_reference` | 0.55 (low) | attribute reference click.echo (line 10) resolved to click.utils.echo |
| `tests/typing/typing_options.py` | `click.core` | `symbol_reference` | 0.55 (low) | attribute reference click.Command (line 16) resolved to click.core.Command |
| `tests/typing/typing_options.py` | `click.decorators` | `symbol_reference` | 0.55 (low) | attribute reference click.argument (line 10) resolved to click.decorators.argument; attribute reference click.command (line 8) resolved to click.decorators.command (+1 more) |
| `tests/typing/typing_options.py` | `click.utils` | `symbol_reference` | 0.55 (low) | attribute reference click.echo (line 13) resolved to click.utils.echo |
| `tests/typing/typing_password_option.py` | `click.core` | `symbol_reference` | 0.55 (low) | attribute reference click.Command (line 14) resolved to click.core.Command |
| `tests/typing/typing_password_option.py` | `click.decorators` | `naming_convention` | 0.68 (medium) | attribute reference click.command (line 8) resolved to click.decorators.command; attribute reference click.password_option (line 9) resolved to click.decorators.password_option (+1 more) |
| `tests/typing/typing_password_option.py` | `click.utils` | `symbol_reference` | 0.55 (low) | attribute reference click.echo (line 11) resolved to click.utils.echo |
| `tests/typing/typing_path.py` | `click.termui` | `symbol_reference` | 0.55 (low) | attribute reference click.prompt (line 10) resolved to click.termui.prompt; attribute reference click.prompt (line 18) resolved to click.termui.prompt (+1 more) |
| `tests/typing/typing_path.py` | `click.types` | `naming_convention` | 0.68 (medium) | attribute reference click.ParamType (line 29) resolved to click.types.ParamType; attribute reference click.ParamType (line 30) resolved to click.types.ParamType (+14 more) |
| `tests/typing/typing_progressbar.py` | `click._termui_impl` | `symbol_import` | 0.90 (high) | from click._termui_impl import ProgressBar (line 6) |
| `tests/typing/typing_progressbar.py` | `click.termui` | `reexport_resolution` | 0.85 (high) | from click import progressbar (line 5) resolved via re-export to click.termui.progressbar |
| `tests/typing/typing_prompt.py` | `click.core` | `symbol_reference` | 0.55 (low) | attribute reference click.Context (line 36) resolved to click.core.Context; attribute reference click.Parameter (line 36) resolved to click.core.Parameter |
| `tests/typing/typing_prompt.py` | `click.termui` | `symbol_reference` | 0.55 (low) | attribute reference click.prompt (line 12) resolved to click.termui.prompt; attribute reference click.prompt (line 13) resolved to click.termui.prompt (+7 more) |
| `tests/typing/typing_prompt.py` | `click.types` | `symbol_reference` | 0.55 (low) | attribute reference click.INT (line 12) resolved to click.types.INT; attribute reference click.IntRange (line 13) resolved to click.types.IntRange (+2 more) |
| `tests/typing/typing_simple_example.py` | `click.core` | `symbol_reference` | 0.55 (low) | attribute reference click.Command (line 17) resolved to click.core.Command |
| `tests/typing/typing_simple_example.py` | `click.decorators` | `symbol_reference` | 0.55 (low) | attribute reference click.command (line 8) resolved to click.decorators.command; attribute reference click.option (line 10) resolved to click.decorators.option (+1 more) |
| `tests/typing/typing_simple_example.py` | `click.utils` | `symbol_reference` | 0.55 (low) | attribute reference click.echo (line 14) resolved to click.utils.echo |
| `tests/typing/typing_version_option.py` | `click.core` | `symbol_reference` | 0.55 (low) | attribute reference click.Command (line 16) resolved to click.core.Command |
| `tests/typing/typing_version_option.py` | `click.decorators` | `naming_convention` | 0.68 (medium) | attribute reference click.command (line 10) resolved to click.decorators.command; attribute reference click.version_option (line 11) resolved to click.decorators.version_option (+1 more) |
| `tests/typing/typing_version_option.py` | `click.utils` | `symbol_reference` | 0.55 (low) | attribute reference click.echo (line 13) resolved to click.utils.echo |
