class C:
    x = 5
    out = []
    for i in range(2):
        out.append(x if i == 0 else 0)  # [x if i == 0 else 0]
        if i == 0:
            del x


print(C.out)
assert C.out == [5, 0]
