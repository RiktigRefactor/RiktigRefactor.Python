class Page:
    def render(self, size, **options):  # |size
        return size, options


print(Page().render(1, width=2))
