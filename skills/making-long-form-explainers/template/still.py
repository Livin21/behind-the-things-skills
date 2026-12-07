"""Fast stills of one chapter without the render queue (from L06-L09).

Builds a throwaway page with the chapter's template inlined under the root chrome, seeks the chapter's GSAP timeline
to each time, and screenshots it with headless Chrome. Use it to check layout and timing while authoring; the draft
render is still the real check. extract_cues_long.py builds its chapter pages with page() too.

Usage (from video/):  python3 -I still.py ch03 OUTDIR 0.1 4.5 12 ...        -> OUTDIR/001.png ... and OUTDIR.png (contact sheet)
                      python3 -I still.py ch03 OUTDIR --full 12.5            -> also keeps full-size frames (OUTDIR/full-12.50.png)
- Fonts are the @font-face rules of index.html (written by build_timeline.py); the lib and chapters.json "scripts" load as in the root.
- Chrome: $BTT_CHROME, else Playwright's chrome-headless-shell, else the one HyperFrames downloaded. GSAP: $BTT_GSAP.
"""
import glob, json, os, re, subprocess, sys

ROOT = os.path.abspath(".")
GSAP = os.environ.get("BTT_GSAP", "https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js")


def chrome():
    if os.environ.get("BTT_CHROME"):
        return os.environ["BTT_CHROME"]
    shells = sorted(glob.glob(os.path.expanduser("~/Library/Caches/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-*/chrome-headless-shell")) +
                    glob.glob(os.path.expanduser("~/.cache/ms-playwright/chromium_headless_shell-*/chrome-*/*headless_shell")))
    if shells:
        return shells[-1]
    pin = "0.9.28"
    try:
        v = json.load(open(os.path.join(ROOT, "package.json"))).get("scripts", {}).get("render", "")
        pin = re.search(r"hyperframes@([\d.]+)", v).group(1)
    except Exception:
        pass
    r = subprocess.run(["npx", "--yes", f"hyperframes@{pin}", "browser", "path"], capture_output=True, text=True)
    path = r.stdout.strip().split("\n")[-1]
    if not path or not os.path.exists(path):
        sys.exit("no headless Chrome found: set BTT_CHROME")
    return path


def fontfaces(cfg):
    try:
        rules = re.findall(r"@font-face\s*\{[^}]*\}", open(os.path.join(ROOT, "index.html")).read())
    except OSError:
        rules = []
    if not rules:
        fonts = cfg.get("fonts") or [{"family": "Archivo", "src": "assets/fonts/Archivo-VF.woff2", "weight": "100 900"},
                                     {"family": "IBM Plex Mono", "src": "assets/fonts/IBMPlexMono-500.woff2", "weight": "500"}]
        rules = [f'@font-face {{ font-family: "{f["family"]}"; src: url("{f["src"]}") format("woff2"); font-weight: {f.get("weight", "400")}; }}' for f in fonts]
    return "\n".join(re.sub(r'url\("(?!file:|https?:)', f'url("file://{ROOT}/', r) for r in rules)


def page(ch, t, cfg, inject="", on_load=None):
    """The chapter's page. `inject` (HTML) goes right after the lib scripts, before the chapter's own code runs;
    `on_load` (JS, with `tl` = the chapter's paused timeline) replaces the default seek to t."""
    src = open(os.path.join(ROOT, "compositions", ch + ".html")).read()
    inner = re.search(r"<template[^>]*>(.*)</template>", src, re.S).group(1)
    chs = cfg["chapters"]; c = next(x for x in chs if x["id"] == ch); k = chs.index(c) + 1
    ind = f'{k:02d} / {len(chs):02d} · {c["title"].upper()}' if c.get("indicator", True) else ""
    scripts = "".join(f'<script src="file://{ROOT}/{x}"></script>\n' for x in ["lib/btt.js"] + cfg.get("scripts", []))
    load = on_load if on_load is not None else f"tl.seek({t}, false);"
    return f"""<!doctype html><html><head><meta charset="UTF-8">
<script src="{GSAP}"></script>
<style>
{fontfaces(cfg)}
</style>
<link rel="stylesheet" href="file://{ROOT}/lib/btt.css">
{scripts}{inject}
</head><body><div id="root">
<div id="bg" class="clip"><div id="bg-grid"></div></div>
<div id="m-{ch}" class="clip">{inner}</div>
<div id="chrome" class="clip" style="z-index:70"><div id="brandtag">BEHIND THE {cfg["thing"].upper()}</div><div id="chapterind">{ind}</div></div>
</div>
<script>
window.addEventListener("load", function () {{
  var tl = window.__timelines["{ch}"]; tl.pause(); {load}
}});
</script></body></html>"""


def main():
    a = sys.argv[1:]
    ch, out = a[0], a[1]
    full = "--full" in a
    times = [float(x) for x in a[2:] if not x.startswith("--")]
    cfg = json.load(open(os.path.join(ROOT, "chapters.json")))
    os.makedirs(out, exist_ok=True)
    for f in glob.glob(os.path.join(out, "*.png")):
        os.remove(f)
    tmp = os.path.join(out, "_page.html"); exe = chrome()
    for i, t in enumerate(times, 1):
        open(tmp, "w").write(page(ch, t, cfg))
        png = os.path.join(out, f"full-{t:.2f}.png")
        subprocess.run([exe, "--headless", "--disable-gpu", "--hide-scrollbars", "--allow-file-access-from-files",
                        "--window-size=1920,1080", "--virtual-time-budget=3000", f"--screenshot={png}", "file://" + os.path.abspath(tmp)],
                       capture_output=True)
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", png, "-vf",
                        "scale=640:-1", os.path.join(out, f"{i:03d}.png")])
        if not full:
            os.remove(png)
    os.remove(tmp)
    n = len(times); cols = 4 if n > 9 else 3; rows = -(-n // cols)
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-pattern_type", "glob", "-i", os.path.join(out, "[0-9]*.png"),
                    "-filter_complex", f"tile={cols}x{rows}:padding=6:color=white", out.rstrip("/") + ".png"])
    print("wrote", out.rstrip("/") + ".png", f"({n} frames)")


if __name__ == "__main__":
    main()
