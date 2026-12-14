from hashlib import sha256
from pathlib import Path

from fixtures.milestone6.author import HEAD, ROOT, contract_data, TASKS, write
from repoforge.intel.git_inspector import capture_git_snapshot, enforce_clean_baseline
from repoforge.reference import ReferenceEdit, apply_reference
from repoforge.workspace import provision_workspace

CORE = 'src/click/core.py'
TYPES = 'src/click/types.py'


def edit(path, function, before, after, **options):
    return dict(path=path, function=function, before=before, after=after, **options)


help_text = '            text = inspect.cleandoc(self.help).partition("\\f")[0]\n'
epilog = '            epilog = inspect.cleandoc(self.epilog)\n'
path_exists = '        self.exists = exists\n'
path_check = '''        if not is_dash:
            if self.resolve_path:
                rv = os.path.realpath(rv)
'''
path_reject = '''        if not is_dash:
            if self.must_not_exist:
                try:
                    os.lstat(rv)
                except FileNotFoundError:
                    pass
                except (OSError, ValueError) as exc:
                    self.fail(
                        _("Cannot determine whether {filename!r} exists: {error}").format(
                            filename=format_filename(value), error=exc
                        ),
                        param,
                        ctx,
                    )
                else:
                    self.fail(
                        _("{name} {filename!r} already exists.").format(
                            name=self.name.title(), filename=format_filename(value)
                        ),
                        param,
                        ctx,
                    )

                if self.resolve_path:
                    rv = os.path.realpath(rv)

                return self.coerce_path_result(rv)

            if self.resolve_path:
                rv = os.path.realpath(rv)
'''
super_argument = '        super().__init__(param_decls, required=required, help=help, **attrs)\n'
usage = '        return [self.make_metavar(ctx)]\n'
usage_hidden = '        if self.hidden:\n            return []\n        return [self.make_metavar(ctx)]\n'
arguments = '        args = [param for param in self.get_params(ctx) if isinstance(param, Argument)]\n'
arguments_visible = '''        args = [
            param for param in self.get_params(ctx)
            if isinstance(param, Argument) and not param.hidden
        ]
'''
info = '            "name": self.name,\n'
info_usage = '            "name": self.name,\n            "usage": self.get_usage(ctx),\n'
REFERENCES = {
    2683: [edit(CORE, 'Command.format_help_text', help_text,
                help_text + '            text = text.replace("%(prog)s", ctx.command_path)\n'),
           edit(CORE, 'Command.format_epilog', epilog,
                epilog + '            epilog = epilog.replace("%(prog)s", ctx.command_path)\n')],
    1428: [edit(TYPES, 'Path.__init__', path_exists,
                '        if exists and must_not_exist:\n'
                '            raise ValueError("exists and must_not_exist cannot both be true")\n'
                '        self.must_not_exist = must_not_exist\n' + path_exists, keyword_only_flag='must_not_exist'),
           edit(TYPES, 'Path.convert', path_check, path_reject)],
    3788: [edit(CORE, 'Argument.__init__', super_argument, '        self.hidden = hidden\n' + super_argument,
                keyword_only_flag='hidden'),
           edit(CORE, 'Argument.get_usage_pieces', usage, usage_hidden),
           edit(CORE, 'Command.format_arguments', arguments, arguments_visible)],
    2992: [edit(CORE, 'Command.to_info_dict', info, info_usage)],
}
REVIEWS = {
    2683: 'CVP-001. Full help and epilog replace only the approved token at render time and still use the existing formatter. Short help, version handling and signatures remain intact.',
    1428: 'CVP-001. Only Path.__init__ and Path.convert change. The approved keyword-only boolean defaults to False and leaves prior positional arguments intact. lstat checks the original entry even with resolve_path enabled. The code does not write to the filesystem or promise atomic overwrite protection.',
    3788: 'CVP-001. The approved keyword-only boolean defaults to False. Changes are limited to argument construction, generated usage pieces and help row selection. Parsing, callbacks, diagnostics, completion and info-dict methods are retained.',
    2992: 'CVP-001. The sole added key is the result of the command usage hook in the given context. Existing keys, signature and group recursion are retained. Exact dictionary snapshots in the existing suite are expected to detect the added key.',
}


def author_references():
    repo = Path('target/click').resolve()
    baseline, modes = capture_git_snapshot(repo)
    enforce_clean_baseline(baseline, HEAD)
    for number, edits in REFERENCES.items():
        scope = {(item['path'], item['function']) for item in edits}
        contract = contract_data(number, TASKS[number][1])
        permissions = {entry for decision in contract['decisions'] for entry in decision['authorized_scope']}
        with provision_workspace(repo, baseline, modes, workspace_root=Path.cwd(), additions={}, test_roots=set()) as checkout:
            patch = apply_reference(checkout, [ReferenceEdit.model_validate(item) for item in edits], scope,
                                    authorized_flag_scopes=permissions)
        write(ROOT / str(number) / 'reference.json', dict(authored_by='Codex', method='offline_authored_replacement',
              independent_agent_separation=False, edits=edits))
        print(number, sha256(patch.encode()).hexdigest())


if __name__ == '__main__':
    author_references()

