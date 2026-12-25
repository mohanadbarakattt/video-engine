"""Makes its own footage with FFmpeg, so there is nothing to download. Run: python -m unittest discover tests"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
import engine as en

# Three beeps with pauses between them stand in for speech.
WORDS = [("Hello", .5, .9), ("there", 1.0, 1.5), ("um", 2.6, 2.9), ("this", 3.0, 3.4), ("works.", 3.5, 4.0), ("مرحبا", 6.0, 6.8)]


class Engine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = cls.dir = Path(cls.tmp.name)
        loud = "+".join(f"between(t,{a},{b})" for _, a, b in WORDS)
        en.ffmpeg("-f", "lavfi", "-i", "testsrc2=s=640x360:r=25:d=8", "-f", "lavfi", "-i", f"aevalsrc='0.5*sin(880*t)*({loud})':d=8:s=44100", "-shortest", d / "talk one.mp4")
        en.ffmpeg("-f", "lavfi", "-i", "color=red:s=300x300", "-frames:v", "1", d / "red.png")
        en.ffmpeg("-f", "lavfi", "-i", "sine=220:d=2", d / "music.wav")
        (d / "words.json").write_text(json.dumps([{"word": w, "start": a, "end": b} for w, a, b in WORDS]), encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def edit(self, **more):
        e = {"size": [180, 320], "fps": 30, "sources": {"main": "talk one.mp4", "red": "red.png"}, "words": {"main": "words.json"}, "clips": [{"source": "main", "in": .4, "out": 2.0}, {"source": "main", "in": 2.95, "out": 4.6}], **more}
        p = self.dir / "edit.json"
        p.write_text(json.dumps(e), encoding="utf-8")
        return en.load(p)

    def pixel(self, video, t, x, y):
        return tuple(subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", str(video), "-vf", f"crop=2:2:{x}:{y},format=rgb24", "-frames:v", "1", "-f", "rawvideo", "-"], capture_output=True).stdout[:3])

    def test_rough_cut_from_words(self):
        e = en.rough(self.dir / "talk one.mp4", self.dir / "r.json", [180, 320], self.dir / "words.json", .5, .12, -35)
        self.assertEqual(len(e["clips"]), 3)
        self.assertGreaterEqual(e["clips"][1]["in"], 2.9)  # "um" is gone
        self.assertEqual(en.check(en.load(self.dir / "r.json"))[0], [])
        self.assertFalse([w for w in en.check(en.load(self.dir / "r.json"))[1] if "inside the word" in w])

    def test_rough_cut_from_silence(self):
        e = en.rough(self.dir / "talk one.mp4", self.dir / "s.json", [180, 320], None, .5, .1, -35)
        self.assertEqual(len(e["clips"]), 3)

    def test_check_finds_problems(self):
        self.assertTrue(any("outside the recording" in x for x in en.check(self.edit(clips=[{"source": "main", "in": 0, "out": 99}]))[0]))
        self.assertTrue(any("unknown source" in x for x in en.check(self.edit(clips=[{"source": "nope", "in": 0, "out": 1}]))[0]))
        warn = en.check(self.edit(clips=[{"source": "main", "in": .7, "out": 7}], titles=[{"text": "One two three four", "at": 0, "length": .5}]))[1]
        for part in ('inside the word "Hello"', "of silence", "too short to read"):
            self.assertTrue(any(part in w for w in warn), part)

    def test_words_move_with_the_cut(self):
        said = en.spoken(self.edit())
        self.assertEqual([w["word"] for w in said], ["Hello", "there", "this", "works."])
        self.assertAlmostEqual(said[2]["start"], 1.6 + .05, places=2)

    def test_render_everything_and_reuse_parts(self):
        more = dict(captions={"on": True}, titles=[{"text": "It works", "at": 0, "length": 1.4}], broll=[{"source": "red", "at": 2, "length": .6}], music={"file": "music.wav"})
        out = self.dir / "out.mp4"
        r = en.render(self.edit(**more), out)
        m = en.probe(out)
        self.assertEqual((m["size"], m["audio"], r["made_again"]), ([180, 320], True, 2))
        self.assertAlmostEqual(m["length"], 3.25, delta=.08)
        red = self.pixel(out, 2.3, 10, 10)
        self.assertTrue(red[0] > 200 and red[1] < 60, red)
        self.assertFalse(self.pixel(out, 2.9, 10, 10)[0] > 200 and self.pixel(out, 2.9, 10, 10)[1] < 60)
        self.assertEqual(en.render(self.edit(**more), out)["made_again"], 0)
        clips = [{"source": "main", "in": .4, "out": 2.0}, {"source": "main", "in": 2.95, "out": 4.5}]
        self.assertEqual(en.render(self.edit(**{**more, "clips": clips}), out)["made_again"], 1)
        en.sheet(out, self.dir / "sheet.jpg", 6)
        self.assertGreater((self.dir / "sheet.jpg").stat().st_size, 1000)

    def test_picture_only_and_blur(self):
        out = self.dir / "still.mp4"
        en.render(self.edit(clips=[{"source": "red", "in": 0, "out": 1}, {"source": "main", "in": 0, "out": 1, "fit": "blur", "crop": [0, 0, .5, 1]}]), out, draft=True)
        self.assertAlmostEqual(en.probe(out)["length"], 2, delta=.08)

    def test_caption_text_cannot_inject_styles(self):
        self.assertNotIn("{\\b1}", en.subtitles(self.edit(titles=[{"text": "{\\b1}hi", "at": 0, "length": 1}])))

    def test_speed_moves_words_and_length(self):
        e = self.edit(clips=[{"source": "main", "in": .4, "out": 2.4, "speed": 2}, {"source": "main", "in": 2.95, "out": 4.95, "speed": .4}])
        self.assertEqual([round(c["length"], 2) for c in en.layout(e)], [1, 5])
        self.assertAlmostEqual(en.spoken(e)[1]["start"], .3, places=2)
        out = self.dir / "speed.mp4"
        en.render(e, out, draft=True)
        self.assertAlmostEqual(en.probe(out)["length"], 6, delta=.08)

    def test_short_silent_video(self):
        en.render(self.edit(clips=[{"source": "red", "in": 0, "out": 1}]), self.dir / "short.mp4")

    def test_every_look_effect_move_and_transition_renders(self):
        clips = [{"source": "main", "in": i * .5, "out": i * .5 + .5} for i in range(8)]
        for i, look in enumerate(("warm", "cinema", "faded", "mono", "night", "vivid")):
            clips[i]["look"] = look
        for i, x in enumerate(en.EFFECTS):
            clips[i]["effect"] = x
        for i, x in enumerate(en.MOVES):
            clips[i + 2]["move"] = x
        for i, x in enumerate(en.ENTERS):
            clips[i + 1]["enter"] = x
        out = self.dir / "all.mp4"
        r = en.render(self.edit(clips=clips), out)
        self.assertEqual(r["made_again"], 8)
        self.assertAlmostEqual(en.probe(out)["length"], 4, delta=.08)  # transitions never change the length

    def test_flash_look_and_reuse(self):
        out = self.dir / "flash.mp4"
        two = [{"source": "red", "in": 0, "out": 1}, {"source": "red", "in": 0, "out": 1}, {"source": "red", "in": 0, "out": 1}]
        en.render(self.edit(clips=two, look="none"), out)
        two[1] |= {"enter": "flash"}
        self.assertEqual(en.render(self.edit(clips=two, look="none"), out)["made_again"], 2)  # both sides of the cut, not the third clip
        self.assertGreater(min(self.pixel(out, 1.0, 50, 50)), 200)
        self.assertLess(self.pixel(out, 1.5, 50, 50)[1], 60)
        en.render(self.edit(clips=two, look="mono"), out)
        r, g, b = self.pixel(out, .5, 50, 50)
        self.assertLess(max(r, g, b) - min(r, g, b), 12)

    def test_caption_and_title_styles(self):
        for style in en.CAPTIONS:
            self.assertIn("Dialogue: 0", en.subtitles(self.edit(captions={"on": True, "style": style})))
        self.assertIn("HELLO", en.subtitles(self.edit(captions={"on": True, "style": "pop"})))
        en.render(self.edit(captions={"on": True, "style": "build"}, titles=[{"text": t, "at": i * .7, "length": .7, "style": t} for i, t in enumerate(en.TITLES)]), self.dir / "text.mp4", draft=True)

    def test_arabic_reads_right_to_left(self):
        words = [{"word": w, "start": i * .4, "end": i * .4 + .4} for i, w in enumerate(["هذا", "فيديو"])]
        (self.dir / "ar.json").write_text(json.dumps(words), encoding="utf-8")
        out = self.dir / "ar.mp4"
        en.render(self.edit(size=[320, 320], words={"red": "ar.json"}, clips=[{"source": "red", "in": 0, "out": 1}], captions={"on": True, "active": "#00FF00", "size": 40}), out)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", "0.2", "-i", str(out), "-frames:v", "1", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], capture_output=True).stdout
        green = [i // 3 % 320 for i in range(0, len(raw), 3) if raw[i + 1] > 170 and raw[i] < 110]
        self.assertGreater(sum(green) / len(green), 160)  # the first word sits on the right

    def test_music_by_name(self):
        out = self.dir / "named.mp4"
        en.render(self.edit(clips=[{"source": "red", "in": 0, "out": 1}], music={"file": "sunny", "volume": 1}), out)
        self.assertTrue(out.is_file())
        self.assertIn("sunny", en.check(self.edit(clips=[{"source": "red", "in": 0, "out": 1}], music={"file": "nope"}))[0][0])

    def test_every_asset_is_credited(self):
        text = (en.ASSETS / "CREDITS.md").read_text(encoding="utf-8")
        for f in [*(en.ASSETS / "music").iterdir(), *(en.ASSETS / "sounds").iterdir()]:
            self.assertIn(f"`{f.stem}`", text)

    def test_sounds_land_where_asked(self):
        out = self.dir / "sfx.mp4"
        en.render(self.edit(clips=[{"source": "red", "in": 0, "out": 3}], sounds=[{"sound": "hit", "at": 1.5}, {"sound": "music.wav", "at": 2.8, "volume": .01}]), out)
        self.assertAlmostEqual(float(en.re.search(r"silence_end: ([\d.]+)", en.ffmpeg("-i", out, "-af", "silencedetect=noise=-40dB:d=0.5", "-f", "null", "-"))[1]), 1.5, delta=.08)

    def test_names_that_do_not_exist_are_errors(self):
        bad = en.check(self.edit(clips=[{"source": "main", "in": 0, "out": 1, "look": "sepia", "move": "fly", "effect": "x", "enter": "y", "speed": 9}], sounds=[{"sound": "boing", "at": 0}], captions={"style": "z"}))[0]
        self.assertEqual(len(bad), 7, bad)

    def test_beats_and_montage(self):
        song = self.dir / "song.wav"
        for bpm in (90, 128):
            en.ffmpeg("-f", "lavfi", "-i", f"aevalsrc='0.6*sin(2*PI*70*t)*exp(-mod(t-0.3+9\\,{60 / bpm})*16)+0.02*sin(1500*t)':d=16", song)
            b = en.beats(song)
            self.assertAlmostEqual(b["bpm"], bpm, delta=1)
            off = [abs((t - .3 + 9 + 30 / bpm) % (60 / bpm) - 30 / bpm) for t in b["beats"][1:]]
            self.assertLess(max(off), .06)
        m = en.montage(song, [self.dir / "talk one.mp4", self.dir / "red.png"], self.dir / "m.json", [180, 320], 6, 2)
        e = en.load(self.dir / "m.json")
        self.assertEqual(en.check(e)[0], [])
        self.assertGreater(m["cuts"], 4)
        self.assertAlmostEqual(sum(c["length"] for c in en.layout(e)), 6, delta=.05)
        en.render(e, self.dir / "m.mp4", draft=True)


if __name__ == "__main__":
    unittest.main()
