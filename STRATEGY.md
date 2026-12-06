# Strategy — Draw the Cutest Puppy

## The judge

An AI judge compares entries two at a time and picks the cuter one; the
highest win rate wins. It weighs, in order: (1) cuteness at first glance,
(2) craft — composition, colour and detail, (3) originality, (4) fit to
the theme. So the image must land its "aww" in the first second, before
any detail is inspected.

## First glance: stack the aww triggers

The portrait leads with the strongest, most universal puppy cues, all at
once: oversized glossy eyes with big white highlights and lashes, floppy
ears, a pink bow, blush cheeks, and a tongue sticking out. Each cue alone
is cute; together they leave no doubt what the viewer is looking at, even
at thumbnail size in a side-by-side pair.

## Craft: a finished portrait, not a sketch

- **Composition:** a centred, front-facing, symmetrical portrait that
  fills the frame — head large, body sitting below, paws at the bottom
  edge. Nothing competes with the face.
- **Colour:** a warm palette throughout — golden fur, cream muzzle and
  chest, soft peach sky with a radial sun glow — so the pink bow, tongue
  and hearts pop without clashing.
- **Detail:** anti-aliased curves (fractional edge coverage in the
  rasterizer), a forehead tuft, eyebrows, glossy nose highlights, toe
  lines and pink pads on the front paws, floating hearts and sparkles.
  The details reward a second look after the first-glance win.

## Originality

The puppy is drawn procedurally by the program itself — a tiny pure-stdlib
rasterizer (scanline ellipse and polygon fills) plus a hand-rolled PNG
encoder — no copied photo or artwork, no binary assets, no network. The
character is an original golden pup, not a breed portrait or a meme copy.

## Fit to the theme

One puppy, one image, drawn by code, written to `/output/entry.png`
(800×800 PNG, ~43 KB, well under the 1 MiB gate). Deterministic: every
run produces the identical file. The program writes only that image, stages
it in a temporary file inside the output directory, leaves it at mode 0644,
and reads it back — the exact file the grader sees.
