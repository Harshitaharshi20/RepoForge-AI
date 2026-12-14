from fixtures.milestone6.author import ROOT, write
from fixtures.milestone6.references import CORE, TYPES, REVIEWS, edit, epilog, info, info_usage, path_reject, usage, usage_hidden

HASHES = {
    2683: '900ddc0f222d02a37cb16109af7ab89ee3765128d98e7320bc414c848bf88525',
    1428: 'f845568e8b2438c6908aabedd947df1fa2d0441e9e37412c59946ac59728a933',
    3788: '3c977200fc2000a5016736e331517da348f0101f1bf8aa5e280aba6c418060fa',
    2992: '705fbc3eadd37f41c92d965f94d45312261834f672e1155af3fc9c7eaf46e9d4',
}
MUTATIONS = {
    2683: ('unexpanded_epilog', 'test_full_help_and_epilog', edit(CORE, 'Command.format_epilog',
        epilog + '            epilog = epilog.replace("%(prog)s", ctx.command_path)\n', epilog)),
    1428: ('allow_existing_paths', 'test_reject_existing', edit(TYPES, 'Path.convert',
        path_reject, path_reject.replace('                    self.fail(\n                        _("{name} {filename!r} already exists.").format(\n                            name=self.name.title(), filename=format_filename(value)\n                        ),\n                        param,\n                        ctx,\n                    )\n',
                                        '                    return self.coerce_path_result(rv)\n'))),
    3788: ('visible_usage_metavar', 'test_generated_help', edit(CORE, 'Argument.get_usage_pieces', usage_hidden, usage)),
    2992: ('missing_usage_field', 'test_root_and_nested_usage', edit(CORE, 'Command.to_info_dict', info_usage, info)),
}

for number, (name, check, mutation) in MUTATIONS.items():
    write(ROOT / str(number) / 'verification_plan.json', dict(reviewed_reference_sha256=HASHES[number],
          reviewed_by='Codex', review=REVIEWS[number], mutations=[dict(id=name, expected_test=check, edit=mutation)]))
