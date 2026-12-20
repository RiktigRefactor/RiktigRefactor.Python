def get():
    try:
        return qq  # |qq
    except NameError:
        return 'unset'


print(get())
assert get() == 'unset'
qq = 1
