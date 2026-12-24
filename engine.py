#!/usr/bin/env python3
"""Video Engine: a video is one JSON file, and any AI can edit it.

  python engine.py words  talk.mp4 -o words.json        listen, and time every word (needs faster-whisper)
  python engine.py rough  talk.mp4 -o edit.json         first cut: pauses and "um" removed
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
from pathlib import Path

DEFAULTS = {"size": [1080, 1920], "fps": 30, "fit": "crop"}
FILLERS = {"um", "umm", "uh", "uhm", "erm", "hmm", "mmm"}
IMAGES = {".png", ".jpg", ".jpeg", ".webp"}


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


def frames(edit: dict, seconds: float) -> int:
    return round(seconds * edit["fps"])


def layout(edit: dict) -> list[dict]:
    """Every clip with the second it starts at in the finished video. Lengths are whole frames, so sound never drifts."""
    out, at = [], 0
    for c in edit["clips"]:
        n = frames(edit, c["out"] - c["in"])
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
                s = max(w["start"], c["in"]) - c["in"] + c["start"]
                e = min(w["end"], c["out"]) - c["in"] + c["start"]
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
        crop = c.get("crop")
        if crop and not (len(crop) == 4 and all(0 <= n <= 1 for n in crop) and crop[2] > 0 and crop[3] > 0 and crop[0] + crop[2] <= 1.001 and crop[1] + crop[3] <= 1.001):
            bad.append(f"clip {i}: crop is [x, y, width, height] as parts of the picture, from 0 to 1")
    for b in edit.get("broll", []):
        if b.get("source") not in edit["sources"]:
            bad.append(f'b-roll: unknown source "{b.get("source")}"')
    if edit.get("music") and not file(edit, edit["music"]["file"]).is_file():
        bad.append(f"music file not found: {edit['music']['file']}")
    if bad:
        return bad, warn

    total = sum(c["length"] for c in layout(edit))
    words = words_of(edit)
    for i, c in enumerate(edit["clips"], 1):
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
    cap = {"on": False, "words": 4, "font": "Arial", "size": round(min(W, H) * 0.085), "color": "#FFFFFF", "active": "#FFD84D", "place": 0.72, **(edit.get("captions") or {})}
    lines = []
    if cap["on"]:
        chunks = group(spoken(edit), cap["words"])
        for i, g in enumerate(chunks):
            nxt = chunks[i + 1][0]["start"] if i + 1 < len(chunks) else math.inf
            for k, w in enumerate(g):
                end = g[k + 1]["start"] if k + 1 < len(g) else min(w["end"] + 0.25, nxt)
                body = " ".join((f"{{\\c{colour(cap['active'])}}}{clean(x['word'])}{{\\c{colour(cap['color'])}}}" if j == k else clean(x["word"])) for j, x in enumerate(g))
                lines.append(f"Dialogue: 0,{stamp(w['start'])},{stamp(end)},Caption,,0,0,0,,{body}")
    for t in edit.get("titles", []):
        lines.append(f"Dialogue: 1,{stamp(t['at'])},{stamp(t['at'] + t['length'])},Title,,0,0,0,,{{\\fad(120,120)}}{clean(t['text'])}")
    if not lines:
        return None
    side, edge = round(W * 0.08), max(2, round(cap["size"] * 0.09))
    style = lambda n, size, align, v: f"Style: {n},{cap['font']},{size},{colour(cap['color'])},{colour(cap['color'])},&H00101010,&H64000000,-1,0,0,0,100,100,0,0,1,{edge},0,{align},{side},{side},{v},1"
    return "\n".join(["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 0", "ScaledBorderAndShadow: yes", "",
        "[V4+ Styles]", "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        style("Caption", cap["size"], 2, round(H * (1 - cap["place"]))), style("Title", round(cap["size"] * 1.25), 8, round(H * 0.12)), "",
        "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text", *lines, ""])


# ---------- render ----------

def picture(edit: dict, crop: list | None, fit: str) -> str:
    W, H = edit["size"]
    first = f"crop=iw*{crop[2]}:ih*{crop[3]}:iw*{crop[0]}:ih*{crop[1]}," if crop else ""
    if fit == "blur":
        return (f"{first}split[a][b];[a]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},gblur=sigma=30[bg];"
                f"[b]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2")
    return f"{first}scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"


def part(edit: dict, clip: dict, cache: Path) -> tuple[Path, bool]:
    """One clip as its own file. The name comes from everything that shapes it, so an unchanged clip is reused."""
    src = file(edit, edit["sources"][clip["source"]])
    st = src.stat()
    fit = clip.get("fit", edit["fit"])
    key = json.dumps([4, str(src), st.st_size, st.st_mtime_ns, edit["size"], edit["fps"], fit, clip["in"], clip["frames"], clip.get("crop"), clip.get("volume", 1)])
    out = cache / f"{hashlib.sha256(key.encode()).hexdigest()[:20]}.mkv"
    if out.exists():
        return out, False
    m, n = probe(src), clip["length"]
    args = ["-loop", "1", "-i", src] if m["image"] else ["-ss", clip["in"], "-i", src]
    sound = "[0:a]" if m["audio"] else "[1:a]"
    if not m["audio"]:
        args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
    fade = min(0.008, n / 4)  # a tiny fade stops clicks where two parts meet
    graph = (f"[0:v]setpts=PTS-STARTPTS,fps={edit['fps']},{picture(edit, clip.get('crop'), fit)},tpad=stop_mode=clone:stop_duration=1,setsar=1,format=yuv420p[v];"
             f"{sound}asetpts=PTS-STARTPTS,aresample=48000,aformat=channel_layouts=stereo,volume={clip.get('volume', 1)},apad,atrim=duration={n:.6f},"
             f"afade=t=in:d={fade:.4f},afade=t=out:st={n - fade:.6f}:d={fade:.4f}[a]")
    tmp = out.with_suffix(".tmp.mkv")
    ffmpeg(*args, "-filter_complex", graph, "-map", "[v]", "-map", "[a]", "-frames:v", clip["frames"], "-t", f"{n:.6f}",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-c:a", "pcm_s16le", tmp)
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
    made = [part(edit, c, cache) for c in clips]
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
        args += ["-stream_loop", "-1", "-i", file(edit, mu["file"])]
        graph += [f"[{n}:a]aresample=48000,aformat=channel_layouts=stereo,volume={mu.get('volume', 0.25)},atrim=duration={total:.6f},afade=t=out:st={max(0, total - 1.5):.3f}:d=1.5[mus]",
                  "[0:a]asplit[talk][duck]", "[mus][duck]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400[low]",
                  "[talk][low]amix=inputs=2:duration=first:normalize=0[mix]"]
        a = "mix"
    graph.append(f"[{a}]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[aout]")
    out = out.resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    ffmpeg(*args, "-filter_complex", ";".join(graph), "-map", "[vout]", "-map", "[aout]", "-t", f"{total:.6f}", "-c:v", "libx264", "-preset", "veryfast" if draft else "medium",
           "-crf", "26" if draft else "19", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out, cwd=cache)
    return {"file": str(out), "seconds": round(total, 2), "parts": len(made), "made_again": sum(new for _, new in made), "warnings": warn}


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
