try:
    try:
        raise ExceptionGroup('g', [ValueError(1), KeyError(2)])
    except* ValueError:
        try:
            raise
        except BaseExceptionGroup:
            # [
            raise
            # ]
    except* KeyError:
        raise
except BaseExceptionGroup as group:
    names = [type(e).__name__ for e in group.exceptions]
    print(names)
    assert names == ['ValueError', 'KeyError']
