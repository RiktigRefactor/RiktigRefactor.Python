from unittest import mock

mock.patch("lib.__all__", ["helper"], create=True).start()
