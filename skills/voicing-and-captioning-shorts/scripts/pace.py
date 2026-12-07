"""Pace of a narration take: words and syllables per second, and where the video would end.

Usage: python3 -I pace.py <narration.txt> <narration.mp3|.wav> [<transcript.json>]

- Words are counted as `wc -w` counts them (a hyphenated word is one). Syllables are estimated per word
  (numbers are spelled out first, as they are spoken); the estimate is within a few per cent of a hand count.
- The pace is over the whole take (the audio file's length).
- With a transcript, it also prints the video length the animation skill would set (last word's end + 1.8 s)
  against the 58 s cap, where the sign-off tail may shrink to 1.2 s.
"""
import importlib.util, json, os, re, subprocess, sys

sys.dont_write_bytecode = True     # don't leave a __pycache__ copy of diff_words in the skill folder
_spec = importlib.util.spec_from_file_location("diff_words", os.path.join(os.path.dirname(os.path.abspath(__file__)), "diff_words.py"))
_dw = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(_dw)


def syllables(word):
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    if len(w) <= 3:
        return 1
    n = len(re.findall(r"[aeiouy]+", w))
    if re.search(r"[^aeiouy]e$", w) and not re.search(r"[^aeiouy]le$", w):
        n -= 1                                         # silent final e (make, case), but not "able", "circle"
    elif re.search(r"[^aeiouy](es|ed)$", w) and not re.search(r"(ces|ges|ses|zes|xes|ches|shes|ted|ded)$", w):
        n -= 1                                         # "makes", "turned" (but "boxes", "wanted" keep it)
    n += len(re.findall(r"[^aeiou](ia|io|eo|ua|uo)", w))   # "radio", "actual": two vowels, two syllables
    return max(1, n)


def count(text):
    words = [w for w in text.split() if re.search(r"\w", w)]
    syl = 0
    for w in words:
        tok = re.sub(r"[^\w'%$£€.,-]", "", w.lower()).strip("'-.,")
        spoken = _dw.spell_number(tok) if tok else None
        syl += sum(syllables(p) for p in (spoken or tok).replace("-", " ").split())
    return len(words), syl


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    nw, ns = count(open(sys.argv[1]).read())
    d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", sys.argv[2]],
                             capture_output=True, text=True, check=True).stdout)
    wps, sps = nw / d, ns / d
    print(f"{nw} words, about {ns} syllables in {d:.2f} s: {wps:.2f} words/s, {sps:.2f} syllables/s")
    if wps <= 2.9:
        print("pace: fine (2.9 words/s or slower)")
    elif sps < 3.9:
        print("pace: over 2.9 words/s but under 3.9 syllables/s: keep it (the 039 rule)")
    else:
        print("pace: too fast (over 2.9 words/s and 3.9 syllables/s): regenerate")
    if len(sys.argv) > 3:
        last = max(w["end"] for w in json.load(open(sys.argv[3])))
        end = last + 1.8
        verdict = "fits" if end <= 58 else ("fits with the tail cut to %.1f s" % (58 - last) if last + 1.2 <= 58 else "too long: the last word must end by 56.8 s")
        print(f"video: last word ends {last:.2f} s, + 1.8 s sign-off = {end:.2f} s against the 58 s cap: {verdict}")


if __name__ == "__main__":
    main()
