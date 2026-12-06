def report(numbers):
    for number in numbers:
        def _extracted1(number):
            if (double := number * 2) and double > 2:
                print(double)
            return double
        double = _extracted1(number)


report([1, 2])
