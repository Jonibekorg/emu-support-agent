"""Adds up domestic delivery prices. The model reads the table, but our code does the arithmetic.

In a real test the model did not think before it answered, and two of five sums were wrong.
"""

import math
import re
from collections.abc import Iterable
from typing import Any

from app.ai import Tool

MAX_KG = 20  # Above it, the price card has other rates that depend on the weight.

CALCULATE_PRICES = Tool(
    name="calculate_prices",
    description=(
        "Adds up prices for more than 1 kg inside Uzbekistan: first kg + every next kg. Always use "
        "it instead of adding up yourself. Put everything into one call: all zones and, if the "
        "answer needs them, all distance groups. Search first: the numbers must come from the "
        "price table in the passages. Not for international prices."
    ),
    parameters={
        "type": "object",
        "properties": {
            "weight_kg": {"type": "number", "description": "The weight of the parcel."},
            "zones": {
                "type": "array",
                "description": "One item for every price that the answer needs.",
                "items": {
                    "type": "object",
                    "properties": {
                        "zone": {"type": "string", "description": "For example: 0-zona, shahar"},
                        "first_kg": {
                            "type": "integer",
                            "description": "The price of the first kg, for example 32000",
                        },
                        "next_kg": {
                            "type": "integer",
                            "description": "The price of every next kg, for example 4000",
                        },
                    },
                    "required": ["zone", "first_kg", "next_kg"],
                },
            },
        },
        "required": ["weight_kg", "zones"],
    },
)


def calculate_prices(args: dict[str, Any], passages: Iterable[str]) -> dict[str, Any]:
    """Returns the totals, or an explanation that helps the model to correct itself."""
    weight, zones = args.get("weight_kg"), args.get("zones")
    if not _is_number(weight) or not 0 < weight < 100_000:
        return {"error": "weight_kg must be a number above 0"}
    if weight > MAX_KG:
        return {
            "error": f"Above {MAX_KG} kg other rates begin. Give the rates from the table and send "
            "the customer to the calculator on emu.uz."
        }
    if not isinstance(zones, list) or not zones:
        return {"error": "zones is missing"}

    # The FAQ says that 300 g cost as much as 1 kg. For the next kilograms we assume the same.
    counted_kg = math.ceil(weight)
    text = "\n".join(passages)
    totals = []
    for zone in zones:
        row = zone if isinstance(zone, dict) else {}
        first, following = row.get("first_kg"), row.get("next_kg")
        if not _is_price(first) or not _is_price(following):
            return {"error": "Every zone needs first_kg and next_kg as whole numbers"}
        for price in (first, following):
            if not _is_in(int(price), text):
                return {"error": f"{price} is not in the passages. Copy the prices exactly."}
        total = int(first) + (counted_kg - 1) * int(following)
        totals.append({"zone": str(row.get("zone", ""))[:50], "total": _spaced(total)})
    note = "The prices are ready. Answer the customer now. Do not calculate other prices."
    if counted_kg != weight:
        note += (
            f" Say that the price is for {counted_kg} full kg, and that the calculator on emu.uz "
            "shows the exact price."
        )
    return {"counted_kg": counted_kg, "totals": totals, "note": note}


def _is_number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _is_price(value: object) -> bool:
    return _is_number(value) and 0 < value < 1_000_000_000 and value == int(value)


def _spaced(price: int) -> str:
    return f"{price:,}".replace(",", " ")


def _is_in(price: int, text: str) -> bool:
    """The price card writes 32 000, with a space."""
    pattern = r"\s?".join(_spaced(price).split(" "))
    return re.search(rf"(?<!\d){pattern}(?!\d)", text) is not None
