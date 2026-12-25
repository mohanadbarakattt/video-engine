#!/usr/bin/env python3
"""Makes the looks (.cube colour files) and seven of the sounds in this folder, from maths only. CREDITS.md lists where the rest come from.

  python assets/make.py          make them all again
Change a function below, run it, and your version is used in every video.
"""
import math
import random
import struct
import wave
from pathlib import Path

HERE = Path(__file__).parent
SIZE, RATE = 13, 48000
mix = lambda a, b, t: a + (b - a) * t
luma = lambda r, g, b: 0.2126 * r + 0.7152 * g + 0.0722 * b


def curve(x, k):  # soft S-curve: k > 0 adds contrast
    return mix(x, x * x * (3 - 2 * x), k)


def tint(c, shadow, light, amount):  # one colour in the dark parts, another in the bright ones
    y = luma(*c)
    return [v + amount * (mix(s, l, y) - 0.5) for v, s, l in zip(c, shadow, light)]


def saturate(c, k):
    y = luma(*c)
    return [mix(y, v, k) for v in c]


LOOKS = {
    "warm": lambda c: saturate(tint([curve(v, .25) for v in c], (.5, .47, .44), (.60, .52, .38), .5), 1.08),
    "cinema": lambda c: saturate(tint([curve(v, .55) for v in c], (.36, .52, .60), (.62, .52, .38), .45), .95),
    "faded": lambda c: [mix(.09, .93, v) for v in saturate(curve_all(c, .1), .78)],
    "mono": lambda c: [curve(luma(*c), .5)] * 3,
    "night": lambda c: [v * .82 for v in saturate(tint([curve(v, .3) for v in c], (.40, .47, .66), (.45, .50, .60), .5), .72)],
    "vivid": lambda c: saturate([curve(v, .4) for v in c], 1.38),
}


def curve_all(c, k):
    return [curve(v, k) for v in c]


def look(name, fn):
    rows = [f'TITLE "{name}"', f"LUT_3D_SIZE {SIZE}"]
    s = SIZE - 1
    for b in range(SIZE):
        for g in range(SIZE):
            for r in range(SIZE):
                rows.append(" ".join(f"{min(1, max(0, v)):.4f}" for v in fn([r / s, g / s, b / s])))
    (HERE / "looks" / f"{name}.cube").write_text("\n".join(rows) + "\n", encoding="ascii", newline="\n")


def noise(rng, cut):  # noise through a simple moving low-pass; cut(t) is 0 (dull) to 1 (bright)
    y = 0.0
    def step(t):
        nonlocal y
        y += cut(t) * (rng.uniform(-1, 1) - y)
        return y
    return step


def swept(f):  # a sine whose pitch f(t) can move without clicks
    p = 0.0
    def step(t):
        nonlocal p
        p += 2 * math.pi * f(t) / RATE
        return math.sin(p)
    return step


def sounds(rng):
    air, up, tick, body = noise(rng, lambda t: .02 + .5 * math.sin(math.pi * min(1, t / .45)) ** 2), noise(rng, lambda t: .01 + .35 * (t / 1.6) ** 2), noise(rng, lambda t: .9), noise(rng, lambda t: .12)
    boom, blip, rise, ding = swept(lambda t: 42 + 110 * math.exp(-t * 28)), swept(lambda t: 420 + 900 * math.exp(-((t - .035) / .02) ** 2)), swept(lambda t: 160 * 2 ** (2 * t / 1.6)), swept(lambda t: 1318.5)
    return {
        "whoosh": (.45, lambda t: 1.6 * air(t) * math.sin(math.pi * t / .45) ** 2),
        "pop": (.12, lambda t: blip(t) * math.exp(-t * 38)),
        "click": (.05, lambda t: tick(t) * math.exp(-t * 170)),
        "hit": (.9, lambda t: boom(t) * math.exp(-t * 5) + .5 * body(t) * math.exp(-t * 30)),
        "riser": (1.6, lambda t: (t / 1.6) ** 2 * (.8 * up(t) + .22 * rise(t))),
        "shutter": (.22, lambda t: tick(t) * (math.exp(-t * 120) + (.7 * math.exp(-(t - .09) * 110) if t > .09 else 0))),
        "ding": (1.1, lambda t: ding(t) * math.exp(-t * 4.5) + .3 * math.sin(2 * math.pi * 2637 * t) * math.exp(-t * 8)),
    }


def sound(name, length, fn):
    n = int(length * RATE)
    s = [fn(i / RATE) * min(1, i / 96, (n - i) / 480) for i in range(n)]
    top = max(map(abs, s)) or 1
    with wave.open(str(HERE / "sounds" / f"{name}.wav"), "wb") as w:
        w.setparams((1, 2, RATE, n, "NONE", ""))
        w.writeframes(b"".join(struct.pack("<h", int(v / top * 26000)) for v in s))


if __name__ == "__main__":
    for d in ("looks", "sounds"):
        (HERE / d).mkdir(exist_ok=True)
    for name, fn in LOOKS.items():
        look(name, fn)
    for name, (length, fn) in sounds(random.Random(7)).items():
        sound(name, length, fn)
    print(f"{len(LOOKS)} looks and 7 sounds made in {HERE}")
