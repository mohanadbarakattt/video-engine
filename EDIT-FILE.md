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
| `music` | Loops to fit, gets quieter under speech and fades out at the end |

Sound is evened out to -14 LUFS. Rendered parts are kept in a `.engine` folder beside the edit file, which you can delete at any time.
