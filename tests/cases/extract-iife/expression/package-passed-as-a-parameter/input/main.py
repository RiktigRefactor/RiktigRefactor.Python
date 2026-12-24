def total():
    import rates.standard

    return rates.standard.RATE + rates.BASE  # [rates.standard.RATE + rates.BASE]


assert total() == 7
