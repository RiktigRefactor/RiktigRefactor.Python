from riktigrefactor.methods_of_containers import arguments_given_back


def test_a_lookup_gives_back_its_default_and_never_its_key() -> None:
    assert arguments_given_back("get") == {1}
    assert arguments_given_back("setdefault") == {1}
    assert arguments_given_back("pop") == {1}


def test_set_operations_give_back_what_their_arguments_hold() -> None:
    assert arguments_given_back("union") >= {0, 1}
    assert arguments_given_back("intersection") >= {0, 1}


def test_copies_and_views_give_back_no_argument() -> None:
    assert arguments_given_back("copy") == set()
    assert arguments_given_back("items") == set()


def test_a_method_that_never_runs_is_unknown() -> None:
    assert arguments_given_back("total") is None
