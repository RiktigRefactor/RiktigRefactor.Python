class Report:
    shown = []
    for value in (1, 2, 3):
        if value > 1:  # |if
            if (value
                    .bit_length() == 2):
                text = """\
value:
    {}
"""
                shown.append(text.format(value))


assert Report.shown == ["value:\n    2\n", "value:\n    3\n"]
