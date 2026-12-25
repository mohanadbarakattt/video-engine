---
name: fill-the-phone
description: Use when a wide recording, such as a stream, a podcast, a lesson or a screen, has to become a tall video without looking like a thin strip.
---

# Fill the phone screen

A wide recording left as a strip between blurred bars looks tiny. It is one of the first things viewers complain about.

1. Look before you frame: `python engine.py sheet talk.mp4 -o sheet.jpg`. Note where the face, hands, product and on-screen text are, and when the layout changes.
2. For a tall video from a 16:9 recording, a crop with full height is about 0.32 wide: `"crop": [0.34, 0, 0.32, 1]`. Move the first number until the person sits in the middle.
3. Give each clip its own crop. Choose what that sentence is about:

| Moment | Frame |
|---|---|
| Someone talks | Head and shoulders, eyes about a third from the top |
| Something is shown | The thing, large. The voice carries the person |
| A reaction | The face, closer than before |
| Nothing can be left out | The whole picture with `"fit": "blur"` on that clip only |

4. Split a clip where the recording changes its own layout, and frame both sides. This is where framing usually misses.
5. A change of crop also hides a jump cut. Make the change clear, at least a fifth closer or wider, or it looks like a mistake.
6. Keep captions off the mouth and out of the bottom fifth, where apps put their buttons. Adjust `"place"`.
7. Render a draft and look at a still near the start and the end of every clip. If a face, product or word is cut off, make the area bigger.

A crop enlarges what is there. If the area is under about 600 pixels wide in the original, it will look soft, so say so.
