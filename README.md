# Video Engine

A video is one JSON file. An AI edits the file, and the engine makes the video on your own computer.

It removes pauses, cuts between words, cuts photos and clips to a beat, adds captions, titles, colour looks, transitions, sound effects, b-roll and music, and only makes the parts that changed again. One Python file, no account, no upload.

![Every look, effect and transition](assets/gallery.webp)

## Use it with Claude Code

```
/plugin marketplace add mohanadbarakattt/ai-kits
/plugin install video-engine@ai-kits
```

Then say: *"Edit talk.mp4 into a 40 second reel"* or *"Cut these photos to song.mp3."*

## Use it with any other AI

Clone the repo and point the AI at `AGENTS.md`.

## Use it yourself

You need Python 3.10+ and [FFmpeg](https://ffmpeg.org). Captions also need `pip install faster-whisper`, which downloads a speech model the first time.

```
python engine.py words  talk.mp4 -o words.json
python engine.py rough  talk.mp4 --words words.json -o edit.json
python engine.py check  edit.json
python engine.py render edit.json -o out.mp4
```

Without the speech model, `python engine.py rough talk.mp4 -o edit.json` cuts on silence instead.

To cut photos and clips to a song: `python engine.py montage song.mp3 a.jpg b.mp4 c.jpg -o edit.json`, then render.

## What is inside

| Skill | Job |
|---|---|
| `edit-video` | The whole job, from recording to finished file |
| `find-moments` | Picks the best parts of a long recording |
| `captions-and-hooks` | Openings, on-screen titles, captions and post text |
| `video-formats` | Picks a structure: list, myth and fact, how to, story and more |
| `style-and-motion` | Colour, effects, zooms, transitions, caption styles and sounds |
| `beat-montage` | Cuts photos and clips to the beat of a song |
| `ai-shots` | Writes prompts for AI video tools that turn a photo into a shot |
| `make-ad` | Short ads from real product facts |
| `fill-the-phone` | Frames a wide recording for a tall video |
| `gaming-video` | Turns a session or stream into a story |
| `lesson-video` | Tutorials and walkthroughs people can follow |
| `review-cut` | Checks a draft before you post it |

`assets/` holds 6 looks, 14 music tracks and 54 sounds. All are free to use, also in videos you sell: see [CREDITS.md](assets/CREDITS.md).

The file format is in [EDIT-FILE.md](EDIT-FILE.md).

## Limits

- No screen recording, green screen or captions behind a person.
- The beat finder needs a steady beat. It can be wrong on live music and songs without drums.
- An AI sees stills and words, not movement or music. Watch the result before you post it.
- Tested on Windows with FFmpeg 9. It should run on macOS and Linux, but that is not tested yet.

The idea to cover formats, beat edits and local effects came from *200+ Claude Video Codes* by Maverick AI (@MavGPT). The code, skills, looks and music here are our own. Most sounds are CC0 recordings by the people in the credits.

MIT licence. FFmpeg and faster-whisper have their own licences.


Like this? Tip $5 in crypto: https://nowpayments.io/payment/?iid=5335075414
