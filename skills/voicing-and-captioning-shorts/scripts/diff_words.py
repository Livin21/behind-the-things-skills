"""List words where the transcript disagrees with the script, with timestamps.

An agent can't listen. Two transcriptions (small.en, then medium.en in a scratch folder)
plus this diff give a short list of moments a human should listen to before release.

Usage: python3 -I diff_words.py <script_narration.txt> <transcript.json> [<transcript2.json> ...]

Both sides are normalised before comparing, so these don't show as differences:
- number forms: "1986" / "nineteen eighty-six", "302" / "three hundred and two", "2mm" / "two millimetres", "1.3", "80%";
- UK/US spellings: litres/liters, millimetres, colour, tyre, aluminium, organise, travelled;
- compounds the transcriber splits or joins: "carmakers" / "car makers".
"""
import difflib, json, re, sys

ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
SCALES = [(10 ** 9, "billion"), (10 ** 6, "million"), (1000, "thousand"), (100, "hundred")]
NUMWORDS = set(ONES + TENS[2:] + [w for _, w in SCALES] + ["oh", "point"])
UNITS = {"mm": "millimetres", "cm": "centimetres", "km": "kilometres", "m": "metres", "kg": "kilograms", "g": "grams",
         "mg": "milligrams", "ml": "millilitres", "l": "litres", "kw": "kilowatts", "w": "watts", "v": "volts",
         "mph": "miles per hour", "kph": "kilometres per hour", "hz": "hertz", "khz": "kilohertz", "mhz": "megahertz",
         "ghz": "gigahertz", "%": "percent"}
# Whole-word UK -> US pairs the rules below don't cover; both sides are mapped, so the direction doesn't matter.
SPELL = {"tyre": "tire", "tyres": "tires", "aluminium": "aluminum", "grey": "gray", "kerb": "curb", "kerbs": "curbs",
         "programme": "program", "programmes": "programs", "aeroplane": "airplane", "aeroplanes": "airplanes",
         "sulphur": "sulfur", "plough": "plow", "mould": "mold", "moulded": "molded", "storey": "story", "storeys": "stories",
         "cheque": "check", "draught": "draft", "jewellery": "jewelry", "manoeuvre": "maneuver", "disc": "disk", "discs": "disks",
         "ageing": "aging", "catalogue": "catalog", "analogue": "analog", "dialogue": "dialog", "defence": "defense",
         "licence": "license", "offence": "offense", "practise": "practice", "artefact": "artifact", "sceptical": "skeptical",
         "fulfil": "fulfill", "enrol": "enroll", "skilful": "skillful", "fuelled": "fueled", "fuelling": "fueling",
         "dialled": "dialed", "dialling": "dialing", "centred": "centered", "anaesthetic": "anesthetic", "foetus": "fetus"}


def spell_int(n):
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + ("" if n % 10 == 0 else "-" + ONES[n % 10])
    for v, w in SCALES:
        if n >= v:
            rest = n % v
            return spell_int(n // v) + " " + w + ("" if rest == 0 else " " + spell_int(rest))
    return str(n)


def spell_number(tok):
    """'1986' -> 'nineteen eighty-six', '13,500' -> 'thirteen thousand five hundred', '1.6' -> 'one point six',
    '1970s' -> 'nineteen seventies', '2mm' -> 'two millimetres', '80%' -> 'eighty percent'. None if not a number."""
    m = re.fullmatch(r"([$£€]?)(\d[\d,]*)(?:\.(\d+))?(st|nd|rd|th|s)?([a-z%]*)", tok)
    if not m or (m.group(5) and m.group(5) not in UNITS):
        return None
    cur, whole, frac, suf, unit = m.groups()
    n = int(whole.replace(",", ""))
    if not (frac or unit or cur) and "," not in whole and len(whole) == 4 and 1100 <= n <= 2099 and not 2000 <= n <= 2009 and suf in (None, "s"):
        hi, lo = divmod(n, 100)            # a year: "nineteen eighty-six", "nineteen oh five", "nineteen hundred"
        words = spell_int(hi) + " " + ("hundred" if lo == 0 else ("oh " + ONES[lo]) if lo < 10 else spell_int(lo))
    else:
        words = spell_int(n) + ("" if not frac else " point " + " ".join(ONES[int(d)] for d in frac))
    if suf == "s":                         # "1970s" -> "nineteen seventies"
        words = re.sub(r"y$", "ies", words) if words.endswith("y") else words + "s"
    elif suf:                              # ordinals: the transcriber writes "13th"; a close-enough spoken form
        last = words.split(" ")[-1].split("-")[-1]
        irregular = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth", "twelve": "twelfth"}
        words = words[: len(words) - len(last)] + (irregular.get(last) or (last[:-1] + "ieth" if last.endswith("y") else last + "th"))
    if unit:
        words += " " + UNITS[unit]
    if cur:
        words += " " + {"$": "dollars", "£": "pounds", "€": "euros"}[cur]
    return words


def canon(w):
    """One spelling for UK/US variants (applied to both sides, so only variant pairs collapse)."""
    if w.endswith("'s"):
        return canon(w[:-2]) + "'s"                                                      # tyre's
    w = SPELL.get(w, w)
    w = re.sub(r"(tre|bre)(s?)$", lambda m: m.group(1)[0] + "er" + m.group(2), w)                       # litre, fibre
    if len(w) >= 5:
        w = re.sub(r"our(s|ed|ing|ite|ites|able|ful|less|er|ers)?$", lambda m: "or" + (m.group(1) or ""), w)   # colour, behaviour
    w = re.sub(r"(?<=\w{2})is(e|es|ed|er|ers|ing|ation|ations)$", r"iz\1", w)        # organise, magnetisation
    w = re.sub(r"(?<=\w)ys(e|es|ed|ing)$", r"yz\1", w)                                  # analyse
    w = re.sub(r"^(\w*[aeiou]\w*?[^aeiou]+[aeiou])ll(ed|ing|er|ers)$", r"\1l\2", w)   # travelled, labelled
    return w


def words_of(text):
    """Normalised words, each with the index of the source token it came from."""
    out = []
    toks = text.split()
    for i, raw in enumerate(toks):
        w = re.sub(r"[^\w'%$£€.,-]", "", raw.lower()).strip("'-.,")
        spoken = spell_number(w)
        if spoken is None:
            w = re.sub(r"[^\w'-]", "", w).strip("'-")
        if not w:
            continue
        parts = (spoken or w).replace("-", " ").split()
        out += [(canon(p.strip("'.,")), i) for p in parts if p.strip("'.,")]
    # "one hundred and two" == "102": drop "and" between number words; "a hundred" == "one hundred"
    keep = []
    for k, (w, i) in enumerate(out):
        prev = out[k - 1][0] if k else ""
        nxt = out[k + 1][0] if k + 1 < len(out) else ""
        if w == "and" and prev in NUMWORDS and nxt in NUMWORDS:
            continue
        if w == "a" and nxt in ("hundred", "thousand", "million", "billion"):
            w = "one"
        keep.append((w, i))
    return keep


def main():
    script_toks = open(sys.argv[1]).read().split()
    script = words_of(" ".join(script_toks))
    for path in sys.argv[2:]:
        tr = json.load(open(path))
        heard = []
        for j, t in enumerate(tr):
            heard += [(w, j) for w, _ in words_of(t["text"])]
        a, b = [w for w, _ in script], [w for w, _ in heard]
        sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
        issues = []
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            if op == "equal" or "".join(a[i1:i2]) == "".join(b[j1:j2]):     # "carmakers" vs "car makers"
                continue
            said = sorted({script[k][1] for k in range(i1, i2)})
            got = sorted({heard[k][1] for k in range(j1, j2)})
            issues.append((said, got))
        print(f"== {path}: {len(issues)} difference(s)")
        for said, got in issues:
            t = f"{tr[got[0]]['start']:.2f}s" if got else "?"
            print(f"  {t:>8}  script: {' '.join(script_toks[k] for k in said) or '-':<28} heard: {' '.join(tr[k]['text'] for k in got) or '-'}")
    print("Number forms and UK/US spellings are already matched up; listen to every difference above.")


if __name__ == "__main__":
    main()
