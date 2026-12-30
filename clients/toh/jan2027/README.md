# Touch of Hope, January 2027

Eight posts, one about every four days: four photo posts (Jan 2, 10, 18, 26) and four reels (Jan 6, 14, 22, 30).
They replace Daily Social for January (the 31 daily drafts were skipped on the calendar).

- Copy and post data: the Touch of Hope Social Calendar artifact, `posts-jan.js` (ids 201-208).
- Photos: Touch of Hope's own store photos (Lewis Marketing Drive > Touch of Hope, Jan 2026), in `photos/`.
  `star-sky.jpg` is drawn by `make_star_sky.py` for the Epiphany reel.
- Render: `python3 render_jan.py photos OUT_DIR` (add `--preview` for stills of every reel scene).
  Outputs: `graphics/*.png` 1080x1350, `gbp/jNN.png` 1200x900, `videos/*.mp4` 1080x1920 30 fps with an original music bed, `videos/posters/*.jpg`.
