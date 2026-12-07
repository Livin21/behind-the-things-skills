"""Inject caption groups into a HyperFrames index.html.

Usage: python3 -I /abs/path/to/build_captions.py <transcript.json> <captions.spec.json> <index.html> [--line-em=9.3]

spec: list of [word_count, display_text, emphasis_word_index_or_-1]
Word counts must sum to the transcript length. Times come from the transcript, so a
re-voiced narration only needs a new transcript and a re-run.

It warns (and still writes) when a group will probably wrap to three lines, or when a hyphenated word
other than the emphasis word sits in a group that wraps, since it can break at the hyphen (049).
The width estimate was fitted to 1,320 groups of 030-065 (Schibsted Grotesk 900, 88 px, an 860 px box):
it caught all 20 three-line groups with 8 false alarms. For another font or size, pass --line-em
(the line width in em of an average capital: 9.3 here).
"""
import json, re, sys

args = [a for a in sys.argv[1:] if not a.startswith("--line-em")]
LINE_EM = next((float(a.split("=", 1)[1]) for a in sys.argv[1:] if a.startswith("--line-em=")), 9.3)
words = json.load(open(args[0]))
spec = json.load(open(args[1]))
html_path = args[2]

total = sum(s[0] for s in spec)
if total != len(words):
    sys.exit(f"spec covers {total} words, transcript has {len(words)} (count transcript tokens, not script words)")
for a, b in zip(words, words[1:]):
    if b["start"] < a["start"]:
        sys.exit(f"transcript not monotonic at {a['text']!r} -> {b['text']!r}; fix timings first (fix_timings.py)")
for count, text, em in spec:
    if em >= len(text.split(" ")):
        sys.exit(f"emphasis index {em} out of range for {text!r} (index counts words of the display text)")

groups, i = [], 0
for count, text, em in spec:
    ws = words[i:i + count]
    groups.append({"text": text, "em": em, "start": round(ws[0]["start"], 3), "lastEnd": round(ws[-1]["end"], 3)})
    i += count

for gi, g in enumerate(groups):
    nxt = groups[gi + 1]["start"] if gi + 1 < len(groups) else None
    if nxt is None:
        end = g["lastEnd"] + 0.6
    elif nxt - g["lastEnd"] > 0.45:
        end = g["lastEnd"] + 0.25
    else:
        end = nxt - 0.02
    g["end"] = round(end, 3)
    del g["lastEnd"]

js = "/*CAPTIONS:BEGIN*/ var CAPTION_GROUPS = " + json.dumps(groups) + "; /*CAPTIONS:END*/"
html = open(html_path).read()
new, n = re.subn(r"/\*CAPTIONS:BEGIN\*/.*?/\*CAPTIONS:END\*/", lambda m: js, html, flags=re.S)
if n != 1:
    sys.exit("marker /*CAPTIONS:BEGIN*/…/*CAPTIONS:END*/ not found exactly once")
open(html_path, "w").write(new)
print(f"{len(groups)} caption groups, last ends at {groups[-1]['end']}s")

# Line-wrap estimate for uppercase captions (widths in em; DESIGN.md allows two lines at most).
W = dict.fromkeys("ABCDEFGHKNPRSUVXYZ0123456789", 0.68)
W.update(dict.fromkeys("MW", 0.92)); W.update(dict.fromkeys("EFLT", 0.6)); W.update(dict.fromkeys("OQCGD", 0.76)); W.update(I=0.3, J=0.52)
width = lambda w: sum(W.get(c, 0.3) for c in w.upper())
for gi, g in enumerate(groups):
    lines, cur = 1, 0.0
    for w in g["text"].split(" "):
        if cur and cur + 0.25 + width(w) > LINE_EM:
            lines += 1; cur = width(w)
        else:
            cur = cur + 0.25 + width(w) if cur else width(w)
    if lines >= 3:
        print(f"WARNING: group {gi} {g['text']!r} ({len(g['text'])} characters) will probably wrap to three lines; split it (about 14 characters fit on a line at 88 px)")
    hyph = [w for wi, w in enumerate(g["text"].split(" ")) if "-" in w.strip("-") and wi != g["em"]]
    if hyph and lines >= 2:
        print(f"WARNING: group {gi} {g['text']!r} wraps, and {', '.join(hyph)} can break at the hyphen; check it in a snapshot, or make it the emphasis word, which never breaks")
