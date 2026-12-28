"""The purse: gold on the sheet's `gold`, other coins in `coins` ({"pp": 100, "sp": 21}).

Coins written as items ("Pouch of 100 platinum pieces") are money no one counts, and money
written both ways is counted twice.
"""

import re
from typing import Any, Dict, Optional, Tuple

COINS = ("pp", "ep", "sp", "cp")
_WORDS = {"gp": "gp", "gold": "gp", "pp": "pp", "platinum": "pp", "ep": "ep", "electrum": "ep",
          "sp": "sp", "silver": "sp", "cp": "cp", "copper": "cp"}
_AMOUNT = re.compile(r"\s*([+-]?\d+(?:\.\d+)?)\s*([a-z]*)\s*", re.I)
_COIN_ITEM = re.compile(r"\b\d+\s+(?:(?:gp|pp|ep|sp|cp)\b|(?:gold|platinum|electrum|silver|copper)"
                        r"(?:\s+(?:pieces?|coins?)\b|\s+and\b|\s*[(,;]|\s*$))", re.I)


def _num(value: Any) -> float:
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else 0


def _tidy(value: float):
    value = round(value, 2)
    return int(value) if value == int(value) else value


def parse_amount(text: str) -> Tuple[float, str]:
    """'+50' -> (50, 'gp'); '-3 sp' -> (-3, 'sp'); '100pp' -> (100, 'pp')."""
    m = _AMOUNT.fullmatch(str(text))
    coin = _WORDS.get((m[2] or "gp").lower()) if m else None
    if not coin:
        raise ValueError(f"'{text}' is not an amount of money; write +50, -10, +100pp or -3sp")
    return _tidy(float(m[1])), coin


def line(sheet: Dict[str, Any]) -> str:
    """'524 gp, 100 pp, 21 sp'."""
    coins = sheet.get("coins") if isinstance(sheet.get("coins"), dict) else {}
    return ", ".join([f"{_tidy(_num(sheet.get('gold')))} gp"]
                     + [f"{_tidy(_num(coins[c]))} {c}" for c in COINS if _num(coins.get(c))])


def change(sheet: Dict[str, Any], amount: float, coin: str = "gp") -> None:
    """Add or spend. Money that isn't there can't be spent."""
    coins = dict(sheet["coins"]) if isinstance(sheet.get("coins"), dict) else {}
    have = _num(sheet.get("gold")) if coin == "gp" else _num(coins.get(coin))
    left = _tidy(have + amount)
    if amount < 0 and left < 0:
        raise ValueError(f"the purse holds {line(sheet)}, not {_tidy(-amount)} {coin}: nothing was spent")
    if coin == "gp":
        sheet["gold"] = left
        return
    coins[coin] = left
    sheet["coins"] = {c: coins[c] for c in COINS if _num(coins.get(c))}


def item_note(item: str) -> Optional[str]:
    """A line for the GM when what goes among the items is money."""
    if _COIN_ITEM.search(str(item)) and not re.search(r"\b(each|worth|held|value)\b", str(item), re.I):
        return ("[NOTE] this is money: take it off the items and put it in the purse (gold \"<name>\" +100pp). Only money "
                "held for someone else stays an item (\"... held for the town\"), and then it is NOT in the purse too")
    return None
