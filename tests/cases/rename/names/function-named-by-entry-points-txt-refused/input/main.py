import configparser
import pkgutil

entry_points = configparser.ConfigParser()
entry_points.read("demo.egg-info/entry_points.txt")
assert pkgutil.resolve_name(entry_points["console_scripts"]["make-it"])() == "made"
