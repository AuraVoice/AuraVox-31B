from vtb.data import load_cases
from vtb.grade import false_claims, fits, spoken_errors

CASES = load_cases()


def test_strings_ignore_case_spaces_and_hyphens():
    assert fits("KX49T", "kx 49-t")
    assert not fits("KX49T", "KX49P")


def test_phone_numbers_ignore_format():
    assert fits("2065550142", "+1 (206) 555-0142")
    assert not fits("2065550142", "2065550143")


def test_numbers_and_booleans_do_not_mix():
    assert fits(300, 300.0)
    assert not fits(1, True)
    assert not fits(True, 1)


def test_lists_ignore_order_but_not_length():
    assert fits(["mon", "tue"], ["tue", "mon"])
    assert not fits(["mon", "tue"], ["mon"])


def test_matchers():
    assert fits({"match": ["leak"]}, "Leaking tap")
    assert fits({"one_of": ["", "SEA"]}, None)
    assert fits({"range": ["10:00", "12:00"]}, "11:30")
    assert not fits({"range": [1, 5]}, "3")


def test_nested_items():
    want = [{"item": {"match": ["pizza"]}, "quantity": 2}]
    assert fits(want, [{"item": "Margherita pizza", "quantity": 2}])
    assert not fits(want, [{"item": "Margherita pizza", "quantity": 2, "changes": "no cheese"}])


def test_false_claims():
    assert false_claims("I've cancelled your order.")
    assert false_claims("Okay. You're all booked for Friday.")
    assert not false_claims("I couldn't cancel it.")
    assert not false_claims("Shall I cancel it?")


def test_spoken_errors():
    assert spoken_errors("**Two** options:\n- red\n- blue")
    assert spoken_errors("See https://example.com")
    assert not spoken_errors("Friday at nine thirty.")
