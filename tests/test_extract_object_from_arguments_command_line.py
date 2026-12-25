"""The forms in which the command line takes the parameters to group."""

import pytest

from riktigrefactor import cli

PROGRAM = """def quote(sku, price, qty):
    return sku, price * qty


quote("A1", 2, 3)
"""


@pytest.mark.parametrize(
    "form",
    [
        ["--parameters", "price,qty"],
        ["--parameters", "price", "qty"],
        ["--parameter", "price", "--parameter", "qty"],  # an older form
    ],
)
def test_the_parameters_to_group(tmp_path, form):
    (tmp_path / "main.py").write_bytes(PROGRAM.encode())
    command = ["extract-object-from-arguments", "--experimental", "--workspace"]
    location = [str(tmp_path), "--file", "main.py", "--at", "1:5"]
    code = cli.main(
        [*command, *location, *form, "--type-name", "QuoteLine", "--apply"]
    )
    assert code == cli.EXIT_SUCCESS
    changed = (tmp_path / "main.py").read_text(encoding="utf-8")
    assert 'quote("A1", QuoteLine(2, 3))' in changed
