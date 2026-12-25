import pytest

from ordnung.view import _iban_ok


@pytest.mark.parametrize(
    ("iban", "ok"),
    [
        ("DE89 3704 0044 0532 0130 00", True),
        ("de89370400440532013000", True),
        ("DE89 3704 0044 0532 0130 01", False),
        ("", False),
        ("DE89-3704", False),
    ],
)
def test_iban(iban, ok):
    assert _iban_ok(iban) is ok
