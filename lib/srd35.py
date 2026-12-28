#!/usr/bin/env python3
"""
Read the actual D&D 3.5 rules text instead of remembering it.

  srd35.py "power attack" goblin          entries from the SRD, shortened
  srd35.py --full fireball                the whole entry
  srd35.py "sneak attack" "feature:rage"  a class feature (the prefix when a spell shares the name)
  srd35.py "rule:poison" "monster:elf"    the rule, not the spell; the stat block, not the race
  srd35.py "class:incarnate"              the class, when something else has that name
  srd35.py --grep "attacks of opportunity"   search every SRD entry
  srd35.py "mind flayer" swordsage        not in the SRD: falls through to other sites

The SRD (Open Game Content) is read from a static copy; the first run downloads it
(~140 pages) and everything after that is offline. Names outside it are looked up
live, one page each, on realmshelps.net (creatures) and dndtools.net (other books).
Pages are cached outside the repo in ~/.cache/gm-rules ($GM_RULES_CACHE).
Exit code 1 = something was not found: say so, never fill the gap from memory.
"""

import argparse
import html
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SRD = "https://ics.upjs.sk/~novotnyr/adnd/srd/"
BOOKS = "https://dndtools.net/"
CREATURES = "https://www.realmshelps.net/monsters/block/"
CACHE = Path(os.environ.get("GM_RULES_CACHE", Path.home() / ".cache/gm-rules"))
UA = {"User-Agent": "gm-rules-lookup/1.0 (personal reference use)"}
HEAD = re.compile(r"<h([1-6])[^>]*>(.*?)</h\1>", re.S | re.I)
SHORT = 1800
# Classes whose name is also a creature, feat or power: both are shown, the class first.
CLASS_FIRST = {"beguiler", "chameleon", "incarnate", "soul eater", "tempest"}


# Sites that could not be reached in this run: "not found" would then be a guess.
UNREACHED = []


def fetch(url, retries=2):
    try:
        return _fetch(url, retries)
    except urllib.error.HTTPError as e:
        if e.code not in (404, 410):
            UNREACHED.append(urllib.parse.urlsplit(url).netloc)
        raise
    except OSError:
        UNREACHED.append(urllib.parse.urlsplit(url).netloc)
        raise


def _fetch(url, retries=2):
    f = CACHE / re.sub(r"[^A-Za-z0-9.-]+", "_", url)[-150:]
    if f.exists() and f.stat().st_size:
        return f.read_text("utf8")
    for n in range(retries + 1):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as r:
                raw = r.read()
            break
        except urllib.error.HTTPError as e:
            if e.code < 500 or n == retries:
                raise
        except OSError:
            if n == retries:
                raise
        time.sleep(1 + n)
    try:
        text = raw.decode("utf8")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", "replace")
    if "Just a moment..." in text[:600]:
        raise OSError(f"{url} answers scripts with a browser check")
    CACHE.mkdir(parents=True, exist_ok=True)
    f.write_text(text, "utf8")
    return text


def plain(s):
    s = re.sub(r"<(script|style)\b.*?</\1>", " ", s, flags=re.S | re.I)
    s = re.sub(r"</(p|tr|li|h\d|table)>|<br\s*/?>", "\n", re.sub(r"[ \t\r\n]+", " ", s), flags=re.I)
    s = re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", "", html.unescape(re.sub(r"<[^>]+>", " ", s)).replace("’", "'"))
    return "\n".join(x for x in (re.sub(r"\s+", " ", line).strip() for line in s.split("\n")) if x)


def words(s):
    s = html.unescape(re.sub(r"<[^>]+>", " ", s)).lower().replace("’", "'").replace("'", "")
    return re.findall(r"[a-z]+|\d+", re.sub(r"\[[^\]]*\]", " ", s))


def key(s):
    """Order-free name key, so 'Mass Heal' finds 'Heal, Mass'."""
    return "".join(sorted(w for w in words(s) if w not in ("the", "of")))


def load():
    """All SRD entries as (key, title, url, html)."""
    pages = sorted(set(re.findall(r'href="([A-Za-z]+\.html)"', fetch(SRD))))
    with ThreadPoolExecutor(6) as ex:
        texts = list(ex.map(lambda p: fetch(SRD + p), pages))
    out = []
    for page, text in zip(pages, texts):
        heads = list(HEAD.finditer(text))
        for i, m in enumerate(heads):
            end = next((n.start() for n in heads[i + 1:] if n.group(1) <= m.group(1)), len(text))
            title = " ".join(plain(m.group(2)).split())
            anchor = re.search(r'name="([^"]+)"', m.group(0))
            if title:
                out.append((key(title), title, SRD + page + ("#" + anchor.group(1) if anchor else ""),
                            text[m.start():end]))
    return out


def find(entries, name):
    """SRD entries with this name: longest real text first, spells and powers before
    a namesake skill, epic versions last."""
    k = key(name)
    hits = [e for e in entries if k in (e[0], key(re.sub(r"\(.*?\)", "", e[1])))] or \
           [e for e in entries if key(e[1].split(",")[-1]) == k]          # "Angel, Planetar"
    hits.sort(key=lambda e: (len(plain(e[3])) < 60, "epic" in e[2],
                             not re.search(r"Hit Die\s*:\s*d\d", plain(e[3])[:600]),      # a class
                             0 if re.search(r"/spells[A-Z]", e[2]) else 1 if "/psionicPowers" in e[2] else 2))
    seen, out = set(), []
    for e in hits:                                                         # same text on several pages
        k = key(plain(e[3]))
        if k not in seen:
            seen.add(k)
            out.append(e)
    return out


CORE = "barbarian bard cleric druid fighter monk paladin ranger rogue sorcerer wizard".split()
ALIASES = {"turn undead": "turn or rebuke undead", "rebuke undead": "turn or rebuke undead",
           "5-foot step": "take 5-foot step", "five-foot step": "take 5-foot step", "readying an action": "ready",
           "ready an action": "ready", "attack of opportunity": "attacks of opportunity", "grappled": "grappling",
           "negative level": "energy drain and negative levels", "ability damage": "ability score loss",
           "ability drain": "ability score loss", "starvation": "starvation and thirst", "swimming": "swim",
           # a player's race; "monster:elf" is the stat block
           "human": "humans", "elf": "elves", "dwarf": "dwarves", "gnome": "gnomes", "halfling": "halflings",
           "half-elf": "half-elves", "half-orc": "half-orcs"}
# Pages whose entries are labelled lines or table rows, not headings.
LINES = ("abilitiesAndConditions", "weapons", "armor", "goodsAndServices", "specialMaterials", "injuryAndDeath",
         "magicItemsAW", "magicItemsICA", "magicItemsPRR", "magicItemsSSW", "magicItemsWI", "magicItemsCreation",
         "initiativeAndAoO", "combatModifiers", "specialAttacks", "actionsInCombat", "movement", "carryingAndExploration", "wildernessAndEnvironment")
# The SRD leaves out the wizards' names: Melf's Acid Arrow is Acid Arrow there.
WIZARDS = re.compile(r"^(bigby|drawmij|evard|leomund|melf|mordenkainen|nystul|otiluke|otto|rary|tasha|tenser)['\u2019]?s ", re.I)
_SIZE_OR_AGE = re.compile(r"^(fine|diminutive|tiny|small|medium|large|huge|gargantuan|colossal|elder|greater|wyrmling|very young|"
                          r"young adult|young|juvenile|mature adult|adult|very old|old|ancient|great wyrm|wyrm) ", re.I)


def line_entry(name, pages=LINES):
    """[(page, text)] for what the SRD keeps in a table row or a labelled line: weapons,
    armour, goods, magic items, conditions."""
    out, want = [], key(re.sub(r"\(.*?\)", "", name)) or key(name)
    for page in pages:
        found = []
        try:
            lines = plain(fetch(f"{SRD}{page}.html")).split("\n")
        except OSError:
            continue
        for line in lines:
            label = re.match(r"([A-Z][^:]{1,60}?)\s*:\s+\S", line)
            row = re.match(r"([A-Z][A-Za-z',() -]+?)\s+(?:[\d\u2014+]|1/)", line)
            if any(m and key(re.sub(r"\(.*?\)", "", m.group(1))) == want for m in (label, row)) and line not in found:
                found.append(line)
        if found:
            out.append((page, "\n".join(found)))
    return out


def other_wording(entries, name):
    """The SRD's own name for something, as (note, entry): wizards' names, sizes and ages of
    monsters, and wands, scrolls and potions, which are priced by their spell."""
    name = re.sub(r"^(.+?) (wand|scroll|potion|oil)$", r"\2 of \1", name, flags=re.I)       # "haste potion"
    m = re.match(r"(wand|scroll|potion|oil) of (.+)", name, re.I)
    if m:
        price = {"wand": "750 gp x spell level x caster level, 50 charges", "scroll": "25 gp x spell level x caster level"}
        hits = [h for h in find(entries, m.group(2)) if "/spells" in h[2]]
        return [(f"{name}: {price.get(m.group(1).lower(), '50 gp x spell level x caster level')} "
                 "(level 0 counts as 1/2), plus costly components. The spell:", h) for h in hits[:1]]
    bare = re.sub(r"\s*\(.*?\)", "", re.sub(r"\s+\d+$", "", name)).strip()        # "fighter 4", "X (Y)"
    if bare != name and bare and find(entries, bare):
        return [(f"{name}:", h) for h in find(entries, bare)[:1]]
    if WIZARDS.match(name):
        rest = WIZARDS.sub("", name)
        return [(f"{name}:", h) for h in (find(entries, rest) or find(entries, f"mage's {rest}"))[:1]]
    if _SIZE_OR_AGE.match(name):
        return [(f"{name}: find its row in this entry", h) for h in find(entries, _SIZE_OR_AGE.sub("", name))[:1]]
    return []


def feature(entries, name):
    """[(class, text)] of a class feature: 'sneak attack', 'wild shape'. Base classes first."""
    out = []
    for _, title, url, page in entries:
        if "Hit Die" not in page[:3000]:        # cheap test first: cleaning the whole SRD takes seconds
            continue
        text = plain(page)
        if "epic" in url.lower() or not re.search(r"Hit Die\s*:\s*d\d", text[:600]) or re.search(r"class(es)?$", title, re.I):
            continue
        lines = text.split("\n")
        for i, line in enumerate(lines):
            m = re.match(r"([A-Z][A-Za-z' ]+?)\s*(?:\((?:Ex|Su|Sp)[^)]*\))?\s*:\s+\S", line)
            if m and key(m.group(1)) == key(name):
                end = next((j for j in range(i + 1, len(lines))
                            if re.match(r"[A-Z][A-Za-z' ]{2,34}(\([^)]*\))?\s*:\s", lines[j]) or lines[j].isupper()), len(lines))
                out.append((title.title(), "\n".join(lines[i:end])))
                break
    return sorted(out, key=lambda x: (x[0].lower() not in CORE, -len(x[1])))


def creature(name):
    """[(url, text)] from realmshelps.net; its blocks name the source book at the end."""
    url = CREATURES + urllib.parse.quote("_".join(w[:1].upper() + w[1:] for w in name.split()))
    try:
        text = plain(fetch(url))
    except OSError:
        return []
    m = re.search(r"Site Search:\s*(.+?)(?:\nHome\n|$)", text, re.S)
    return [(url, m.group(1).strip())] if m and "Hit Dice" in m.group(1) else []


# dndtools.net also files 3.0 books, whose numbers often changed in 3.5.
OLD_BOOKS = ("sword-and-fist", "tome-and-blood", "defenders-of-the-faith", "masters-of-the-wild", "song-and-silence",
             "savage-species", "oriental-adventures", "forgotten-realms-campaign-setting", "magic-of-faerun",
             "races-of-faerun", "silver-marches", "faiths-pantheons", "faiths-and-pantheons", "lords-of-darkness",
             "monster-manual-ii--", "monsters-of-faerun", "fiend-folio", "deities-and-demigods", "epic-level-handbook",
             "manual-of-the-planes", "book-of-vile-darkness", "stronghold-builder", "unapproachable-east")


def _edition_order(found):
    """3.5 before 3.0; among those the Spell Compendium, which has the last word on a spell."""
    return ("/spell-compendium" not in found[0], any(f"/{b}" in found[0] for b in OLD_BOOKS))[::-1]


def suggestions(entries, name):
    """What someone who typed this may have meant: a slip of the keys, or something the SRD
    describes in parts, like a +1 flaming longsword."""
    import difflib
    titles = {re.sub(r"\s*[\[(].*", "", e[1]).lower(): e[1] for e in entries}
    close = [titles[t] for t in difflib.get_close_matches(name.lower(), titles, 3, 0.82)]
    parts = [w for w in re.findall(r"[a-z'-]{4,}", name.lower()) if w not in ("with", "from", "greater", "lesser")]
    if not close and 1 < len(parts) + name.startswith("+") <= 4:
        close = [w for w in (parts + ([" ".join(parts)] if len(parts) > 1 else [])) if find(entries, w) or line_entry(w)]
    return close


def class_page(name):
    """[(url, text)] of a class on dndtools.net."""
    try:
        url = f"{BOOKS}classes/{'-'.join(words(name))}/"
        body = plain(fetch(url)).split("» Classes »", 1)[1].strip()
        return [(url, re.split(r"Comments|Update cookie", body)[0])]
    except (OSError, IndexError):
        return []


def book(name):
    """[(url, text)] from dndtools.net: a class page by address, then its listings.
    It files 'Greater X' as 'X, Greater' and spells names without apostrophes."""
    found = class_page(name)
    if found:
        return found
    word = re.sub(r"^(greater|lesser|mass|improved|legion's) ", "", name.lower()).split(",")[0]
    out, done = [], set()
    for kind in ("spells", "feats", "items", "monsters", "races"):
        for q in dict.fromkeys((name, word)):
            try:
                listing = fetch(f"{BOOKS}{kind}/?name={urllib.parse.quote_plus(q)}")
            except OSError:
                continue
            for path in dict.fromkeys(re.findall(rf'href="(/{kind}/(?:[a-z0-9-]+--\d+/)?[a-z0-9-]+/)"', listing)):
                slug = re.sub(r"--\d+$", "", path.strip("/").split("/")[-1]).replace("-", " ")
                if path in done or key(slug) != key(name):
                    continue
                done.add(path)
                try:
                    page = fetch(BOOKS.rstrip("/") + path)
                except OSError:
                    continue
                m = re.search(r"<h2[^>]*>(?!\s*(?:Loading|Feats\. )).*", page, re.S)
                body = plain(m.group(0) if m else page)
                out.append((BOOKS.rstrip("/") + path,
                            re.split(r"Comments|Also appears in|Facebook|Update cookie", body)[0]))
    return sorted(out, key=_edition_order)


def shorten(text, full):
    return text if full or len(text) <= SHORT else text[:SHORT].rsplit(" ", 1)[0] + " … (--full for the rest)"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*")
    ap.add_argument("--full", action="store_true", help="whole entries")
    ap.add_argument("--grep", metavar="REGEX", help="lines of the SRD that match")
    a = ap.parse_args()
    if not a.names and not a.grep:
        ap.error("name something, or use --grep")
    try:
        entries = load()
    except OSError as e:
        print(f"[ERROR] the SRD is not cached and cannot be downloaded: {e}", file=sys.stderr)
        return 1
    if a.grep:
        rx, seen = re.compile(a.grep, re.I), set()
        for _, title, _, text in sorted(entries, key=lambda e: len(e[3])):
            for line in plain(text).split("\n"):
                if rx.search(line) and line not in seen and (a.full or len(seen) < 12):
                    seen.add(line)
                    print(f"{title}: {line if a.full else line[:300]}")
        if not seen:
            print("[NOT FOUND] nothing in the SRD matches")
            return 1
    missing = 0
    for name in a.names:
        name = " ".join(name.split())
        if not words(name):
            missing += 1
            print("[NOT FOUND] an empty name")
            continue
        only_class = name.lower().startswith("class:")
        name = name[6:].strip() if only_class else name
        if only_class or name.lower() in CLASS_FIRST:
            page = [(u, t) for _, _, u, t in find(entries, name) if re.search(r"Hit Die\s*:\s*d\d", plain(t)[:600])]
            page = [(u, plain(t)) for u, t in page[:1]] or class_page(name)
            for url, text in page:
                print(f"=== {name}, the class {url}\n{shorten(text, a.full)}")
            if only_class:
                if not page:
                    missing += 1
                    print(f"[NOT FOUND] no class page for {name}")
                continue
        kind, _, rest = name.partition(":")
        kind = kind.lower() if rest and kind.lower() in ("feature", "rule", "monster") else ""
        only_feature = kind == "feature"
        name = rest.strip() if kind else ALIASES.get(name.lower(), name)
        hits = [] if only_feature else find(entries, name)
        hits.sort(key=lambda h: "races.html" not in h[2])
        if kind == "rule":              # poison the rule, not the spell
            hits = [h for h in hits if not re.search(r"/(spells|psionicPowers|monsters)[A-Z]", h[2])]
        elif kind == "monster":
            hits = [h for h in hits if re.search(r"onsters", h[2])]
        owners = feature(entries, name)
        if owners and not hits:
            print(f"=== {name}, class feature of {owners[0][0]} (SRD 3.5)\n{shorten(owners[0][1], a.full)}")
            if len(owners) > 1:
                print(f"(also: {', '.join(o[0] for o in owners[1:6])})")
            continue
        if hits:
            _, title, _, text = hits[0]
            print(f"=== {title} (SRD 3.5)\n{shorten(plain(text), a.full)}")
            if len(hits) > 1:
                print(f"(also: {', '.join(h[1] for h in hits[1:4])})")
            if owners:
                print(f"(also a class feature of {owners[0][0]}: \"feature:{name}\")")
            continue
        if only_feature:
            missing += 1
            print(f"[NOT FOUND] no SRD class feature {name}; for other books read the class: \"class:<name>\"")
            continue
        lines = line_entry(name)
        ring = re.match(r"(ring|rod|staff) of (.+)", name, re.I)
        if not lines and ring:
            page = {"ring": "magicItemsPRR", "rod": "magicItemsPRR", "staff": "magicItemsSSW"}[ring.group(1).lower()]
            lines = line_entry(ring.group(2), [page])
        if lines:
            print(f"=== {name} (SRD 3.5)\n" + shorten("\n".join(text for _, text in lines[:3]), a.full))
            continue
        wording = other_wording(entries, name)
        if wording:
            note, hit = wording[0]
            print(f"=== {note}\n{hit[1]} (SRD 3.5)\n{shorten(plain(hit[3]), a.full)}")
            continue
        other = creature(name) or book(name)
        for url, text in other[:1 if not a.full else 3]:
            age = "a 3.0 book: numbers may differ in 3.5" if any(f"/{b}" in url for b in OLD_BOOKS) else "check the edition"
            print(f"=== {name} (not SRD; {age}) {url}\n{shorten(text, a.full)}")
        if not other:
            missing += 1
            if UNREACHED:
                print(f"[NOT REACHED] {name}: not in the SRD, and {', '.join(dict.fromkeys(UNREACHED))} did not answer. "
                      "It may well exist: say so, and try again later")
                continue
            meant = suggestions(entries, name)
            if meant:
                print(f"[NOT FOUND] {name}. Did you mean, or look up one by one: {', '.join(meant)}")
                continue
            near = sorted({e[1] for e in entries if key(name) and all(w in words(e[1]) for w in words(name))})
            print(f"[NOT FOUND] {name}. In the SRD with those words: {', '.join(near[:8]) or 'nothing'}")
    return bool(missing)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:  # piped into head
        os.dup2(os.open(os.devnull, os.O_WRONLY), 1)
