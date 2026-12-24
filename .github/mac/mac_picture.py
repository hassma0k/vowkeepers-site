#!/usr/bin/env python3
"""Is the ground in a picture of the game really there? A Mac once drew no ground: the lower half of the sky showed through, a smooth grey-blue.
  python3 mac_picture.py <picture.jpg> ...      prints one line for each, exit code 1 = a picture without ground
Looks at the lower part of the 3D picture beside the hero. Real ground (sand, grass, wood floor, the green hollow) is never a smooth grey-blue:
  bare = share of ground points that are grey-blue (blue at least as strong as red and green, and little colour)."""
import os, struct, subprocess, sys, tempfile


def pixels(path):
    """-> width, height, function(x, y) -> (r, g, b). With Pillow if it is there, else with the picture tool of macOS."""
    try:
        from PIL import Image
        im = Image.open(path).convert("RGB")
        return im.width, im.height, lambda x, y: im.getpixel((x, y))
    except ImportError:
        pass
    tmp = tempfile.mktemp(suffix=".bmp")
    subprocess.run(["sips", "-s", "format", "bmp", path, "--out", tmp], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    d = open(tmp, "rb").read()
    os.remove(tmp)
    off, w, h, bits = struct.unpack_from("<I", d, 10)[0], *struct.unpack_from("<ii", d, 18), struct.unpack_from("<H", d, 28)[0]
    n, row, up = bits // 8, (w * bits + 31) // 32 * 4, h > 0
    h = abs(h)

    def at(x, y):
        p = off + (h - 1 - y if up else y) * row + x * n
        return d[p + 2], d[p + 1], d[p]
    return w, h, at


def bare_share(path):
    w, h, at = pixels(path)
    hit = n = 0
    for yi in range(24):
        for xi in range(40):
            x, y = 0.02 + 0.96 * xi / 39, 0.40 + 0.40 * yi / 23
            if 0.28 < x < 0.72 and y > 0.55 or 0.40 < x < 0.60:      # hero, tip box
                continue
            r, g, b = at(int(x * w), int(y * h))
            n += 1
            hit += b >= r and b >= g and 45 <= b <= 150 and b - min(r, g) <= 40 and abs(r - g) <= 14
    return hit / n


LIMIT = 0.35

if __name__ == "__main__":
    bad = 0
    for p in sys.argv[1:]:
        s = bare_share(p)
        bad += s > LIMIT
        print("%-8s bare %.2f  %s" % ("NO GROUND" if s > LIMIT else "ground", s, p))
    sys.exit(1 if bad else 0)
