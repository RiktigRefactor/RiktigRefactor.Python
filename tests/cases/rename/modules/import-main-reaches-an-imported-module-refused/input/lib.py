def size_of_the_script():
    import __main__

    return getattr(__main__, "settings").size
