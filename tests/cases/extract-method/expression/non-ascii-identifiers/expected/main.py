def extracted(größe2):
    return größe2 * 2

def doubled(größe):
    größe2 = größe + 1
    return extracted(größe2)


assert doubled(1) == 4
