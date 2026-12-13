import subprocess

import prices


def names_in_another_python(code):
    return subprocess.run("/usr/bin/env python3 -", input=code, shell=True, capture_output=True, text=True).stdout


assert prices.price(1) == 3
