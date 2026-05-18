import pytest

from app.utils.validators import is_valid_phone, normalize_phone


@pytest.mark.parametrize(
    "raw",
    [
        "not-a-phone",   # letters make it invalid
        "123",           # too short (< 7 digits)
        "$$$$",          # no digits at all
    ],
)
def test_invalid_phone_formats(raw: str) -> None:
    assert is_valid_phone(raw) is False


def test_none_and_blank_phone_are_valid() -> None:
    """Optional field — absent or blank must not trigger a validation error."""
    assert is_valid_phone(None) is True
    assert is_valid_phone("   ") is True


def test_normalize_strips_whitespace() -> None:
    assert normalize_phone("  555-1234  ") == "555-1234"
    assert normalize_phone(None) is None
