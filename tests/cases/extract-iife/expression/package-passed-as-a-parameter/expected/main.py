def total():
    import rates.standard

    return (lambda rates: rates.standard.RATE + rates.BASE)(rates)


assert total() == 7
