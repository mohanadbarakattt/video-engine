---
name: captions-and-hooks
description: Use to write the opening line, on-screen title, captions, post title or description for a video.
---

# Captions and hooks

## Opening
- The first words should be the most interesting true thing in the video. Cut greetings, "so today" and channel intros.
- On-screen title: 6 words or fewer. Name the thing that happens. Raise a question the video answers.
- Never promise something the video does not show.
- Write three versions that differ in idea, not in wording. Pick one and say why.

## Captions
- Read every word against what was said. Fix names, numbers and brand names in `words.json`; keep the times.
- 3 to 5 words at a time for tall videos, up to 7 for wide ones: `"captions": {"on": true, "words": 4}`.
- Pick one style and keep it: `active`, `pop`, `box`, `clean` or `build`.
- Keep them off faces and out of the bottom fifth of a tall video, where the app puts its buttons. `"place": 0.72` means 72% of the way down.
- Arabic works. Use a font that has Arabic letters and check a still, because one wrong font shows empty boxes.

## Post text
- Title: the words someone would search for first, then the tension.
- Description: one plain sentence, then one question worth answering.
- Credit the person in the clip by name.
