from riktigrefactor import cli


def test_inline_function_takes_inline_all_and_new_local_names(tmp_path, capsys):
    source = (
        "def double(number):\n"
        "    return number * 2\n"
        "\n"
        "\n"
        "def run(number):\n"
        "    return double(number + 1)\n"
    )
    (tmp_path / "app.py").write_text(source, encoding="utf-8", newline="")
    arguments = [
        "inline-function",
        "--workspace",
        str(tmp_path),
        "--file",
        "app.py",
        "--experimental",
        "--at",
        "6:12",
    ]
    assert cli.main([*arguments, "--selection-pattern", "double"]) == cli.EXIT_REFUSED
    assert "local-name-taken" in capsys.readouterr().err
    renamed = [
        *arguments,
        "--inline-all",
        "--new-local-name",
        "number=value",
        "--apply",
    ]
    assert cli.main(renamed) == cli.EXIT_SUCCESS
    assert (tmp_path / "app.py").read_text(encoding="utf-8") == (
        "def run(number):\n    value = number + 1\n    return value * 2\n"
    )


def test_a_new_local_name_without_equals_is_a_usage_error(tmp_path, capsys):
    (tmp_path / "app.py").write_text(
        "def f():\n    return 1\n", encoding="utf-8", newline=""
    )
    arguments = [
        "inline-function",
        "--workspace",
        str(tmp_path),
        "--file",
        "app.py",
        "--experimental",
        "--at",
        "1:5",
    ]
    assert cli.main([*arguments, "--new-local-name", "x"]) == cli.EXIT_ERROR
    assert "OLD=NEW" in capsys.readouterr().err
