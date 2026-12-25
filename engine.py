#!/usr/bin/env python3
"""Video Engine: a video is one JSON file, and any AI can edit it.

  python engine.py words  talk.mp4 -o words.json        listen, and time every word (needs faster-whisper)
  python engine.py rough  talk.mp4 -o edit.json         first cut: pauses and "um" removed
  python engine.py montage song.mp3 a.mp4 b.jpg -o edit.json   pictures and footage cut on the beat
  python engine.py check  edit.json                     find problems before rendering
  python engine.py render edit.json -o out.mp4          make the video; only changed parts are made again
  python engine.py sheet  out.mp4 -o sheet.jpg          stills on one page, so an AI can look at the result

Needs Python 3.10+ and FFmpeg. Everything runs on your computer.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import subprocess
import sys
from array import array
from pathlib import Path

DEFAULTS = {"size": [1080, 1920], "fps": 30, "fit": "crop"}
FILLERS = {"um", "umm", "uh", "uhm", "erm", "hmm", "mmm"}
IMAGES = {".png", ".jpg", ".jpeg", ".webp"}
ASSETS = Path(__file__).resolve().parent / "assets"
MOVES = ("push-in", "pull-out", "punch", "shake")
EFFECTS = ("film", "vhs", "split", "tiny")
ENTERS = ("dip", "flash", "zoom", "whip", "glitch")
CAPTIONS = ("active", "pop", "box", "clean", "build")
TITLES = ("plain", "big", "box", "lower")


class EditError(Exception):
    pass


def run(args: list, cwd: Path | None = None) -> str:
    try:
        p = subprocess.run([str(a) for a in args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    except FileNotFoundError:
        raise EditError(f"{args[0]} is not installed, or not on your PATH. Get it from https://ffmpeg.org") from None
    if p.returncode:
        raise EditError(f"{args[0]} failed:\n" + "\n".join(p.stderr.strip().splitlines()[-6:]))
    return p.stdout + p.stderr


def ffmpeg(*args, cwd: Path | None = None) -> str:
    return run(["ffmpeg", "-hide_banner", "-nostdin", "-y", *args], cwd)


def probe(path: Path) -> dict:
    if not path.is_file():
        raise EditError(f"File not found: {path}")
    d = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", path]))
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), None)
    return {"length": float(d["format"].get("duration") or 0), "video": bool(v), "image": path.suffix.lower() in IMAGES,
            "audio": any(s["codec_type"] == "audio" for s in d["streams"]), "size": [v["width"], v["height"]] if v else None}


# ---------- the edit file ----------

def load(path: Path) -> dict:
    try:
        edit = {**DEFAULTS, **json.loads(path.read_text(encoding="utf-8"))}
    except json.JSONDecodeError as e:
        raise EditError(f"{path} is not valid JSON: line {e.lineno}, {e.msg}") from None
    edit["_dir"] = path.resolve().parent
    return edit


def file(edit: dict, name: str) -> Path:
    return (edit["_dir"] / name).resolve()


def asset(edit: dict, name: str, kind: str, ext: str) -> Path:
    """A built-in look, sound or music track by name, or your own file."""
    own = ASSETS / kind / f"{name}{ext}"
    return own if re.fullmatch(r"[a-z-]+", str(name)) and own.is_file() else file(edit, str(name))


def frames(edit: dict, seconds: float) -> int:
    return round(seconds * edit["fps"])


def layout(edit: dict) -> list[dict]:
    """Every clip with the second it starts at in the finished video. Lengths are whole frames, so sound never drifts."""
    out, at = [], 0
    for c in edit["clips"]:
        n = frames(edit, (c["out"] - c["in"]) / c.get("speed", 1))
        out.append({**c, "start": at / edit["fps"], "length": n / edit["fps"], "frames": n})
        at += n
    return out


def words_of(edit: dict) -> dict[str, list]:
    w = edit.get("words") or {}
    return {s: json.loads(file(edit, p).read_text(encoding="utf-8")) for s, p in w.items()}


def spoken(edit: dict) -> list[dict]:
    """The words that are left after cutting, at their time in the finished video."""
    words, out = words_of(edit), []
    for c in layout(edit):
        for w in words.get(c["source"], []):
            mid = (w["start"] + w["end"]) / 2
            if c["in"] <= mid < c["out"]:
                speed = c.get("speed", 1)
                s = (max(w["start"], c["in"]) - c["in"]) / speed + c["start"]
                e = (min(w["end"], c["out"]) - c["in"]) / speed + c["start"]
                out.append({"word": w["word"].strip(), "start": s, "end": e})
    return out


# ---------- check ----------

def check(edit: dict) -> tuple[list[str], list[str]]:
    """Errors stop a render. Warnings are things a viewer would notice."""
    bad, warn, info = [], [], {}
    for key in ("sources", "clips"):
        if not edit.get(key):
            return [f'"{key}" is missing or empty'], []
    for name, p in edit["sources"].items():
        try:
            info[name] = probe(file(edit, p))
        except EditError as e:
            bad.append(str(e))
    W, H = edit["size"]
    if W % 2 or H % 2:
        bad.append("size must be even numbers")
    for i, c in enumerate(edit["clips"], 1):
        m = info.get(c.get("source"))
        if not m:
            bad.append(f'clip {i}: unknown source "{c.get("source")}"')
        elif c["out"] - c["in"] < 2 / edit["fps"]:
            bad.append(f"clip {i}: out must be later than in")
        elif c["in"] < 0 or (not m["image"] and c["out"] > m["length"] + 0.1):
            bad.append(f"clip {i}: {c['in']}-{c['out']} is outside the recording ({m['length']:.2f} s)")
        if not 0.25 <= c.get("speed", 1) <= 4:
            bad.append(f"clip {i}: speed goes from 0.25 (slow) to 4 (fast)")
        for key, known in (("move", MOVES), ("effect", EFFECTS), ("enter", ENTERS)):
            if c.get(key) and c[key] not in known:
                bad.append(f'clip {i}: {key} "{c[key]}" is not one of {", ".join(known)}')
        crop = c.get("crop")
        if crop and not (len(crop) == 4 and all(0 <= n <= 1 for n in crop) and crop[2] > 0 and crop[3] > 0 and crop[0] + crop[2] <= 1.001 and crop[1] + crop[3] <= 1.001):
            bad.append(f"clip {i}: crop is [x, y, width, height] as parts of the picture, from 0 to 1")
    for b in edit.get("broll", []):
        if b.get("source") not in edit["sources"]:
            bad.append(f'b-roll: unknown source "{b.get("source")}"')
    for name in {edit.get("look"), *(c.get("look") for c in edit["clips"])} - {None, "none"}:
        if not asset(edit, name, "looks", ".cube").is_file():
            bad.append(f'look "{name}" not found: use {", ".join(sorted(p.stem for p in (ASSETS / "looks").glob("*.cube")))}, or a .cube file')
    for x in edit.get("sounds", []):
        if not asset(edit, x["sound"], "sounds", ".wav").is_file():
            bad.append(f'sound "{x["sound"]}" not found: use {", ".join(sorted(p.stem for p in (ASSETS / "sounds").glob("*.wav")))}, or a file')
    for name, known in [((edit.get("captions") or {}).get("style"), CAPTIONS), *((t.get("style"), TITLES) for t in edit.get("titles", []))]:
        if name and name not in known:
            bad.append(f'text style "{name}" is not one of {", ".join(known)}')
    if edit.get("music") and not asset(edit, edit["music"]["file"], "music", ".m4a").is_file():
        bad.append(f'music "{edit["music"]["file"]}" not found: use {", ".join(sorted(p.stem for p in (ASSETS / "music").glob("*.m4a")))}, or a file')
    if bad:
        return bad, warn

    total = sum(c["length"] for c in layout(edit))
    words = words_of(edit)
    used = {c["enter"] for c in edit["clips"][1:] if c.get("enter")}
    if edit["clips"][0].get("enter"):
        warn.append("clip 1 has an enter, but nothing comes before it")
    if len(used) > 2:
        warn.append(f"{len(used)} kinds of transition ({', '.join(sorted(used))}); one or two feel planned, more feel random")
    for i, c in enumerate(edit["clips"], 1):
        if c.get("speed", 1) > 1.6 and any(c["in"] < w["start"] < c["out"] for w in words.get(c["source"], [])):
            warn.append(f"clip {i}: speech at {c['speed']}x is hard to follow")
        for w in words.get(c["source"], []):
            for edge in ("in", "out"):
                if w["start"] + 0.04 < c[edge] < w["end"] - 0.04:
                    warn.append(f'clip {i}: "{edge}" at {c[edge]} cuts inside the word "{w["word"].strip()}" ({w["start"]:.2f}-{w["end"]:.2f})')
    said = spoken(edit)
    for a, b in zip(said, said[1:]):
        if b["start"] - a["end"] > 1.2:
            warn.append(f'{a["end"]:.1f} s: {b["start"] - a["end"]:.1f} s of silence after "{a["word"]}"')
    if said and said[0]["start"] > 1:
        warn.append(f"nobody speaks for the first {said[0]['start']:.1f} s")
    if said and total - said[-1]["end"] < 0.25:
        warn.append("the video ends right on the last word; leave about half a second")
    for t in edit.get("titles", []):
        n = len(t["text"].split())
        if t["at"] + t["length"] > total + 0.05:
            warn.append(f'title "{t["text"]}" runs past the end')
        if t["length"] < 0.8 + n * 0.25:
            warn.append(f'title "{t["text"]}" is too short to read; give it {0.8 + n * 0.25:.1f} s')
        if n > 9:
            warn.append(f'title "{t["text"]}" has {n} words; 6 or fewer read faster')
    for b in edit.get("broll", []):
        if b["at"] + b["length"] > total + 0.05:
            warn.append(f"b-roll at {b['at']} s runs past the end")
    return bad, warn


# ---------- words and the first cut ----------

def transcribe(path: Path, model: str, language: str | None) -> list[dict]:
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        raise EditError("Listening needs one extra package: pip install faster-whisper") from None
    segments, _ = WhisperModel(model, compute_type="int8").transcribe(str(path), language=language, word_timestamps=True, vad_filter=True)
    return [{"word": w.word.strip(), "start": round(w.start, 3), "end": round(w.end, 3)} for s in segments for w in s.words]


def from_words(words: list[dict], length: float, gap: float, pad: float) -> list[list[float]]:
    keep = [w for w in words if re.sub(r"\W", "", w["word"].lower()) not in FILLERS]
    out: list[list[float]] = []
    for w, prev in zip(keep, [None, *keep]):
        skipped = prev is not None and any(prev["end"] <= x["start"] < w["start"] for x in words if x not in keep)
        if out and w["start"] - prev["end"] <= gap and not skipped:
            out[-1][1] = w["end"]
        else:
            out.append([w["start"], w["end"]])
    # Room to breathe, without reaching into a neighbouring word or the next part.
    for r in out:
        before = max([w["end"] for w in words if w["end"] <= r[0] + 1e-6], default=0)
        after = min([w["start"] for w in words if w["start"] >= r[1] - 1e-6], default=length)
        r[0], r[1] = max(r[0] - pad, (before + r[0]) / 2, 0), min(r[1] + pad, (after + r[1]) / 2, length)
    if out:
        out[-1][1] = min(length, max(out[-1][1], keep[-1]["end"] + 0.5))
    return out


def from_silence(path: Path, length: float, gap: float, pad: float, noise: float) -> list[list[float]]:
    log = ffmpeg("-i", path, "-vn", "-af", f"silencedetect=noise={noise}dB:d={gap}", "-f", "null", "-")
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", log)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
    out, at = [], 0.0
    for s, e in zip(starts, ends + [length] * (len(starts) - len(ends))):
        if s - at > 0.15:
            out.append([max(0, at - pad), min(length, s + pad)])
        at = e
    if length - at > 0.15:
        out.append([max(0, at - pad), length])
    return out


def rough(path: Path, out: Path, size: list[int], words: Path | None, gap: float, pad: float, noise: float) -> dict:
    m = probe(path)
    rel = lambda p: Path(p).resolve().as_posix() if Path(p).resolve().parent != out.resolve().parent else Path(p).name
    if words:
        parts = from_words(json.loads(words.read_text(encoding="utf-8")), m["length"], gap, pad)
    elif m["audio"]:
        parts = from_silence(path, m["length"], gap, pad, noise)
    else:
        parts = [[0, m["length"]]]
    if not parts:
        raise EditError("No speech or sound found. Try a lower --noise, such as -45")
    edit = {"size": size, "fps": 30, "sources": {"main": rel(path)},
            "clips": [{"source": "main", "in": round(a, 3), "out": round(b, 3)} for a, b in parts]}
    if words:
        edit |= {"words": {"main": rel(words)}, "captions": {"on": True}}
    out.write_text(json.dumps(edit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return edit


# ---------- captions and titles ----------

def stamp(t: float) -> str:
    cs = max(0, round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def colour(hex_: str) -> str:
    r, g, b = re.fullmatch(r"#?(..)(..)(..)", hex_).groups()
    return f"&H00{b}{g}{r}".upper()


def clean(text: str) -> str:
    return text.replace("\\", "/").replace("{", "(").replace("}", ")").replace("\n", " ")


def group(words: list[dict], most: int) -> list[list[dict]]:
    out: list[list[dict]] = []
    for w in words:
        last = out[-1] if out else None
        if last and len(last) < most and w["start"] - last[-1]["end"] < 0.6 and not re.search(r"[.!?؟]$", last[-1]["word"]):
            last.append(w)
        else:
            out.append([w])
    return out


def subtitles(edit: dict) -> str | None:
    W, H = edit["size"]
    cap = {"on": False, "style": "active", "font": "Arial", "size": round(min(W, H) * 0.085), "color": "#FFFFFF", "active": "#FFD84D", "place": 0.72, **(edit.get("captions") or {})}
    kind = cap["style"]
    cap.setdefault("words", {"pop": 1, "clean": 5}.get(kind, 4))
    paint = lambda c: f"{{\\c{colour(c)}}}"
    pop = "{\\fscx70\\fscy70\\t(0,90,\\fscx100\\fscy100)}"
    lines = []
    if cap["on"]:
        chunks = group(spoken(edit), cap["words"])
        for i, g in enumerate(chunks):
            nxt = chunks[i + 1][0]["start"] if i + 1 < len(chunks) else math.inf
            last = min(g[-1]["end"] + 0.25, nxt)
            text = [clean(x["word"]) for x in g]
            if kind in ("box", "clean", "pop"):
                body = " ".join(text)
                body = {"box": body, "clean": body.lower(), "pop": pop + body.upper()}[kind]
                lines.append(f"Dialogue: 0,{stamp(g[0]['start'])},{stamp(last)},Caption,,0,0,0,,{body}")
                continue
            for k, w in enumerate(g):
                end = g[k + 1]["start"] if k + 1 < len(g) else last
                if kind == "build":  # words arrive one by one; the rest hold their place unseen, so the line never jumps
                    body = " ".join(text[:k + 1]) + ("{\\alpha&HFF&} " + " ".join(text[k + 1:]) if k + 1 < len(g) else "")
                else:
                    body = " ".join(paint(cap["active"]) + t + paint(cap["color"]) if j == k else t for j, t in enumerate(text))
                lines.append(f"Dialogue: 0,{stamp(w['start'])},{stamp(end)},Caption,,0,0,0,,{body}")
    for t in edit.get("titles", []):
        look = t.get("style", "plain")
        entry = pop if look == "big" else "{\\fad(120,120)}"
        lines.append(f"Dialogue: 1,{stamp(t['at'])},{stamp(t['at'] + t['length'])},Title-{look},,0,0,0,,{entry}{clean(t['text'])}")
    if not lines:
        return None
    side = round(W * 0.08)

    def style(name, size, align, v, box=False, bold=-1):
        edge = round(size * 0.22) if box else max(2, round(size * 0.09))
        ink, back = colour(cap["color"]), "&H00201810" if box else "&H00101010"
        return f"Style: {name},{cap['font']},{size},{ink},{ink},{back},{back},{bold},0,0,0,100,100,0,0,{3 if box else 1},{edge},0,{align},{side},{side},{v},-1"
    size, low = cap["size"], round(H * (1 - cap["place"]))
    return "\n".join(["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 0", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]", "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        style("Caption", round(size * {"pop": 1.6, "clean": .8}.get(kind, 1)), 2, low, box=kind == "box", bold=0 if kind == "clean" else -1),
        style("Title-plain", round(size * 1.25), 8, round(H * 0.12)), style("Title-big", round(size * 2), 5, 0),
        style("Title-box", round(size * 1.1), 8, round(H * 0.12), box=True), style("Title-lower", round(size * .75), 1, round(H * .1), box=True), "",
        "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text", *lines, ""])


# ---------- render ----------

def picture(edit: dict, crop: list | None, fit: str) -> str:
    W, H = edit["size"]
    first = f"crop=iw*{crop[2]}:ih*{crop[3]}:iw*{crop[0]}:ih*{crop[1]}," if crop else ""
    if fit == "blur":
        return (f"{first}split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},gblur=sigma=30[bg];"
                f"[b]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2")
    return f"{first}scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"


def motion(edit: dict, clip: dict, leave: str | None) -> str:
    """Camera moves, and the two halves of a zoom or whip transition. `on` counts frames."""
    W, H = edit["size"]
    n, k = clip["frames"], min(max(2, round(edit["fps"] * 0.13)), clip["frames"] // 2)
    zoom, x, y, after = [], "0", "0", ""
    move, came = clip.get("move"), clip.get("enter")
    if move == "push-in":
        zoom.append(f"0.14*on/{n}")
    elif move == "pull-out":
        zoom.append(f"0.14*(1-on/{n})")
    elif move == "punch":
        zoom.append("0.14")
    elif move == "shake":
        zoom.append("0.06")
        x, y = "iw*0.012*(sin(on*1.9)+0.6*sin(on*3.1))", "ih*0.008*(cos(on*2.3)+0.6*sin(on*4.1))"
    first, last = f"max(0,1-on/{k})", f"max(0,1-({n - 1}-on)/{k})"
    edges = [(first, came, f"lt(n,{k})", 1), (last, leave, f"gte(n,{n - k})", -1)]
    for amount, kind, when, side in edges:
        if kind == "zoom":
            zoom.append(f"0.7*pow({amount},2)")
            after += f",gblur=sigma={W / 90:.1f}:enable='{when}'"
        elif kind == "whip":
            zoom.append(f"0.5*min(1,{amount}*3)")
            x += f"{'+' if side > 0 else '-'}iw*0.16*{amount}"
            after += f",avgblur=sizeX={max(2, W // 14)}:sizeY=1:enable='{when}'"
    if not zoom:
        return ""
    # twice the size first: the zoom moves in whole pixels, and small ones do not show as jitter
    return (f",scale={W * 2}:{H * 2},zoompan=z='1+{'+'.join(zoom)}':x='max(0,min(iw-iw/zoom,iw/2-iw/zoom/2+{x}))':y='max(0,min(ih-ih/zoom,ih/2-ih/zoom/2+{y}))'"
            f":d=1:s={W}x{H}:fps={edit['fps']}{after}")


def colours(edit: dict, clip: dict, leave: str | None) -> str:
    """Effects, and the flash, dip and glitch at the edges."""
    W, H = edit["size"]
    n, fps = clip["length"], edit["fps"]
    px = max(1, round(W / 180))
    out = {None: "", "film": ",noise=alls=11:allf=t,vignette=PI/5",
           "vhs": f",eq=saturation=0.7:contrast=0.94:brightness=0.02,gblur=sigma={W / 900:.2f}:steps=1,rgbashift=rh={px}:bh=-{px},noise=alls=16:allf=t,drawgrid=w=iw+2:h={max(3, H // 360)}:t=1:c=black@0.22",
           "split": f",rgbashift=rh={px * 2}:bh=-{px * 2}",
           # a sharp band across the middle, soft above and below. The mask is drawn once and reused.
           "tiny": (f",format=gbrp,eq=saturation=1.35:contrast=1.06,format=gbrp,split[ta][tb];[tb]gblur=sigma={W / 110:.1f}[tc];"
                    f"color=black:s={W}x{H}:r={fps},trim=end_frame=1,format=gbrp,geq=r='255*min(1,max(0,abs(Y/H-0.55)-0.1)*5)':g='255*min(1,max(0,abs(Y/H-0.55)-0.1)*5)':b='255*min(1,max(0,abs(Y/H-0.55)-0.1)*5)',loop=-1:1[tm];"
                    "[ta][tc][tm]maskedmerge")}[clip.get("effect")]
    for kind, start, a, b in ((clip.get("enter"), True, 0, min(.2, n / 2)), (leave, False, n - min(.1, n / 2), min(.1, n / 2))):
        way = "in" if start else "out"
        if kind in ("flash", "dip"):
            out += f",fade=t={way}:st={a:.4f}:d={b:.4f}:color={'white' if kind == 'flash' else 'black'}"
        elif kind == "glitch":
            when = f"lt(t,{b * .7:.4f})" if start else f"gte(t,{a:.4f})"
            out += f",rgbashift=rh={px * 5}:bh=-{px * 4}:gv={px * 2}:enable='{when}',noise=alls=45:allf=t:enable='{when}'"
    return out


def part(edit: dict, clip: dict, cache: Path, leave: str | None = None) -> tuple[Path, bool]:
    """One clip as its own file. The name comes from everything that shapes it, so an unchanged clip is reused."""
    src = file(edit, edit["sources"][clip["source"]])
    st = src.stat()
    fit = clip.get("fit", edit["fit"])
    look = clip.get("look", edit.get("look"))
    cube = asset(edit, look, "looks", ".cube").read_bytes() if look and look != "none" else b""
    lut = hashlib.sha256(cube).hexdigest()[:16] if cube else ""
    speed = clip.get("speed", 1)
    leave = leave if leave != "none" else None
    key = json.dumps([5, lut, speed, clip.get("move"), clip.get("effect"), clip.get("enter"), leave, str(src), st.st_size, st.st_mtime_ns, edit["size"], edit["fps"], fit, clip["in"], clip["frames"], clip.get("crop"), clip.get("volume", 1)])
    out = cache / f"{hashlib.sha256(key.encode()).hexdigest()[:20]}.mkv"
    if out.exists():
        return out, False
    m, n = probe(src), clip["length"]
    if lut:
        (cache / f"{lut}.cube").write_bytes(cube)
    grade = f",lut3d={lut}.cube" if lut else ""
    tempo = "".join(f",atempo={f:.6f}" for f in ([] if speed == 1 else [speed] if .5 <= speed <= 2 else [speed ** .5] * 2))
    args = ["-loop", "1", "-i", src] if m["image"] else ["-ss", clip["in"], "-i", src]
    sound = "[0:a]" if m["audio"] else "[1:a]"
    if not m["audio"]:
        args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    fade = min(0.008, n / 4)  # a tiny fade stops clicks where two parts meet
    graph = (f"[0:v]setpts=(PTS-STARTPTS)/{speed},fps={edit['fps']},{picture(edit, clip.get('crop'), fit)},setsar=1{motion(edit, clip, leave)}{grade}{colours(edit, clip, leave)},tpad=stop_mode=clone:stop_duration=1,setsar=1,format=yuv420p[v];"
             f"{sound}asetpts=PTS-STARTPTS,aresample=48000{tempo},aformat=channel_layouts=stereo,volume={clip.get('volume', 1)},apad,atrim=duration={n:.6f},"
             f"afade=t=in:d={fade:.4f},afade=t=out:st={n - fade:.6f}:d={fade:.4f}[a]")
    tmp = out.with_suffix(".tmp.mkv")
    ffmpeg(*args, "-filter_complex", graph, "-map", "[v]", "-map", "[a]", "-frames:v", clip["frames"], "-t", f"{n:.6f}",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-c:a", "pcm_s16le", tmp, cwd=cache)
    tmp.replace(out)
    return out, True


def render(edit: dict, out: Path, draft: bool = False) -> dict:
    bad, warn = check(edit)
    if bad:
        raise EditError("Fix these first:\n- " + "\n- ".join(bad))
    if draft:
        edit = {**edit, "size": [max(2, round(n / 4) * 2) for n in edit["size"]]}
        if (edit.get("captions") or {}).get("size"):
            edit["captions"] = {**edit["captions"], "size": round(edit["captions"]["size"] / 2)}
    cache = edit["_dir"] / ".engine"
    cache.mkdir(exist_ok=True)
    clips = layout(edit)
    made = [part(edit, c, cache, nxt.get("enter")) for c, nxt in zip(clips, [*clips[1:], {}])]
    total = sum(c["length"] for c in clips)
    (cache / "list.txt").write_text("".join(f"file '{p.name}'\n" for p, _ in made), encoding="utf-8")

    args, graph, v, n = ["-f", "concat", "-safe", "0", "-i", "list.txt"], [], "0:v", 1
    for b in edit.get("broll", []):
        src = file(edit, edit["sources"][b["source"]])
        args += (["-loop", "1", "-t", b["length"], "-i", src] if src.suffix.lower() in IMAGES else ["-ss", b.get("in", 0), "-t", b["length"], "-i", src])
        graph += [f"[{n}:v]fps={edit['fps']},{picture(edit, b.get('crop'), b.get('fit', 'crop'))},setsar=1,setpts=PTS-STARTPTS+{b['at']}/TB[b{n}]",
                  f"[{v}][b{n}]overlay=eof_action=pass:enable='between(t,{b['at']},{b['at'] + b['length']})'[v{n}]"]
        v, n = f"v{n}", n + 1
    subs = subtitles(edit)
    if subs:
        (cache / "text.ass").write_text(subs, encoding="utf-8")
        graph.append(f"[{v}]ass=text.ass[vt]")
        v = "vt"
    graph.append(f"[{v}]format=yuv420p[vout]")
    a = "0:a"
    if edit.get("music"):
        mu = edit["music"]
        args += ["-stream_loop", "-1", "-i", asset(edit, mu["file"], "music", ".m4a")]
        graph += [f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,volume={mu.get('volume', 0.25)},atrim=duration={total:.6f},afade=t=out:st={max(0, total - 1.5):.3f}:d=1.5[mus]",
                  "[0:a]asplit[talk][duck]", "[mus][duck]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[low]",
                  "[talk][low]amix=inputs=2:duration=first:normalize=0[mix]"]
        a, n = "mix", n + 1
    if edit.get("sounds"):
        ends = []
        for x in edit["sounds"]:
            args += ["-i", asset(edit, x["sound"], "sounds", ".wav")]
            graph.append(f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,volume={x.get('volume', 0.5)},adelay={max(0, round(x['at'] * 1000))}:all=1[s{n}]")
            ends.append(f"[s{n}]")
            n += 1
        graph.append(f"[{a}]{''.join(ends)}amix=inputs={len(ends) + 1}:duration=first:normalize=0[fx]")
        a = "fx"
    level = "loudnorm=I=-14:TP=-1.5:LRA=11," if total >= 3 else ""  # it needs 3 seconds to measure; shorter silence breaks it
    graph.append(f"[{a}]{level}aresample=48000[aout]")
    out = out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg(*args, "-filter_complex", ";".join(graph), "-map", "[vout]", "-map", "[aout]", "-t", f"{total:.6f}", "-c:v", "libx264", "-preset", "veryfast" if draft else "medium",
           "-crf", "26" if draft else "19", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out, cwd=cache)
    return {"file": str(out), "seconds": round(total, 2), "parts": len(made), "made_again": sum(new for _, new in made), "warnings": warn}


# ---------- music ----------

def beats(path: Path) -> dict:
    """Tempo and beat times of a song: how fast the loudness rises, then the steady pulse that fits those rises best."""
    rate, hop = 11025, 128
    raw = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-ac", "1", "-ar", str(rate), "-f", "s16le", "-"], capture_output=True).stdout
    s = array("h", raw[:len(raw) // 2 * 2])
    if len(s) < rate * 2:
        raise EditError(f"{path.name} is too short, or has no sound")
    loud = [math.log1p(sum(abs(v) for v in s[i:i + hop:2]) / hop / 40) for i in range(0, len(s) - hop, hop)]
    rise = [max(0.0, b - a) for a, b in zip(loud, loud[2:])]
    per = rate / hop
    around = lambda i: max(rise[max(0, i - 2):i + 3], default=0)
    used = rise[:int(per * 90)]  # a minute and a half is enough to find the tempo
    if sum(used) < 1e-6:
        raise EditError(f"No beat found in {path.name}")

    def fit(gap):  # best total of rises on a pulse with this gap, and where that pulse starts
        steps = max(1, int(gap // 2))
        return max((sum(used[int(o + k * gap)] for k in range(int((len(used) - 1 - o) / gap) + 1)) / (len(used) / gap), o) for o in (j * gap / steps for j in range(steps)))
    best = (0.0, 0.0, 120.0)
    smooth = [used[max(0, i - 1)] * .5 + v + used[min(len(used) - 1, i + 1)] * .5 for i, v in enumerate(used)]
    used = smooth
    for tenth in range(1400, 3601):  # 70 to 180 beats a minute
        bpm = tenth / 20
        score, start = fit(per * 60 / bpm)
        score *= math.exp(-.5 * (math.log2(bpm / 118) / .9) ** 2)  # when two tempos fit, take the one people tap
        if score > best[0]:
            best = (score, start, bpm)
    _, at, bpm = best
    out, gap = [], per * 60 / bpm
    while at < len(rise):  # follow the song if it drifts a little
        i = round(at)
        near = max(range(max(0, i - 3), min(len(rise), i + 4)), key=lambda j: rise[j], default=i)
        if rise[near] > .3 * around(i) and rise[near] > .05:
            at += (near - at) * .3
        out.append(round(max(0, at + 1) / per, 3))
        at += gap
    return {"bpm": round(bpm, 1), "beats": out}


def montage(song: Path, shots: list[Path], out: Path, size: list[int], length: float, every: int) -> dict:
    """Cuts on the beat. Every fourth cut gets a flash; pictures move slowly so they do not look frozen."""
    fps, b = 30, beats(song)
    length = min(length, probe(song)["length"])
    marks = [0, *(round(t * fps) for t in b["beats"][::every] if .25 < t < length - .25), round(length * fps)]
    rel = lambda p: p.resolve().as_posix() if p.resolve().parent != out.resolve().parent else p.name
    info = [probe(p) for p in shots]
    clips, used = [], [0.0] * len(shots)
    for i, (a, z) in enumerate(zip(marks, marks[1:])):
        k, n = i % len(shots), (z - a) / fps
        if n < 2 / fps:
            continue
        m = info[k]
        if not m["image"] and used[k] + n > m["length"]:
            used[k] = 0.0  # this shot ran out: start it again
        if not m["image"] and n > m["length"]:
            raise EditError(f"{shots[k].name} is shorter than one cut ({n:.1f} s). Use a lower --every or a longer shot")
        start = 0.0 if m["image"] else used[k]
        used[k] += n
        clips.append({"source": f"shot{k + 1}", "in": round(start, 4), "out": round(start + n, 4), "volume": 0, **({"move": ("push-in", "pull-out")[i % 2]} if m["image"] else {}), **({"enter": "flash"} if i and i % 4 == 0 else {})})
    edit = {"size": size, "fps": fps, "sources": {f"shot{i + 1}": rel(p) for i, p in enumerate(shots)}, "clips": clips, "music": {"file": rel(song), "volume": 1}}
    out.write_text(json.dumps(edit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"bpm": b["bpm"], "cuts": len(clips), "seconds": round(marks[-1] / fps, 2)}


def sheet(video: Path, out: Path, count: int) -> None:
    m = probe(video)
    cols = min(count, 6)
    step = m["length"] / count
    ffmpeg("-i", video, "-vf", f"tpad=stop_mode=clone:stop_duration={step:.4f},fps=1/{step:.4f}:start_time={step / 2:.4f},scale=320:-2,tile={cols}x{math.ceil(count / cols)}:padding=8:margin=8:color=white", "-frames:v", "1", "-update", "1", out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("words"); p.add_argument("file", type=Path); p.add_argument("-o", type=Path, default=Path("words.json")); p.add_argument("--model", default="small"); p.add_argument("--language")
    p = sub.add_parser("rough"); p.add_argument("file", type=Path); p.add_argument("-o", type=Path, default=Path("edit.json")); p.add_argument("--words", type=Path)
    p.add_argument("--wide", action="store_true", help="1920x1080 instead of 1080x1920"); p.add_argument("--gap", type=float, default=0.5); p.add_argument("--pad", type=float, default=0.12); p.add_argument("--noise", type=float, default=-35)
    p = sub.add_parser("beats", help="print the tempo and beat times of a song"); p.add_argument("song", type=Path)
    p = sub.add_parser("montage"); p.add_argument("song", type=Path); p.add_argument("shots", type=Path, nargs="+"); p.add_argument("-o", type=Path, default=Path("edit.json"))
    p.add_argument("--wide", action="store_true"); p.add_argument("--length", type=float, default=20); p.add_argument("--every", type=int, default=2, help="cut every so many beats")
    p = sub.add_parser("check"); p.add_argument("edit", type=Path)
    p = sub.add_parser("render"); p.add_argument("edit", type=Path); p.add_argument("-o", type=Path, default=Path("out.mp4")); p.add_argument("--draft", action="store_true", help="half size and quick, for checking")
    p = sub.add_parser("sheet"); p.add_argument("video", type=Path); p.add_argument("-o", type=Path, default=Path("sheet.jpg")); p.add_argument("--count", type=int, default=12)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "words":
            w = transcribe(a.file, a.model, a.language)
            a.o.write_text(json.dumps(w, indent=0, ensure_ascii=False), encoding="utf-8")
            print(f"{len(w)} words -> {a.o}")
        elif a.cmd == "rough":
            e = rough(a.file, a.o, [1920, 1080] if a.wide else [1080, 1920], a.words, a.gap, a.pad, a.noise)
            kept = sum(c["out"] - c["in"] for c in e["clips"])
            print(f"{len(e['clips'])} parts, {kept:.1f} s kept of {probe(a.file)['length']:.1f} s -> {a.o}")
        elif a.cmd == "beats":
            print(json.dumps(beats(a.song)))
        elif a.cmd == "montage":
            m = montage(a.song, a.shots, a.o, [1920, 1080] if a.wide else [1080, 1920], a.length, max(1, a.every))
            print(f"{m['cuts']} cuts at {m['bpm']} beats a minute, {m['seconds']} s -> {a.o}")
        elif a.cmd == "check":
            bad, warn = check(load(a.edit))
            print("\n".join([f"ERROR  {x}" for x in bad] + [f"LOOK   {x}" for x in warn]) or "No problems found")
            return 1 if bad else 0
        elif a.cmd == "render":
            print(json.dumps(render(load(a.edit), a.o, a.draft), indent=2, ensure_ascii=False))
        elif a.cmd == "sheet":
            sheet(a.video, a.o, a.count)
            print(a.o)
    except EditError as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8"); sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
