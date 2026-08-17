"""Bake the cloud map's luminance into an alpha channel.

WHY
---
The POPULATION globe layers a cloud veil over the surface texture. The source
map is white cloud on a black sky, so something has to drop the sky. Two CSS
ways to do that both turned out to be compositing hazards:

  mix-blend-mode: screen   A blended layer composites against a BACKDROP, and
                           the backdrop it resolved against sat outside the
                           sphere's circular clip. The surface texture clipped
                           correctly; the clouds painted their full 400%-wide
                           rectangle as a haze around the ball. Only reproduced
                           on machines that promote the layer to the compositor,
                           which is why it never showed up locally.

  mask-mode: luminance     Removes the blend, but where mask-mode is
                           unsupported the mask falls back to alpha; a JPEG is
                           fully opaque, so the veil becomes a grey sheet over
                           the whole globe. That trades a bug on some machines
                           for a worse one on others.

Baking the transparency into the asset leaves ordinary alpha compositing, which
has no backdrop to escape and no feature to detect.

Run:  python backend/scripts/build_cloud_alpha.py
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "public" / "earth-clouds.jpg"
OUT = ROOT / "public" / "earth-clouds.png"

# The source's "black" sky is not black — JPEG ringing plus ambient light in
# the original leave it around luminance 80, which as raw alpha is a 31%-opaque
# grey wash over the globe. Everything at or below this clamps to transparent.
THRESHOLD = 105
# Slight lift on the surviving range so thin cloud does not vanish entirely.
GAMMA = 0.85
# The veil renders at 0.34 opacity and is soft; full resolution is bytes the
# page cannot show. The SURFACE texture is left alone — that one is legible.
SIZE = (1024, 512)


def main() -> None:
    src = Image.open(SRC).convert("L")
    lut = [
        0 if v <= THRESHOLD
        else round(((v - THRESHOLD) / (255 - THRESHOLD)) ** GAMMA * 255)
        for v in range(256)
    ]
    alpha = src.point(lut).resize(SIZE, Image.LANCZOS)

    # Greyscale+alpha, not RGBA: the colour is a constant white, so storing
    # three channels of it quadrupled the file for nothing (1.9MB vs 287KB).
    out = Image.new("LA", alpha.size)
    out.putdata([(255, a) for a in alpha.getdata()])
    out.save(OUT, optimize=True)

    data = [a for _, a in out.getdata()]
    clear = sum(1 for a in data if a == 0) / len(data)
    print(f"wrote {OUT.relative_to(ROOT)}")
    print(f"  {src.size[0]}x{src.size[1]} -> {out.size[0]}x{out.size[1]}, "
          f"{OUT.stat().st_size / 1024:.0f}KB (source {SRC.stat().st_size / 1024:.0f}KB)")
    print(f"  fully transparent: {clear * 100:.0f}%  (cloud-free sky)")


if __name__ == "__main__":
    main()
