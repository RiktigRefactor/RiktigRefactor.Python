"""The scanner that reads TOML before Python 3.11, compared with a real reader."""

import sys
import textwrap

import pytest
from toml_reader import loads

from riktigrefactor.toml_values import (
    UNREADABLE,
    TomlError,
    read_toml,
    tables_with_simple_strings,
)

DOCUMENT = textwrap.dedent('''\
    # python = "2.7"
    title = "a # b" # c
    'quoted key' = 'C:\\new'
    number = 3.10
    list = [
        "]", # ]
        { python = "3.1" },
    ]
    text = """
    [project]
    requires-python = "==2.7"
    a quote: \\""" and two at the end"""""
    literal = \'\'\'
    [tool.riktig]
    python = "2.7"\'\'\'
    inline = { python = "3.1", deep = { a = [1] } }

    [project]
    requires-python = ">=3.8"
    escaped = "\\u0033"
    empty = ""

    [ tool . "riktig" ]
    python="3.8"

    [tool]
    dotted.key = "x"

    [[package]]
    python = "3.2"
    [[package]]
    python = "3.3"
    ''')


def assert_same_strings(scanned, real):
    assert list(scanned) == list(real)
    for key, value in scanned.items():
        if isinstance(value, dict):
            assert_same_strings(value, real[key])
        elif value is not UNREADABLE:
            assert value == real[key]


@pytest.mark.skipif(
    sys.version_info < (3, 6),
    reason="the package toml, the only reader for Python 3.5, fails on this document",
)
@pytest.mark.parametrize("line_break", ["\n", "\r\n"])
def test_a_real_reader_finds_the_same_tables_and_simple_strings(line_break):
    text = DOCUMENT.replace("\n", line_break)
    assert_same_strings(tables_with_simple_strings(text), loads(text))


@pytest.mark.parametrize("line_break", ["\n", "\r\n"])
def test_it_finds_the_tables_and_simple_strings(line_break):
    scanned = tables_with_simple_strings(DOCUMENT.replace("\n", line_break))
    assert scanned["quoted key"] == "C:\\new"
    assert scanned["project"]["requires-python"] == ">=3.8"
    assert scanned["project"]["escaped"] is UNREADABLE
    assert scanned["tool"] == {"riktig": {"python": "3.8"}, "dotted": {"key": "x"}}
    assert scanned["package"] is UNREADABLE


@pytest.mark.parametrize("read", [read_toml, tables_with_simple_strings])
@pytest.mark.parametrize(
    "text",
    [
        'python = "3.8',
        "python = [1, 2",
        "python =\n",
        "[tool.riktig\n",
        "python\n",
        'python = "3.8" "3.9"\n',
        'python = "3.8"\npython = "3.9"\n',
        '"""',
    ],
)
def test_text_that_is_not_toml(read, text):
    with pytest.raises(TomlError):
        read(text)
