---
name: edit-video
description: Use when someone gives you a recording and wants a finished video, such as a short, a reel, a YouTube video, a clip or a tutorial. Runs the whole job from listening to the final file.
---

# Edit a video

The engine is `${CLAUDE_PLUGIN_ROOT}/engine.py`. If that path did not fill in, use `engine.py` in the root of this repo. The video is described by one file, `edit.json`; the format is in `${CLAUDE_PLUGIN_ROOT}/EDIT-FILE.md`. Never change the original recording.

1. **Ask only what you cannot work out:** where it will be posted, and what the viewer should do or feel. Assume a tall video under 60 seconds if they say "short" or "reel".
2. **Listen.** `python engine.py words talk.mp4 -o words.json`. Add `--language ar` (or another code) if you know it. If the package is missing, ask before installing it.
3. **Read all the words** before you cut. Write one sentence saying what this video is about. Everything that does not serve that sentence can go.
4. **First cut.** `python engine.py rough talk.mp4 --words words.json -o edit.json` removes pauses and "um". Add `--wide` for YouTube.
5. **Now edit for real.** Change the clips in `edit.json`: pick the parts, change their order, open on the strongest line. Use the `find-moments` skill for long recordings.
6. **Check.** `python engine.py check edit.json`. Fix every ERROR. Fix each LOOK line or be able to say why it stays.
7. **Draft.** `python engine.py render edit.json -o draft.mp4 --draft`, then `python engine.py sheet draft.mp4 -o sheet.jpg` and look at the image.
8. **Style**, if it helps, with the `style-and-motion` skill. For music-led videos start from `beat-montage`, and for a video with no structure yet from `video-formats`. Use `gaming-video` for games and streams, `lesson-video` for tutorials, and `fill-the-phone` when a wide recording becomes a tall video.
9. **Review** with the `review-cut` skill. Fix, then render again. Only changed parts are made again, so this is quick. Stop after three rounds.
10. **Final.** Render without `--draft`. Tell the person the length, what you cut, and anything you could not judge, such as how the music feels.

## Rules
- Cut in the gaps between words, never inside one.
- Keep reactions: a laugh or a pause after a joke is part of the joke.
- Never cut so that someone seems to say something they did not mean.
- Use only footage, music and fonts the person has the right to use.
