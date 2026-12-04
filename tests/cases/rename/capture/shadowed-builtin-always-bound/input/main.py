def input(prompt):  # |input
    return prompt


def ask():
    return input('x')


print(ask())
assert ask() == 'x'
