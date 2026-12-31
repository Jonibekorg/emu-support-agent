"""The price calculator, with the real "Uygacha" table of the price card."""

import pytest

from app.prices import calculate_prices

TABLE = """0-zona 1-zona 2-zona 3-zona 4-zona
Shahar (1 kg) 32 000 45 000 47 000 49 000 53 000
Qo‘shilgan keyingi 1 kg 4 000 7 000 8 000 9 000 10 000"""
FIRST = [32000, 45000, 47000, 49000, 53000]
NEXT = [4000, 7000, 8000, 9000, 10000]


def calculate(weight, first=FIRST, following=NEXT):
    zones = [
        {"zone": f"{i}-zona", "first_kg": a, "next_kg": b}
        for i, (a, b) in enumerate(zip(first, following, strict=True))
    ]
    return calculate_prices({"weight_kg": weight, "zones": zones}, ["other passage", TABLE])


@pytest.mark.parametrize(
    ("weight", "counted", "totals"),
    [
        (0.3, 1, ["32 000", "45 000", "47 000", "49 000", "53 000"]),
        (1, 1, ["32 000", "45 000", "47 000", "49 000", "53 000"]),
        (5.2, 6, ["52 000", "80 000", "87 000", "94 000", "103 000"]),
        (10, 10, ["68 000", "108 000", "119 000", "130 000", "143 000"]),
        (20, 20, ["108 000", "178 000", "199 000", "220 000", "243 000"]),
    ],
)
def test_totals(weight, counted, totals):
    result = calculate(weight)
    assert result["counted_kg"] == counted
    assert [zone["total"] for zone in result["totals"]] == totals
    assert result["totals"][0]["zone"] == "0-zona"
    # The customer must know that we rounded up.
    assert (f"for {counted} full kg" in result["note"]) == (weight != counted)


@pytest.mark.parametrize("price", [33000, 2000, 5000, 320, 320004])
def test_invented_prices_are_refused(price):
    assert "not in the passages" in calculate(6, [price], [4000])["error"]
    assert "not in the passages" in calculate(6, [32000], [price])["error"]


def test_heavy_parcels_have_other_rates():
    assert "calculator" in calculate(20.5)["error"]


@pytest.mark.parametrize(
    "args",
    [
        {},
        {"weight_kg": "6", "zones": [{}]},
        {"weight_kg": True, "zones": [{}]},
        {"weight_kg": 0, "zones": [{}]},
        {"weight_kg": float("nan"), "zones": [{}]},
        {"weight_kg": 6},
        {"weight_kg": 6, "zones": []},
        {"weight_kg": 6, "zones": ["0-zona"]},
        {"weight_kg": 6, "zones": [{"first_kg": "32000", "next_kg": 4000}]},
        {"weight_kg": 6, "zones": [{"first_kg": 32000.5, "next_kg": 4000}]},
        {"weight_kg": 6, "zones": [{"first_kg": float("inf"), "next_kg": 4000}]},
    ],
)
def test_wrong_input_gets_an_explanation(args):
    assert list(calculate_prices(args, [TABLE])) == ["error"]
