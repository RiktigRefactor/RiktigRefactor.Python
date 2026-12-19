from lib import __getattribute__ as get_from_lib

assert get_from_lib("hel" + "per")() == 1
