import pytest

from billing.templatetags.billing_format import format_fcfa


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (1250000, "1\N{NO-BREAK SPACE}250\N{NO-BREAK SPACE}000 FCFA"),
        (0, "0 FCFA"),
        (-1250, "-1\N{NO-BREAK SPACE}250 FCFA"),
    ],
)
def test_fcfa_format_has_nonbreaking_group_separators(value, expected):
    assert format_fcfa(value) == expected
