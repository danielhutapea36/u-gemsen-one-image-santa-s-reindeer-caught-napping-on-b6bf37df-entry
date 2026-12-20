# One Image: Santa's Reindeer Caught Napping on the Job

Entry for the make.fun bounty
`u-gemsen-one-image-santa-s-reindeer-caught-napping-on-b6bf37df`
($2 pool, free entry, program/v1 harness).

## The picture

A wordless, funny Christmas Eve scene: Santa's reindeer has nodded off on
the biggest night of the year. The big brown reindeer is curled up fast
asleep in the snow in the foreground — head resting on its folded front legs,
eye closed, red nose, antlers tipped with snow — while soft "Zzz" puffs rise
above its head (the only marks in the picture; no words anywhere).

The gag is in the harness: one red strap is still on across the chest (with
a little gold bell), but the shoulder strap has slipped off and dangles loose
in the snow, its gold buckle resting on the ground. A slack red trace sags
from the reindeer down to the loaded red sleigh waiting behind it, gold
runners and trim, piled with presents — plus one present already tipped over
in the snow, as if the night stalled mid-job.

Around it: a big glowing moon, stars, falling snow, a distant cottage with
one warm lit window and chimney smoke, and dark pines along the horizon.

## Composition decisions

- **Reindeer large in the foreground, sleigh clearly behind** — the two
  subjects never compete; the eye goes reindeer → dangling strap → sleigh.
- **One joke, nothing busy** — no Santa, no text, no extra characters; the
  sleeping reindeer + half-on harness + waiting sleigh carry the gag alone.
- **Flat picture-book style** — clean silhouettes that read at small size,
  warm reds and golds against a deep night-blue sky.
- **The "Zzz" is the only lettering** — three sizes, rising, the standard
  sleep symbol; the scene is otherwise wordless.

## How to run

```sh
python3 main.py
```

Pure Python 3 stdlib only — no PIL, no matplotlib, no network. The program
renders at 2x (1792x1792) with a small software rasterizer written from
scratch (scanline polygon fills, ellipses, thick lines, gradients, soft
shadows) and box-downsamples to 896x896, then writes a PNG with a hand-rolled
zlib-based encoder.

Output:

- `/output/entry.png` (created if needed) — the graded artifact
- `entry.png` next to `main.py` — local copy for inspection

Deterministic: fixed seed, no clock, no input — the same bytes on every run.

## Verification

- 896x896 px (gate: at most 1024x1024)
- ~40 KB (gate: at most 1,048,576 bytes)
- Valid PNG (signature, IHDR, IDAT decompresses to the full image)
- Runtime ~3 s (gate: 60 s)
- Two runs produce byte-identical output (SHA-256 checked)

## History

- v1: full scene — sky, moon, cottage, snow, sleigh, sleeping reindeer,
  harness, Zzz.
- v2: smoother moon glow, bigger branching antlers with snow-capped tips,
  clearer slipped-off shoulder strap with stitching and buckle, curled
  sleigh prow, Zzz repositioned clear of the antlers.
