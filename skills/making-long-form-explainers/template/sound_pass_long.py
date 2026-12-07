"""The sound pass for a long-form (from L09). The shorts' remix.py reads one voice track ("vo"); a long-form root has one
per chapter (vo-ch01 ...). Same chain and numbers as remix.py (the approved "bold" mix of 16 Nov 2026):
- voice: high-pass 80 Hz, presence +4.5 dB at 4.5 kHz, air +2.5 dB above 9 kHz, de-ess, 2.5:1 compression;
- music: the bed (the root's <audio id="music">, already built by build_bed.py) at its data-volume, with its fades;
- effects: sfx-cues.json (from extract_cues_long.py), each kit sound at --sfx-db (default -13 dB: one dB under the
  shorts' -12, for seven minutes) times its cue gain, with the same deterministic ±1 dB jitter;
- master: gain to -14 LUFS integrated, limiter at -1 dBTP. The video stream is copied untouched.

Usage (from video/; numpy and scipy on PATH, e.g. ~/.pyenv/shims first):
  python3 -I sound_pass_long.py --video renders/<id>-master.mp4 --out renders/<id>-master-sound.mp4 [--kit kit | --skills <skills>] [--sfx-db -13]
- Kit: --kit, else video/kit (the skill's kit plus the episode's real sounds), else <skills>/sound-designing-shorts/scripts/kit.
"""
import argparse, json, os, re, subprocess, sys, tempfile
import numpy as np
from scipy.io import wavfile

SR = 48000


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr[-1500:])
    return r


def load(path):
    tmp = tempfile.mktemp(suffix=".wav")
    run(["ffmpeg", "-v", "error", "-y", "-i", path, "-ac", "1", "-ar", str(SR), "-c:a", "pcm_f32le", tmp])
    _, x = wavfile.read(tmp); os.remove(tmp)
    return x.astype(np.float32)


def ffilter(x, chain):
    a, b = tempfile.mktemp(suffix=".wav"), tempfile.mktemp(suffix=".wav")
    wavfile.write(a, SR, x.astype(np.float32))
    run(["ffmpeg", "-v", "error", "-y", "-i", a, "-af", chain, "-c:a", "pcm_f32le", b])
    _, y = wavfile.read(b); os.remove(a); os.remove(b)
    y = y.astype(np.float32)
    return y[: len(x)] if len(y) >= len(x) else np.pad(y, (0, len(x) - len(y)))


def lufs(path):
    err = run(["ffmpeg", "-hide_banner", "-i", path, "-af", "loudnorm=print_format=summary", "-f", "null", "-"]).stderr
    return float([l for l in err.splitlines() if "Input Integrated" in l][0].split()[2])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--cues", default="sfx-cues.json"); ap.add_argument("--kit"); ap.add_argument("--skills")
    ap.add_argument("--sfx-db", type=float, default=-13.0)
    a = ap.parse_args()
    kit = a.kit or ("kit" if os.path.isdir("kit") else os.path.join(a.skills, "sound-designing-shorts", "scripts", "kit") if a.skills else None)
    if not kit or not os.path.isdir(kit):
        sys.exit("no kit: copy <skills>/sound-designing-shorts/scripts/kit to video/kit, or pass --kit or --skills")
    page = open("index.html").read()
    tags = re.findall(r"<audio[^>]*>", page)
    attr = lambda tag, k: (re.search(k + r'="([^"]*)"', tag) or [None, None])[1]
    dur = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", a.video]).stdout)
    n = int(dur * SR)

    voice = np.zeros(n, np.float32); nv = 0
    for tag in tags:
        if (attr(tag, "id") or "").startswith("vo-"):
            v = load(attr(tag, "src")) * float(attr(tag, "data-volume") or 1)
            i = int(round(float(attr(tag, "data-start")) * SR)); voice[i:i + len(v)] += v[: max(0, n - i)]; nv += 1
    voice = ffilter(voice, "highpass=f=80,equalizer=f=4500:t=q:w=1.0:g=4.5,highshelf=f=9000:g=2.5,deesser=i=0.4,"
                           "acompressor=threshold=-22dB:ratio=2.5:attack=5:release=90:makeup=1.5")

    mt = [t for t in tags if attr(t, "id") == "music"][0]
    music = load(attr(mt, "src")); music = np.pad(music[:n], (0, max(0, n - len(music))))
    music *= float(attr(mt, "data-volume") or 0.28)
    fi, fo = int(float(attr(mt, "data-fade-in") or 0.3) * SR), int(float(attr(mt, "data-fade-out") or 1.2) * SR)
    if fi: music[:fi] *= np.linspace(0, 1, fi)
    if fo: music[-fo:] *= np.linspace(1, 0, fo)

    cues = json.load(open(a.cues)); cues = cues["cues"] if isinstance(cues, dict) else cues
    sfx = np.zeros(n, np.float32); base = 10 ** (a.sfx_db / 20); cache = {}
    for k, c in enumerate(cues):
        if c["t"] < 0.15:
            continue
        if c["s"] not in cache:
            p = os.path.join(kit, c["s"] + ".wav")
            if not os.path.exists(p):
                sys.exit(f"unknown sound '{c['s']}' at {c['t']} s; kit sounds: " + ", ".join(sorted(f[:-4] for f in os.listdir(kit))))
            _, s = wavfile.read(p); cache[c["s"]] = s.astype(np.float32)
        s = cache[c["s"]] * base * c.get("g", 1.0) * 10 ** ((((k * 7919) % 21) - 10) / 10 / 20)
        j = int(c["t"] * SR); sfx[j:j + len(s)] += s[: max(0, n - j)]

    mix = voice + music + sfx
    tmp = tempfile.mktemp(suffix=".wav"); wavfile.write(tmp, SR, mix.astype(np.float32))
    gain = -14.0 - lufs(tmp)
    master = tempfile.mktemp(suffix=".wav")
    run(["ffmpeg", "-v", "error", "-y", "-i", tmp, "-af", f"volume={gain:.2f}dB,alimiter=limit=0.89:level=false:attack=3:release=60",
         "-ac", "2", "-c:a", "pcm_s16le", master])
    run(["ffmpeg", "-v", "error", "-y", "-i", a.video, "-i", master, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", a.out])
    os.remove(tmp); os.remove(master)
    print(f"{a.out}: {nv} voice tracks, {len(cues)} cues ({len(cues) / dur:.2f}/s), sfx at {a.sfx_db} dB; master {lufs(a.out):.1f} LUFS (gain {gain:+.1f} dB)")


if __name__ == "__main__":
    main()
