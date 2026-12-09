from pkg.cli import run_helper, main

assert main() == "hi"
assert run_helper() == "help"
