from collections import Counter
from hashlib import sha256

import pytest

from repoforge.intel.errors import RepoForgeError
from repoforge.reference import ReferenceEdit, replace_function_body
from repoforge.test_generation import _render_additions
from repoforge.verification import (
    mutation_killed, nop_passed, oracle_passed, read_test_additions, regression_passed,
)


def test_reference_edit_preserves_declarations_and_rejects_new_imports():
    source = "def display(value=None):\n    return value\n"
    edit = ReferenceEdit(
        path="src/module.py", function="display", before="    return value\n",
        after="    return str(value)\n",
    )
    assert replace_function_body(source, edit) == "def display(value=None):\n    return str(value)\n"
    with pytest.raises(RepoForgeError, match="new imports"):
        replace_function_body(source, edit.model_copy(update={"after": "    import pathlib\n    return value\n"}))
    with pytest.raises(RepoForgeError, match="outside the approved"):
        replace_function_body(source, edit.model_copy(update={"after": "    return value\n\ndef extra():\n    pass\n"}))
    with pytest.raises(RepoForgeError, match="whole-line"):
        replace_function_body(source, edit.model_copy(update={"before": "value\n"}))


def test_independent_patch_rejects_extras_and_hash_mismatch():
    files = {"tests/test_generated.py": b"def test_example():\n    assert True\n"}
    digests = {name: sha256(data).hexdigest() for name, data in files.items()}
    patch = _render_additions(files)
    assert read_test_additions(patch, digests) == files
    with pytest.raises(RepoForgeError, match="canonical"):
        read_test_additions(patch + "unexpected\n", digests)
    with pytest.raises(RepoForgeError, match="hash"):
        read_test_additions(patch.replace("True", "False"), digests)


def test_nop_and_oracle_enforce_exact_case_identities():
    expected = Counter({("test_example[one]", "assertion_failure"): 1})
    nop = {"status": "assertion_failures_observed",
           "cases": [{"node": "test_example[one]", "outcome": "assertion_failure"}]}
    assert nop_passed(nop, expected)
    assert not nop_passed({**nop, "status": "execution_or_collection_failure"}, expected)
    assert not nop_passed({**nop, "cases": [{"node": "test_example[two]", "outcome": "assertion_failure"}]}, expected)
    oracle = {"status": "passed_on_baseline", "cases": [{"node": "test_example[one]", "outcome": "passed"}]}
    assert oracle_passed(oracle, expected)
    assert not oracle_passed({**oracle, "cases": []}, expected)
    assert not oracle_passed({**oracle, "cases": [{"node": "test_example[one]", "outcome": "skipped"}]}, expected)
    assert mutation_killed(nop, oracle, expected, "test_example")
    assert not mutation_killed(nop, nop, expected, "test_example")
    assert not mutation_killed(nop, oracle, expected, "test_other")


def test_regression_rejects_matching_totals_with_different_cases():
    before = {"exit_code": 0, "pytest_summary": "1 passed", "counts": {"passed": 1, "xpassed": 0},
              "cases": [{"node": "test_existing", "outcome": "passed"}]}
    assert regression_passed(before, before)
    assert not regression_passed(before, {**before, "cases": [{"node": "test_replacement", "outcome": "passed"}]})
