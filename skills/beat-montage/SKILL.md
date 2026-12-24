---
name: beat-montage
description: Use to cut photos or clips to music, for a montage, recap, travel edit, product reel or hype video.
---

# Cut to the beat

1. Get the shots and a song the person may use. Apps can mute or remove a video with music that is not licensed, so say so if you cannot tell.
2. Look at the shots first (`python engine.py sheet clip.mp4 -o sheet.jpg`) and put them in an order that tells something: place, people, detail, best moment, end.
3. `python engine.py montage song.mp3 a.mp4 b.jpg c.mp4 --length 20 -o edit.json`. It finds the tempo and cuts every two beats. `--every 1` is frantic, `--every 4` is calm. Add `--wide` for YouTube.
4. Improve what it made. It takes shots in turn from the start of each file, so move `in` to the best second and keep `out - in` the same, or the cuts leave the beat.
5. Let one shot run for four or eight beats before the loudest moment. Put the best shot on that moment.
6. Titles can start on a beat too: `python engine.py beats song.mp3` prints the times.
7. Choose a look with `style-and-motion`, render a draft and check it with `review-cut`.

The tempo finder follows a steady beat. It can be wrong on live recordings, songs that change speed and music without drums, and it does not know where the drop is. Ask the person to listen, and to tell you the second of the drop.
