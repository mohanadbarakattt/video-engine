# The edit file

One JSON file holds the whole video. Times are seconds in the original recording for `in` and `out`, and seconds in the finished video for `at`. File names are relative to the edit file.

```json
{
  "size": [1080, 1920],
  "fps": 30,
  "fit": "crop",
  "sources": { "talk": "talk.mp4", "cup": "cup.jpg" },
  "words": { "talk": "words.json" },
  "clips": [
    { "source": "talk", "in": 12.4, "out": 18.9 },
    { "source": "talk", "in": 31.0, "out": 40.2, "crop": [0.3, 0, 0.32, 1], "volume": 1 }
  ],
  "broll": [{ "source": "cup", "at": 7, "length": 2.5 }],
  "titles": [{ "text": "The mug that stays hot", "at": 0, "length": 2.5 }],
  "captions": { "on": true, "words": 4, "color": "#FFFFFF", "active": "#FFD84D", "place": 0.72, "font": "Arial" },
  "music": { "file": "song.mp3", "volume": 0.25 }
}
```

| Part | What it does |
|---|---|
| `clips` | The main track, played in this order. Only `source`, `in` and `out` are needed |
| `crop` | `[x, y, width, height]` of the picture to use, each from 0 to 1. Use it to follow a face |
| `fit` | `crop` fills the frame. `blur` shows the whole picture on a blurred copy of itself. Works for the whole video or one clip |
| `words` | Timed words for a source, made by `engine.py words`. Needed for captions |
| `broll` | Pictures or footage over the main track. The main sound keeps playing |
| `music` | Your file, or a track from `assets/music` by name, such as `sunny`. Loops to fit, gets quieter under speech and fades out at the end |

## Style

Everything here is optional. `assets/gallery.webp` shows each look, effect and transition.

```json
{
  "look": "cinema",
  "clips": [
    { "source": "talk", "in": 12.4, "out": 18.9, "move": "push-in" },
    { "source": "talk", "in": 31.0, "out": 33.0, "speed": 0.5, "enter": "flash", "effect": "film", "look": "faded" }
  ],
  "titles": [{ "text": "Day one", "at": 0, "length": 2, "style": "big" }],
  "captions": { "on": true, "style": "box" },
  "sounds": [{ "sound": "whoosh", "at": 6.4, "volume": 0.3 }]
}
```

| Key | Where | Values |
|---|---|---|
| `look` | whole video, or one clip | `warm` `cinema` `faded` `mono` `night` `vivid`, or your own `.cube` file. `none` turns it off for a clip |
| `effect` | clip | `film` (grain, dark corners) `vhs` `split` (red and blue apart) `tiny` (toy town: sharp in the middle, soft above and below) |
| `move` | clip | `push-in` `pull-out` `punch` (closer for the whole clip) `shake` |
| `speed` | clip | 0.25 to 4. Sound keeps its pitch, and captions and `at` times follow the new length |
| `enter` | clip | How it arrives from the clip before: `dip` (through black) `flash` `zoom` `whip` `glitch`. The length does not change |
| `style` | captions | `active` (spoken word coloured) `pop` (one big word) `box` `clean` (small, lower case) `build` (words arrive one by one) |
| `style` | a title | `plain` (top) `big` (middle) `box` (top) `lower` (bottom left, for names) |
| `sounds` | whole video | `whoosh` `pop` `click` `hit` `riser` `shutter` `ding`, any other name in `assets/sounds`, or your own file |

Looks and effects apply to the main clips, not to `broll`. Everything in `assets` is free to use, also in videos you sell: see [assets/CREDITS.md](assets/CREDITS.md).

Sound is evened out to -14 LUFS (videos of 3 seconds or more). Rendered parts are kept in a `.engine` folder beside the edit file, which you can delete at any time.
