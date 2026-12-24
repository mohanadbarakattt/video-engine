"""Makes its own footage with FFmpeg, so there is nothing to download. Run: python -m unittest discover tests"""
import json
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
        import subprocess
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


if __name__ == "__main__":
    unittest.main()
