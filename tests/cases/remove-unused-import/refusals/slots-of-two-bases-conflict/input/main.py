try:
    import report
except (TypeError, ValueError):
    failed = True
else:
    failed = False
assert failed
