"""Sound cues for a long-form, chapter by chapter (from L09). Feeds sound_pass_long.py.

The shorts' extractor (<skills>/sound-designing-shorts/scripts/extract_cues.js) walks ONE timeline, "main". A long-form's
chapters are separate sub-compositions, so this loads each chapter the way still.py does, points "main" at the
chapter's timeline, runs the same rule set, and offsets the cues by the chapter's start (snapped to 1/fps, as in the root).
One change to the rule set: an element with class "wipe" (the chapters' K.wipe panels) counts as the wipe.

Usage (from video/):
  python3 -I extract_cues_long.py --skills <skills> [--hand hand_cues.json] [--hook sfx_hook.py] [--out sfx-cues.json]
- Hand cues: hand_cues.json, [{"ch": "ch03", "t": 43.2, "s": "reveal", "g": 0.8}] in chapter-local times. As in the
  shorts, a hand cue wins over any automatic cue within 70 ms, and of two hand cues within 70 ms only the earlier plays;
  every drop that involves a hand cue is printed, naming both cues. Keep hand cues at least 0.1 s apart.
- Hook (optional, episode-local Python file) for cues driven by the episode's own drawing helpers (L09 turned every
  tape move into its real pull, retract and lock sounds). It may define:
    JS = "..."            run after the lib scripts, before the chapter's code; record events into window.__sfxLog
    QUIET = r"regex"      plain-object onUpdate tweens whose function matches make no sound (the helpers' own tweens)
    def cues(log): ...    -> [{"t", "s", "g"}] chapter-local automatic cues from that chapter's window.__sfxLog
"""
import argparse, html, importlib.util, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("still", os.path.join(HERE, "still.py"))
still = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(still)

WIPE = 'if (id === "wipe" && "yPercent" in v && v.yPercent === 0)'
PLAIN = 'if (!targets.length && typeof v.onUpdate === "function" && d > 0.15) {'


def rule_set(skills, quiet):
    fn = open(os.path.join(skills, "sound-designing-shorts", "scripts", "extract_cues.js")).read()
    fn = re.sub(r"^\s*//.*$", "", fn, flags=re.M).strip()
    assert WIPE in fn and PLAIN in fn, "extract_cues.js changed: update the patches in extract_cues_long.py"
    fn = fn.replace(WIPE, 'if ((id === "wipe" || has(e, "wipe")) && "yPercent" in v && v.yPercent === 0)')
    if quiet:
        fn = fn.replace(PLAIN, 'if (!targets.length && typeof v.onUpdate === "function" && new RegExp(%s).test(String(v.onUpdate))) continue;\n    %s'
                        % (json.dumps(quiet), PLAIN))
    return fn


def chapter_cues(ch, cfg, fn, js):
    inject = f"<script>{js}</script>" if js else ""
    run = (f'window.__timelines.main = tl; var __c = ({fn})();'
           ' document.body.setAttribute("data-out", JSON.stringify({cues: __c, log: window.__sfxLog || [], dropped: window.__sfxDropped || []}));')
    tmp = os.path.join(still.ROOT, "renders", "_cues_" + ch + ".html")
    os.makedirs(os.path.dirname(tmp), exist_ok=True)
    open(tmp, "w").write(still.page(ch, 0, cfg, inject=inject, on_load=run))
    r = subprocess.run([still.chrome(), "--headless", "--disable-gpu", "--allow-file-access-from-files", "--virtual-time-budget=4000",
                        "--dump-dom", "file://" + tmp], capture_output=True, text=True)
    os.remove(tmp)
    m = re.search(r'data-out="([^"]*)"', r.stdout)
    if not m:
        sys.exit(f"{ch}: no cues came back\n" + r.stderr[-1500:])
    out = json.loads(html.unescape(m.group(1)))
    if not isinstance(out["cues"], list):
        sys.exit(f"{ch}: extractor failed: {out['cues']}")
    return out


def snap(x, fps):
    return round(round(x * fps) / fps, 4)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--skills", required=True, help="the skills folder (holds sound-designing-shorts/)")
    ap.add_argument("--hand", default="hand_cues.json"); ap.add_argument("--hook"); ap.add_argument("--out", default="sfx-cues.json")
    a = ap.parse_args()
    hook = None
    if a.hook:
        sp = importlib.util.spec_from_file_location("sfx_hook", os.path.abspath(a.hook)); hook = importlib.util.module_from_spec(sp); sp.loader.exec_module(hook)
    fn = rule_set(a.skills, getattr(hook, "QUIET", None))
    cfg = json.load(open(os.path.join(still.ROOT, "chapters.json")))
    fps = cfg.get("fps", 30)
    hand = json.load(open(a.hand)) if os.path.exists(a.hand) else []
    allc, t0, warn = [], 0.0, 0
    for c in cfg["chapters"]:
        dur = snap(c["duration"], fps)
        res = chapter_cues(c["id"], cfg, fn, getattr(hook, "JS", ""))
        for d in res.get("dropped", []):                       # drops inside the rule set that involve a hand cue
            k, l = d.get("kept"), d["lost"]; warn += 1
            why = (f"within 70 ms of {'hand' if k.get('hand') else 'auto'} cue {k['s']} at {k['t']:.2f} s" if k else "before 0.15 s")
            print(f"WARNING {c['id']}: dropped {'hand' if l.get('hand') else 'auto'} cue {l['s']} at {l['t']:.2f} s, {why} (chapter time)")
        auto = res["cues"] + (hook.cues(res["log"]) if hook and hasattr(hook, "cues") else [])
        hands = []
        for h in sorted([h for h in hand if h["ch"] == c["id"]], key=lambda h: h["t"]):
            if hands and h["t"] - hands[-1]["t"] < 0.07:       # as in the shorts: of two hand cues within 70 ms only the earlier plays
                warn += 1
                print(f"WARNING {c['id']}: dropped hand cue {h['s']} at {h['t']:.2f} s, within 70 ms of hand cue {hands[-1]['s']} at {hands[-1]['t']:.2f} s (chapter time)")
            else:
                hands.append(h)
        kept = []
        for x in auto:                                         # hand cues win over any automatic cue within 70 ms
            h = next((h for h in hands if abs(x["t"] - h["t"]) < 0.07), None)
            if h:
                warn += 1
                print(f"WARNING {c['id']}: dropped auto cue {x['s']} at {x['t']:.2f} s, within 70 ms of hand cue {h['s']} at {h['t']:.2f} s (chapter time)")
            else:
                kept.append(x)
        cs = sorted(kept + [{"t": h["t"], "s": h["s"], "g": h.get("g", 1.0)} for h in hands], key=lambda x: x["t"])
        n_real = sum(1 for x in cs if x["s"].startswith("real-"))
        for x in cs:
            if x["t"] < dur - 0.02:
                allc.append({"t": round(t0 + x["t"], 3), "s": x["s"], "g": x.get("g", 1.0)})
        print(f"{c['id']}: {len(cs)} cues ({n_real} real, {len(hands)} by hand) over {dur:.1f} s")
        t0 = snap(t0 + dur, fps)
    json.dump({"n": len(allc), "dur": t0, "cues": allc}, open(a.out, "w"), indent=1)
    print(f"{a.out}: {len(allc)} cues over {t0:.1f} s ({len(allc) / t0:.2f}/s){f'; {warn} warning(s) above' if warn else ''}")


if __name__ == "__main__":
    main()
