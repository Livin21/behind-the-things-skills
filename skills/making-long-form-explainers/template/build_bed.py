"""Build the long-form music bed: level each track, crossfade sections at chapter boundaries, bake in drops/lifts.

Usage:  python3 -I build_bed.py bed.json chapters.json        (run from video/)

Two forms of bed.json. Sections that each name a "src" play each track once (long generated tracks):
{
  "target_lufs": -16.9,                       # each source track is levelled to this first (gain only)
  "xfade": 3.0,                               # crossfade length, centred on each boundary
  "sections": [                               # in order; "until" = chapter id whose START ends the section
    {"src": "assets/music/m1.mp3", "until": "ch03"},
    {"src": "assets/music/m2.mp3", "until": "ch05"},
    {"src": "assets/music/m3.mp3", "until": "ch07"},
    {"src": "assets/music/m1.mp3", "align": "end", "end_trim": 1.45}   # last section: end on the track's own (audible) ending
  ],
  "drops": [{"chapter": "ch05", "from": 46.03, "to": 48.24}],   # chapter-relative VOICE times (vo_at is added)
  "lift":  {"chapter": "ch07", "after_vo": 0.4, "gain_db": 5.0}  # raise the bed after the last word (end card)
}
With a "tracks" table, sections LOOP short tracks such as the channel's 60 s library beds (L09); needs numpy and scipy:
{
  "target_lufs": -16.9, "xfade": 3.0,
  "seam": 0.12,                    # crossfade at a loop seam (equal power)
  "tracks": {                      # per source: tempo grid and loop region, both in source seconds
    "mech": {"src": "assets/music/mechanical.mp3", "bar": 2.2222, "loop": [26.6667, 53.3333], "end": 60.03, "end_trim": 0.6}
  },
  "sections": [
    {"track": "mech", "start": 0.0, "until": "ch03"},
    {"track": "home", "start": 4.8, "until": "ch05"},
    {"track": "mech", "start": 4.444, "until": "ch07"},
    {"track": "mech", "start": 26.667, "ending": true}   # last section: plays on, then jumps to the track's own ending
  ],
  "drops": [...], "lift": {...}    # as above
}
How a looped section plays: from "start", straight through the source; at the loop region's end it jumps back to the
region's start (seam crossfade), forever. Make loop regions whole bars so a looped track keeps its beat. Sections of the
same track are beat-locked to video time: a later section's start moves forward (less than one bar) so the source's bar
grid lines up with that track's first section. "ending": the section jumps from a loop end to the track's ending at the
bar line that puts the ending's last audible moment (end - end_trim) closest to the video's end; the printout gives the
remaining gap, which you can close by changing the last chapter's duration.
Writes assets/music/bed.mp3 at the full video length (chapters + tail). Prints section ranges.
"""
import json, os, subprocess, sys, tempfile

SR = 48000


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr[-2000:])
    return r


def lufs(p):
    err = run(["ffmpeg", "-hide_banner", "-i", p, "-af", "loudnorm=print_format=summary", "-f", "null", "-"]).stderr
    return float([l for l in err.splitlines() if "Input Integrated" in l][0].split()[2])


def dur(p):
    return float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p]).stdout)


def drop_gain(a, b):
    """Gain at time t for a drop from a to b (0.35 s ramps), as an ffmpeg expression term."""
    return f"max(0,min(1,max(({a + 0.35:.3f}-t)/0.35,(t-{b - 0.35:.3f})/0.35)))"


def build_src(bed, starts, T):
    X = bed.get("xfade", 3.0)
    secs, inputs, filt = bed["sections"], [], []
    bounds = [starts[s["until"]][0] for s in secs[:-1]]
    edges = [0.0] + bounds + [T]
    for k, s in enumerate(secs):
        a, b = edges[k], edges[k + 1]
        length = (b - a) + (X / 2 if k > 0 else 0) + (X / 2 if k < len(secs) - 1 else 0)
        src_len = dur(s["src"])
        if length > src_len + 0.01:
            sys.exit(f"section {k} needs {length:.2f}s but {s['src']} is {src_len:.2f}s (a short track needs the \"tracks\" form, which loops it)")
        # "align": "end" lines the section up with the track's last *audible* moment ("end_trim" s of tail silence skipped)
        off = src_len - length - s.get("end_trim", 0.0) if s.get("align") == "end" else 0.0
        gain = bed.get("target_lufs", -16.9) - lufs(s["src"])
        inputs += ["-i", s["src"]]
        filt.append(f"[{k}:a]atrim=start={off:.3f}:duration={length:.3f},asetpts=PTS-STARTPTS,volume={gain:.2f}dB,aformat=sample_rates=48000:channel_layouts=stereo[s{k}]")
        print(f"section {k}: {s['src']} [{off:.2f}..{off + length:.2f}] -> video {max(0, a - (X / 2 if k else 0)):.2f}..{b + (X / 2 if k < len(secs) - 1 else 0):.2f}  gain {gain:+.2f} dB")
    cur = "s0"
    for k in range(1, len(secs)):
        filt.append(f"[{cur}][s{k}]acrossfade=d={X}:c1=tri:c2=tri[x{k}]"); cur = f"x{k}"
    # drops and the end lift as one piecewise-linear gain expression
    terms = []
    for d in bed.get("drops", []):
        st, c = starts[d["chapter"]]; a = st + c.get("vo_at", 0) + d["from"]; b = st + c.get("vo_at", 0) + d["to"]
        terms.append(drop_gain(a, b))
        print(f"drop: {a:.2f}..{b:.2f}")
    expr = "*".join(terms) if terms else "1"
    lf = bed.get("lift")
    if lf:
        st, c = starts[lf["chapter"]]; a = st + c.get("vo_at", 0) + c["vo_duration"] + lf.get("after_vo", 0.4)
        g = 10 ** (lf.get("gain_db", 5.0) / 20)
        expr = f"({expr})*(1+({g - 1:.4f})*max(0,min(1,(t-{a:.3f})/1.2)))"
        print(f"lift: +{lf.get('gain_db', 5.0)} dB from {a:.2f}")
    filt.append(f"[{cur}]volume='{expr}':eval=frame,atrim=duration={T:.3f},afade=t=out:st={T - 0.4:.3f}:d=0.4[out]")
    out = "assets/music/bed.mp3"
    run(["ffmpeg", "-hide_banner", "-y", *inputs, "-filter_complex", ";".join(filt), "-map", "[out]", "-c:a", "libmp3lame", "-b:a", "192k", out])
    print(f"wrote {out}: {dur(out):.2f}s (video {T:.2f}s)")


def build_tracks(bed, starts, T):
    import numpy as np
    from scipy.io import wavfile

    def load(p):
        tmp = tempfile.mktemp(suffix=".wav")
        run(["ffmpeg", "-v", "error", "-y", "-i", p, "-ac", "2", "-ar", str(SR), "-c:a", "pcm_f32le", tmp])
        _, x = wavfile.read(tmp); os.remove(tmp)
        return x.astype(np.float32)

    def eqp(n):
        t = np.linspace(0, 1, n, dtype=np.float32)
        return np.cos(t * np.pi / 2)[:, None], np.sin(t * np.pi / 2)[:, None]

    def plan(tr, start, length, ending_at=None, src_len=None):
        """Segments [(from, to)] in source seconds for `length` s of output from `start`, looping the loop region; if ending_at
        (output seconds) is given, jump from wherever the source is at that moment to the loop's end and play the track's ending."""
        a, b = tr["loop"]; segs, total, pos = [], 0.0, start
        while total < length - 1e-6:
            if ending_at is not None and total >= ending_at - 1e-6:
                segs.append((b, src_len)); break
            stop = b if pos < b - 1e-6 else src_len
            if ending_at is not None:
                stop = min(stop, pos + (ending_at - total))
            stop = min(stop, pos + (length - total))
            segs.append((pos, stop)); total += stop - pos
            pos = a if stop >= b - 1e-6 else stop
        return segs

    def render(x, segs, n, S):
        out = np.zeros((n + S, 2), np.float32); i = 0
        fo, fi = eqp(S)
        for j, (f0, t0) in enumerate(segs):
            L = int(round((t0 - f0) * SR)); s0 = int(round(f0 * SR))
            body = x[s0:s0 + L + S]
            if len(body) < L + S:
                body = np.concatenate([body, np.zeros((L + S - len(body), 2), np.float32)])
            body = body.copy()
            if j > 0 and S:
                out[i:i + S] *= fo
                body[:S] *= fi
            m = min(L + S, n + S - i)
            out[i:i + m] += body[:m]
            i += L
            if i >= n:
                break
        return out[:n]

    X, seam = bed.get("xfade", 3.0), bed.get("seam", 0.12)
    tracks = {}
    for k, tr in bed["tracks"].items():
        x = load(tr["src"]); g = bed.get("target_lufs", -16.9) - lufs(tr["src"])
        tracks[k] = (x * (10 ** (g / 20)), tr)
        print(f"track {k}: {tr['src']} {len(x) / SR:.2f}s gain {g:+.2f} dB")
    secs = bed["sections"]
    bounds = [starts[s["until"]][0] for s in secs[:-1]]
    edges = [0.0] + bounds + [T]
    N = int(round(T * SR)); mix = np.zeros((N, 2), np.float32)
    first_ref = {}                                # track -> (video time, source time) of its first section start, for beat-lock
    for k, s in enumerate(secs):
        a_v = max(0.0, edges[k] - (X / 2 if k else 0)); b_v = min(T, edges[k + 1] + (X / 2 if k < len(secs) - 1 else 0))
        x, tr = tracks[s["track"]]; bar = tr["bar"]; st = s.get("start", 0.0)
        if s["track"] in first_ref:
            v0, s0 = first_ref[s["track"]]
            st = st + ((a_v - v0) - (st - s0)) % bar     # want (st - s0) == (a_v - v0) mod bar
        else:
            first_ref[s["track"]] = (a_v, st)
        length = b_v - a_v
        ending_at = None
        src_len = len(x) / SR
        if s.get("ending"):
            a_l, b_l = tr["loop"]; e_len = (tr["end"] - tr.get("end_trim", 0.0)) - b_l
            best = None
            o = (-(st - a_l)) % bar              # jump only where the source sits on a bar line (loop length is whole bars)
            while o <= length:
                gap = (length - o) - e_len
                if best is None or abs(gap) < abs(best[1]): best = (o, gap)
                o += bar
            ending_at = best[0]
            print(f"  ending: jump at video {a_v + best[0]:.2f}s; its audible end lands {best[1]:+.2f}s before the video end "
                  f"(lengthen the last chapter by {-best[1]:+.2f} s to land it exactly)")
        seg = render(x, plan(tr, st, length, ending_at, src_len), int(round(length * SR)), int(seam * SR))
        i0 = int(round(a_v * SR)); n = min(len(seg), N - i0)
        env = np.ones((n, 1), np.float32)
        F = int(X * SR)
        if k > 0:
            env[:F, 0] = np.sin(np.linspace(0, 1, F) * np.pi / 2)[: min(F, n)] if n >= F else env[:n, 0]
        if k < len(secs) - 1:
            env[n - F:, 0] = np.cos(np.linspace(0, 1, F) * np.pi / 2)
        mix[i0:i0 + n] += seg[:n] * env
        print(f"section {k}: {s['track']} from {st:.2f}s -> video {a_v:.2f}..{b_v:.2f}")
    tt = np.arange(N) / SR
    for d in bed.get("drops", []):
        st_, c = starts[d["chapter"]]; a = st_ + c.get("vo_at", 0) + d["from"]; b = st_ + c.get("vo_at", 0) + d["to"]
        mix *= np.clip(np.maximum((a + 0.35 - tt) / 0.35, (tt - (b - 0.35)) / 0.35), 0, 1)[:, None].astype(np.float32)
        print(f"drop: {a:.2f}..{b:.2f}")
    lf = bed.get("lift")
    if lf:
        st_, c = starts[lf["chapter"]]; a = st_ + c.get("vo_at", 0) + c["vo_duration"] + lf.get("after_vo", 0.4)
        g = 10 ** (lf.get("gain_db", 5.0) / 20)
        mix *= (1 + (g - 1) * np.clip((tt - a) / 1.2, 0, 1))[:, None].astype(np.float32)
        print(f"lift: +{lf.get('gain_db', 5.0)} dB from {a:.2f}")
    fo = int(0.4 * SR); mix[-fo:] *= np.linspace(1, 0, fo, dtype=np.float32)[:, None]
    print(f"peak before the limiter: {float(np.abs(mix).max()):.2f}")
    tmp = tempfile.mktemp(suffix=".wav"); wavfile.write(tmp, SR, mix)
    out = "assets/music/bed.mp3"
    run(["ffmpeg", "-hide_banner", "-y", "-i", tmp, "-af", "alimiter=limit=0.89:attack=5:release=80:level=disabled", "-c:a", "libmp3lame", "-b:a", "192k", out]); os.remove(tmp)
    print(f"wrote {out}: {dur(out):.2f}s (video {T:.2f}s)")


def main():
    bed, cfg = json.load(open(sys.argv[1])), json.load(open(sys.argv[2]))
    starts, t = {}, 0.0
    for c in cfg["chapters"]:
        starts[c["id"]] = (t, c); t += c["duration"]
    T = t + cfg.get("tail", 0)
    (build_tracks if "tracks" in bed else build_src)(bed, starts, T)


if __name__ == "__main__":
    main()
