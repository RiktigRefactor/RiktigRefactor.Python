from _override import override


class Price:
	def total(self):
		return 1


class Rounded(Price):
	@property
	def name(self):
		return "x"

	def total(self):  # |total
		return 2


assert Rounded().total() == 2
