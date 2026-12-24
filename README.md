# Video Engine

A video is one JSON file. An AI edits the file, and the engine makes the video on your own computer.

It removes pauses, cuts between words, adds word-by-word captions, titles, b-roll and music, and only makes the parts that changed again. One Python file, no account, no upload.

## Use it with Claude Code

```
/plugin marketplace add mohanadbarakattt/ai-kits
/plugin install video-engine@ai-kits
```

Then say: *"Edit talk.mp4 into a 40 second reel."*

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

## What is inside

| Skill | Job |
|---|---|
| `edit-video` | The whole job, from recording to finished file |
| `find-moments` | Picks the best parts of a long recording |
| `captions-and-hooks` | Openings, on-screen titles, captions and post text |
| `make-ad` | Short ads from real product facts |
| `review-cut` | Checks a draft before you post it |

The file format is in [EDIT-FILE.md](EDIT-FILE.md).

## Limits

- No screen recording, colour grading, transitions or green screen.
- An AI sees stills and words, not movement or music. Watch the result before you post it.
- Tested on Windows with FFmpeg 9. It should run on macOS and Linux, but that is not tested yet.

MIT licence. FFmpeg and faster-whisper have their own licences.
