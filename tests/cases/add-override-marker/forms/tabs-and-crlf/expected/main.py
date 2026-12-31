from _override import override


class Price:
	def total(self):
		return 1


class Rounded(Price):
	@property
	def name(self):
		return "x"

	@override
	def total(self):
		return 2


assert Rounded().total() == 2
