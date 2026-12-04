def make(numbers):
    made = []
    for number in numbers:
        # [
        double = number * 2
        class Holder:
            def get(self):
                return double
        made.append(Holder())
        # ]
    return made


assert [holder.get() for holder in make([1, 2, 3])] == [6, 6, 6]
