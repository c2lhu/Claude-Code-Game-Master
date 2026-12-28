"""The purse: gold on the sheet's `gold`, other coins in `coins` ({"pp": 100, "sp": 21}).

Coins written as items ("Pouch of 100 platinum pieces") are money no one counts, and money
written both ways is counted twice.
"""

import re
from typing import Any, Dict, List, Optional, Tuple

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
    if _WORTH_ITEM.search(str(item)) and not re.search(r"\bheld\b", str(item), re.I):
        return ("[NOTE] this has a price: take it off the items and write it as treasure (treasure \"<name>\" add "
                "\"gems\" 200 --count 15), so that it counts in the total the player sees")
    if _COIN_ITEM.search(str(item)) and not re.search(r"\b(each|worth|held|value)\b", str(item), re.I):
        return ("[NOTE] this is money: take it off the items and put it in the purse (gold \"<name>\" +100pp). Only money "
                "held for someone else stays an item (\"... held for the town\"), and then it is NOT in the purse too")
    return None


# ---------------------------------------------------------------- gems, jewels, art: what it is worth

_IN_GP = {"ep": .5, "sp": .1, "cp": .01}
_WORTH_ITEM = re.compile(r"\b\d[\d,.]*\s*(?:gp|gold)\b.*\beach\b|\b(?:worth|value)\b.*\b\d[\d,.]*\s*(?:gp|gold)\b"
                         r"|\b\d+\s+(?:\w+\s+)?(?:gems?|jewels?|gemstones?|diamonds?|rubies|emeralds?|sapphires?|pearls?)\b",
                         re.I)


def valuables(sheet: Dict[str, Any]) -> List[Dict[str, Any]]:
    raw = sheet.get("valuables")
    return [v for v in raw if isinstance(v, dict) and v.get("name")] if isinstance(raw, list) else []


def _count(v: Dict[str, Any]) -> int:
    return max(1, int(_num(v.get("count")) or 1))


def label(v: Dict[str, Any]) -> str:
    return f"{_count(v)} {v['name']}" if _count(v) > 1 else str(v["name"])


def total(sheet: Dict[str, Any], pp_in_gp: float = 10) -> float:
    """Everything in gold pieces: coins, and valuables at what they are thought to be worth."""
    coins = sheet.get("coins") if isinstance(sheet.get("coins"), dict) else {}
    rate = {**_IN_GP, "pp": pp_in_gp}
    return _tidy(_num(sheet.get("gold")) + sum(_num(coins.get(c)) * rate[c] for c in COINS)
                 + sum(_count(v) * _num(v.get("each")) for v in valuables(sheet)))


def listing(sheet: Dict[str, Any], pp_in_gp: float = 10) -> str:
    rows = [f"Coins: {line(sheet)}"]
    for v in valuables(sheet):
        each = _num(v.get("each"))
        rows.append(f"{label(v)}: " + (f"{_tidy(each * _count(v))} gp" + (f" ({_tidy(each)} each)" if _count(v) > 1 else "")
                                       if each else "not appraised"))
    return "\n".join(rows + [f"TOTAL: {int(total(sheet, pp_in_gp))} gp"])


def add_valuable(sheet: Dict[str, Any], name: str, each: float = 0, count: int = 1) -> None:
    if count < 1 or each < 0:
        raise ValueError("a valuable needs a count of at least 1 and a worth of 0 or more")
    kept = valuables(sheet)
    same = next((v for v in kept if v["name"].lower() == name.strip().lower()), None)
    if same and _num(same.get("each")) in (each, 0):
        if not _num(same.get("each")) and each and count == _count(same):
            same["each"] = _tidy(each)                  # appraised at last
        else:
            same.update(count=_count(same) + count, each=_tidy(each))
    else:
        kept.append({"name": name.strip(), "count": count, "each": _tidy(each)})
    sheet["valuables"] = kept


def take_valuable(sheet: Dict[str, Any], name: str, count: int = None) -> Tuple[Dict[str, Any], int]:
    """Take some (all without a count) of a valuable off the sheet: sold, given or lost."""
    kept, want = valuables(sheet), name.strip().lower()
    hit = next((v for v in kept if v["name"].lower() == want), None) or \
        next((v for v in kept if want and want in label(v).lower()), None)
    if not hit:
        raise ValueError(f"no valuable '{name}' ({', '.join(map(label, kept)) or 'there are none'})")
    n = _count(hit) if count is None else count
    if not 1 <= n <= _count(hit):
        raise ValueError(f"there are {_count(hit)} {hit['name']}, not {n}")
    left = _count(hit) - n
    sheet["valuables"] = [({**v, "count": left} if v is hit else v) for v in kept if v is not hit or left]
    return hit, n


def treasure(sheet: Dict[str, Any], args: Any, pp_in_gp: float = 10) -> Tuple[bool, str]:
    """One `treasure` command on a sheet: (did it change, what to print)."""
    if not args.what:
        return False, listing(sheet, pp_in_gp)
    name = args.item or ""
    if not name:
        raise ValueError("name the valuable, e.g. \"gems\"")
    if args.what == "add":
        add_valuable(sheet, name, args.each, args.count or 1)
        said = f"added {args.count or 1} {name}"
    else:
        hit, n = take_valuable(sheet, name, args.count)
        said = f"{n} {hit['name']} gone"
        if args.what == "sell":
            got = args.price if args.price is not None else n * _num(hit.get("each"))
            if got <= 0:
                raise ValueError(f"nobody has said what {hit['name']} is worth: sell it with --for <gp>")
            change(sheet, got)
            said = f"sold {n} {hit['name']} for {_tidy(got)} gp"
    return True, f"{said}\n{listing(sheet, pp_in_gp)}"


def treasure_parser(sub) -> None:
    p = sub.add_parser("treasure", help="Gems, jewels, art: what they are worth, and the total wealth")
    p.add_argument("name")
    p.add_argument("what", nargs="?", choices=["add", "sell", "remove"])
    p.add_argument("item", nargs="?")
    p.add_argument("each", nargs="?", type=float, default=0, help="gp for one; leave out until appraised")
    p.add_argument("--count", type=int)
    p.add_argument("--for", dest="price", type=float, help="gp for all that is sold (default: what they are worth)")
