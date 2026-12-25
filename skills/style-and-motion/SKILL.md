---
name: style-and-motion
description: Use to style a video, with colour looks, film or VHS effect, zooms, shakes, slow motion, transitions, caption style, title style and sound effects.
---

# Style and motion

Every choice is a word in `edit.json`; the full list is in `${CLAUDE_PLUGIN_ROOT}/EDIT-FILE.md`. If that path did not fill in, look in the root of this repo. `assets/gallery.webp` shows each one.

1. **Cut first, style last.** A weak cut with effects is still a weak cut.
2. **Choose one style for the whole video** and write it down in a line, such as "warm, slow push-ins, plain cuts, box captions". Suggested starts:

| Video | Look | Motion | Enter | Captions |
|---|---|---|---|---|
| Talking, teaching | none or `warm` | `punch` on the key line | plain cuts | `active` or `box` |
| Story, travel | `cinema` | `push-in` on stills | `dip` between places | `clean` |
| Product | `vivid` | `push-in` | `zoom`, once | `box` |
| Gaming, comedy | none | `shake` on the hit | `glitch` or `whip` | `pop` |
| Memory, retro | `faded` with `film` or `vhs` | `pull-out` | `flash` | `build` |

3. **Give each effect a reason.** `punch` marks an important line, `shake` a real impact, `flash` a memory or a drop, `whip` a change of place. No reason means a plain cut.
4. **Slow down the moment people came for:** `"speed": 0.5` on that part only. Under 0.5 looks jerky unless it was filmed at 60 frames a second or more. Never slow speech.
5. **Sounds:** `whoosh` just before a whip, `pop` with a title, `hit` on a drop, `riser` 1.6 seconds before it. Real things have their own sound: `page`, `door`, `pour`, `scissors` and about 40 more in `assets/sounds`. Keep volume near 0.3 and use fewer than you want to.
6. **Music:** `"music": {"file": "sunny", "volume": 0.2}`. The names and moods are in `assets/CREDITS.md`. None under a sad or serious line.
7. **Check:** render a draft, then `python engine.py sheet draft.mp4 -o sheet.jpg`. Look at skin colour, readable text and dark corners. Tell the person you can judge stills but not how the movement feels.

Strobing can trigger seizures: never more than three flashes in any second.
To make a new look, add a function in `assets/make.py` and run it, or point `"look"` at any `.cube` file the person has the right to use.
