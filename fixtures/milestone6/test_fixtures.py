import ast
from textwrap import dedent

from fixtures.milestone6.author import ROOT, write

SOURCES = {
    2683: '''
        import click
        import pytest
        from click.testing import CliRunner


        @pytest.mark.parametrize("name", ["tool", "python -m tool"])
        def test_full_help_and_epilog(name):
            @click.group()
            def cli():
                pass

            @cli.command(help="Run %(prog)s safely.", epilog="Try %(prog)s again.")
            def child():
                pass

            runner = CliRunner()
            result = runner.invoke(cli, ["child", "--help"], prog_name=name)
            assert result.exit_code == 0
            assert f"Run {name} child safely." in result.output
            assert f"Try {name} child again." in result.output


        def test_percentages_and_short_help():
            help_text = "%(prog)s has 100% coverage and %(unknown)s, %(version)s."
            command = click.Command("serve", help=help_text)
            ctx = click.Context(command, info_name="renamed")
            control = click.Command("serve", help=help_text.replace("%(prog)s", "%(ctrl)s"))
            assert command.get_short_help_str() == control.get_short_help_str().replace("%(ctrl)s", "%(prog)s")
            help_output = command.get_help(ctx)
            assert "renamed has 100% coverage and %(unknown)s, %(version)s." in help_output


        def test_formatter_still_wraps_and_indents():
            pattern = "First paragraph.\\n\\n\\b\\n    call %(prog)s\\n    second line"
            command = click.Command("serve", help=pattern, epilog=pattern)
            literal = click.Command("serve", help=pattern.replace("%(prog)s", "renamed"),
                                    epilog=pattern.replace("%(prog)s", "renamed"))
            actual = command.get_help(click.Context(command, info_name="renamed", terminal_width=24))
            expected = literal.get_help(click.Context(literal, info_name="renamed", terminal_width=24))
            assert actual == expected
    ''',
    1428: '''
        import inspect
        import os
        from pathlib import Path

        import click
        import pytest


        def new_type(**options):
            assert "must_not_exist" in inspect.signature(click.Path).parameters
            return click.Path(must_not_exist=True, **options)


        @pytest.mark.parametrize("kind", ["file", "directory", "symlink", "dangling"])
        def test_reject_existing(kind, tmp_path, monkeypatch):
            target = tmp_path / "target"
            value = tmp_path / "entry"
            path_type = new_type(resolve_path=True)
            if kind == "file":
                value.write_text("keep")
            elif kind == "directory":
                value.mkdir()
            else:
                if kind == "symlink":
                    target.write_text("keep")
                try:
                    value.symlink_to(target)
                except OSError as exc:
                    if getattr(exc, "winerror", None) != 1314:
                        raise
                    # Simulate an existing link entry on Windows without symlink privilege.
                    original_lstat = os.lstat
                    marker = original_lstat(tmp_path)
                    def link_stat(path, *args, **kwargs):
                        if path == str(value):
                            return marker
                        return original_lstat(path, *args, **kwargs)
                    with monkeypatch.context() as scoped:
                        scoped.setattr(os, "lstat", link_stat)
                        with pytest.raises(click.BadParameter, match="already exists"):
                            path_type.convert(str(value), None, None)
                    return
            with pytest.raises(click.BadParameter, match="already exists"):
                path_type.convert(str(value), None, None)
            if kind == "file":
                assert value.read_text() == "keep"
            elif kind == "directory":
                assert value.is_dir()
            else:
                assert value.is_symlink()
                assert target.exists() == (kind == "symlink")


        def test_missing_and_standard_stream(tmp_path):
            value = tmp_path / "new"
            path_type = new_type(path_type=Path, allow_dash=True)
            assert path_type.convert(str(value), None, None) == value
            assert path_type.convert("-", None, None) == Path("-")
            assert not value.exists()


        def test_conflict():
            with pytest.raises(ValueError, match="must_not_exist"):
                new_type(exists=True)


        def test_uncertain_existence(tmp_path, monkeypatch):
            path_type = new_type()
            value = str(tmp_path / "unreadable")
            original_lstat = os.lstat
            def inaccessible(path, *args, **kwargs):
                if path == value:
                    raise PermissionError("permission denied")
                return original_lstat(path, *args, **kwargs)
            monkeypatch.setattr(os, "lstat", inaccessible)
            with pytest.raises(click.BadParameter, match="Cannot determine"):
                path_type.convert(value, None, None)


        def test_default_behavior(tmp_path):
            assert click.Path().convert(str(tmp_path), None, None) == str(tmp_path)
            missing = str(tmp_path / "missing")
            assert click.Path().convert(missing, None, None) == missing
            with pytest.raises(click.BadParameter, match="does not exist"):
                click.Path(exists=True).convert(missing, None, None)
    ''',
    3788: '''
        import inspect

        import click
        from click.shell_completion import CompletionItem
        from click.testing import CliRunner


        def argument(hidden):
            assert "hidden" in inspect.signature(click.Argument).parameters
            def complete(ctx, param, incomplete):
                return [CompletionItem("hidden_value")]
            return click.Argument(["secret"], hidden=hidden, required=True, help="Sensitive input",
                                  shell_complete=complete)


        def command(param, cls=click.Command):
            return cls("run", params=[param], callback=lambda secret: click.echo(secret))


        def test_generated_help():
            runner = CliRunner()
            hidden = runner.invoke(command(argument(True)), ["--help"])
            visible = runner.invoke(command(argument(False)), ["--help"])
            assert hidden.exit_code == visible.exit_code == 0
            assert "SECRET" not in hidden.output and "Sensitive input" not in hidden.output
            assert "SECRET" in visible.output.splitlines()[0]
            assert "Sensitive input" in visible.output


        def test_custom_usage():
            class CustomCommand(click.Command):
                def format_usage(self, ctx, formatter):
                    formatter.write_usage(ctx.command_path, "CUSTOM SECRET")
            result = CliRunner().invoke(command(argument(True), CustomCommand), ["--help"])
            assert result.exit_code == 0
            assert "Usage: run CUSTOM SECRET" in result.output


        def test_parsing_diagnostics_and_metadata():
            param = argument(True)
            cmd = command(param)
            ctx = click.Context(cmd)
            runner = CliRunner()
            good = runner.invoke(cmd, ["content"])
            missing = runner.invoke(cmd)
            assert good.exit_code == 0 and good.output == "content\\n"
            assert missing.exit_code != 0 and "Missing argument 'SECRET'" in missing.output
            assert cmd.to_info_dict(ctx)["params"][0] == argument(False).to_info_dict()
            assert [item.value for item in param.shell_complete(ctx, "hid")] == ["hidden_value"]


        def test_default_argument_help():
            cmd = command(click.Argument(["secret"], help="Sensitive input"))
            help_text = cmd.get_help(click.Context(cmd, info_name="run"))
            assert "SECRET" in help_text and "Sensitive input" in help_text
    ''',
    2992: '''
        import click


        def test_root_and_nested_usage():
            @click.group(help="Root help")
            def cli():
                pass

            @cli.group()
            def admin():
                pass

            @admin.command()
            @click.argument("value")
            def show(value):
                pass

            ctx = click.Context(cli, info_name="renamed")
            info = ctx.to_info_dict()["command"]
            assert "usage" in info
            assert info["usage"] == cli.get_usage(ctx)
            group = info["commands"]["admin"]
            assert group["usage"].startswith("Usage: renamed admin ")
            assert group["commands"]["show"]["usage"].startswith("Usage: renamed admin show ")
            assert info["help"] == "Root help" and info["name"] == "cli"
            assert group["commands"]["show"]["params"][0]["name"] == "value"


        def test_custom_usage():
            class CustomCommand(click.Command):
                def format_usage(self, ctx, formatter):
                    formatter.write_usage(ctx.command_path, "CUSTOM")
            cmd = CustomCommand("show", epilog="Keep this")
            ctx = click.Context(cmd, info_name="display")
            info = cmd.to_info_dict(ctx)
            assert info.get("usage") == "Usage: display CUSTOM"
            assert info["epilog"] == "Keep this"
    ''',
}

SCENARIOS = {
    2683: {'test_full_help_and_epilog': [1], 'test_percentages_and_short_help': [1, 2],
           'test_formatter_still_wraps_and_indents': [2]},
    1428: {'test_reject_existing': [1], 'test_missing_and_standard_stream': [2], 'test_conflict': [2],
           'test_uncertain_existence': [2], 'test_default_behavior': [1]},
    3788: {'test_generated_help': [1], 'test_custom_usage': [1], 'test_default_argument_help': [1],
           'test_parsing_diagnostics_and_metadata': [2]},
    2992: {'test_root_and_nested_usage': [1, 2], 'test_custom_usage': [2]},
}

for number, body in SOURCES.items():
    source = dedent(body).strip() + '\n'
    names = {node.name for node in ast.parse(source).body if isinstance(node, ast.FunctionDef) and node.name.startswith('test_')}
    assert names == SCENARIOS[number].keys()
    scenarios = {name: [f'TS-{idx:03}' for idx in ids] for name, ids in SCENARIOS[number].items()}
    filename = 'tests_v2.json' if number == 2683 else 'tests.json'
    write(ROOT / str(number) / filename, dict(authored_by='Codex offline authored fixture', files=[dict(
        path=f'tests/test_repoforge_{number}.py', source=source, scenarios_by_test=scenarios)]))
