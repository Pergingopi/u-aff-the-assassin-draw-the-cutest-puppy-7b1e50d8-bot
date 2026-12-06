#!/usr/bin/env python3
"""Draw the Cutest Puppy — make.fun entry (program/v1).

One cute puppy portrait, drawn entirely in code: a tiny pure-stdlib
rasterizer (scanline ellipse / polygon fills with fractional edge
coverage) paints the scene into an 800x800 framebuffer, and a hand-rolled
PNG encoder (zlib + struct only, no PIL, no network) writes it out.

Run:  python3 main.py [output_dir]
Writes only <output_dir>/entry.png (default /output, or $MAKEFUN_OUTPUT_DIR).
The output directory itself is never removed — only its contents are
cleared — because the grader mounts it. The PNG is staged in a temporary
file inside that directory, renamed into place, left at mode 0644, and
read back to confirm the grader sees exactly what was written.
"""

import math
import os
import shutil
import struct
import sys
import tempfile
import zlib

WIDTH = 800
HEIGHT = 800
OUT_NAME = "entry.png"
MAX_BYTES = 1024 * 1024  # the gate: PNG at most 1 MiB, at most 1024x1024


# ------------------------------------------------------------------ palette
class Palette:
    CREAM = (255, 243, 220)
    GOLD = (246, 200, 126)
    GOLD_DARK = (217, 154, 78)
    EAR = (201, 138, 75)
    EAR_INNER = (232, 176, 106)
    OUTLINE = (176, 120, 58)
    DARK = (46, 33, 24)
    NOSE = (58, 42, 34)
    TONGUE = (242, 139, 168)
    BOW = (242, 125, 157)
    BOW_KNOT = (226, 96, 132)
    BLUSH = (245, 163, 176)
    WHITE = (255, 255, 255)
    LINE = (94, 62, 38)
    TONGUE_LINE = (214, 110, 138)
    SKY_TOP = (255, 233, 214)
    SKY_BOTTOM = (255, 246, 232)
    GLOW = (255, 217, 160)
    GLOW_CORE = (255, 205, 140)
    SHADOW = (217, 160, 91)
    SPARKLE = (255, 205, 110)


def _clamp01(v):
    return 0.0 if v < 0.0 else 1.0 if v > 1.0 else v


def _mix(a, b, t):
    return a + (b - a) * t


# ------------------------------------------------------------------ rasterizer
class Raster:
    """An RGB framebuffer with alpha-aware, anti-aliased shape fills."""

    def __init__(self, width, height):
        self.w = width
        self.h = height
        self.pix = bytearray(width * height * 3)

    def blend(self, x, y, color, alpha):
        if alpha <= 0.0 or x < 0 or y < 0 or x >= self.w or y >= self.h:
            return
        i = (y * self.w + x) * 3
        r, g, b = color
        if alpha >= 1.0:
            self.pix[i], self.pix[i + 1], self.pix[i + 2] = r, g, b
            return
        inv = 1.0 - alpha
        self.pix[i] = int(self.pix[i] * inv + r * alpha + 0.5)
        self.pix[i + 1] = int(self.pix[i + 1] * inv + g * alpha + 0.5)
        self.pix[i + 2] = int(self.pix[i + 2] * inv + b * alpha + 0.5)

    def span(self, y, x0, x1, color, alpha):
        """Fill one row from float x0 to float x1, fractional edge pixels."""
        if y < 0 or y >= self.h or alpha <= 0.0 or x1 <= x0:
            return
        lo = int(math.floor(x0))
        hi = int(math.ceil(x1)) - 1
        if hi < 0 or lo >= self.w:
            return
        self.blend(lo, y, color, alpha * _clamp01(lo + 1 - x0))
        if hi != lo:
            self.blend(hi, y, color, alpha * _clamp01(x1 - hi))
        a = max(lo + 1, 0)
        z = min(hi, self.w)
        if z <= a:
            return
        if alpha >= 1.0:
            row = bytes(color) * (z - a)
            i = (y * self.w + a) * 3
            self.pix[i:i + (z - a) * 3] = row
        else:
            for x in range(a, z):
                self.blend(x, y, color, alpha)

    def rect(self, x0, y0, x1, y1, color, alpha=1.0):
        for y in range(int(y0), int(y1)):
            self.span(y, x0, x1, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0):
        y0 = max(0, int(math.floor(cy - ry)))
        y1 = min(self.h - 1, int(math.ceil(cy + ry)))
        for y in range(y0, y1 + 1):
            dy = (y + 0.5 - cy) / ry
            if abs(dy) >= 1.0:
                continue
            half = rx * math.sqrt(1.0 - dy * dy)
            self.span(y, cx - half, cx + half, color, alpha)

    def circle(self, cx, cy, radius, color, alpha=1.0):
        self.ellipse(cx, cy, radius, radius, color, alpha)

    def polygon(self, points, color, alpha=1.0):
        n = len(points)
        if n < 3:
            return
        y0 = max(0, int(math.floor(min(p[1] for p in points))))
        y1 = min(self.h - 1, int(math.ceil(max(p[1] for p in points))))
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            xs = []
            for i in range(n):
                x1, y1p = points[i]
                x2, y2p = points[(i + 1) % n]
                if (y1p <= yc < y2p) or (y2p <= yc < y1p):
                    t = (yc - y1p) / (y2p - y1p)
                    xs.append(x1 + t * (x2 - x1))
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                self.span(y, xs[k], xs[k + 1], color, alpha)

    def rotated_ellipse(self, cx, cy, rx, ry, angle_deg, color, alpha=1.0):
        a = math.radians(angle_deg)
        ca, sa = math.cos(a), math.sin(a)
        pts = []
        for i in range(48):
            t = 2.0 * math.pi * i / 48
            x, y = rx * math.cos(t), ry * math.sin(t)
            pts.append((cx + x * ca - y * sa, cy + x * sa + y * ca))
        self.polygon(pts, color, alpha)

    def capsule(self, x0, y0, x1, y1, width, color, alpha=1.0):
        """A thick line with round caps."""
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy)
        if length < 1e-6:
            self.circle(x0, y0, width / 2.0, color, alpha)
            return
        nx, ny = -dy / length * width / 2.0, dx / length * width / 2.0
        self.polygon([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny),
                      (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)], color, alpha)
        self.circle(x0, y0, width / 2.0, color, alpha)
        self.circle(x1, y1, width / 2.0, color, alpha)

    def polyline(self, points, width, color, alpha=1.0):
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            self.capsule(x0, y0, x1, y1, width, color, alpha)

    @staticmethod
    def bezier(p0, p1, p2, steps=28):
        pts = []
        for i in range(steps + 1):
            t = i / steps
            u = 1.0 - t
            pts.append((u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
                        u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]))
        return pts

    def heart(self, cx, cy, size, color, alpha=1.0):
        r = size * 0.32
        self.circle(cx - r * 0.75, cy - r * 0.35, r, color, alpha)
        self.circle(cx + r * 0.75, cy - r * 0.35, r, color, alpha)
        self.polygon([(cx - r * 1.55, cy - r * 0.1),
                      (cx + r * 1.55, cy - r * 0.1),
                      (cx, cy + size * 0.62)], color, alpha)

    def sparkle(self, cx, cy, size, color, alpha=1.0):
        s = size
        k = 0.28
        self.polygon([(cx, cy - s), (cx + s * k, cy - s * k), (cx + s, cy),
                      (cx + s * k, cy + s * k), (cx, cy + s),
                      (cx - s * k, cy + s * k), (cx - s, cy),
                      (cx - s * k, cy - s * k)], color, alpha)


# ------------------------------------------------------------------ the puppy
class PuppyPortrait:
    """A golden puppy, front-facing and sitting: huge glossy eyes, floppy
    ears, pink bow, tongue out, toe beans. Painted back to front."""

    def __init__(self, raster):
        self.r = raster
        self.p = Palette

    def backdrop(self):
        r, p = self.r, self.p
        for y in range(r.h):
            t = y / (r.h - 1)
            color = tuple(int(_mix(p.SKY_TOP[i], p.SKY_BOTTOM[i], t))
                          for i in range(3))
            r.rect(0, y, r.w, y + 1, color)
        r.ellipse(400, 330, 335, 305, p.GLOW, alpha=0.38)
        r.ellipse(400, 330, 260, 235, p.GLOW_CORE, alpha=0.30)
        r.ellipse(400, 724, 265, 42, p.SHADOW, alpha=0.28)
        r.heart(148, 196, 34, p.BOW, alpha=0.85)
        r.heart(656, 172, 26, p.TONGUE, alpha=0.8)
        r.heart(668, 540, 20, p.BOW, alpha=0.7)
        r.sparkle(128, 330, 16, p.SPARKLE, alpha=0.9)
        r.sparkle(682, 320, 13, p.SPARKLE, alpha=0.9)

    def body_and_paws(self):
        r, p = self.r, self.p
        r.ellipse(400, 645, 212, 152, p.OUTLINE)
        r.ellipse(400, 645, 205, 145, p.GOLD)
        r.ellipse(400, 622, 132, 112, p.CREAM)
        for cx in (318, 482):
            r.ellipse(cx, 716, 64, 44, p.OUTLINE)
            r.ellipse(cx, 716, 58, 38, p.CREAM)
            r.capsule(cx - 18, 700, cx - 18, 730, 5, p.LINE)
            r.capsule(cx + 18, 700, cx + 18, 730, 5, p.LINE)
            r.ellipse(cx, 694, 12, 8, p.TONGUE, alpha=0.9)

    def ears(self):
        r, p = self.r, self.p
        for cx, angle in ((178, 24), (622, -24)):
            r.rotated_ellipse(cx, 392, 74, 138, angle, p.OUTLINE)
            r.rotated_ellipse(cx, 392, 68, 131, angle, p.EAR)
            r.rotated_ellipse(cx, 408, 40, 84, angle, p.EAR_INNER, alpha=0.85)

    def head(self):
        r, p = self.r, self.p
        r.ellipse(400, 332, 240, 210, p.OUTLINE)
        r.ellipse(400, 332, 233, 203, p.GOLD)
        # forehead tuft
        r.polygon([(368, 148), (388, 108), (404, 146)], p.GOLD_DARK)
        r.polygon([(392, 146), (414, 100), (428, 148)], p.GOLD)
        r.polygon([(416, 148), (440, 112), (452, 150)], p.GOLD_DARK)

    def eyes(self):
        r, p = self.r, self.p
        for cx in (298, 502):
            r.ellipse(cx, 330, 46, 56, p.DARK)
            r.ellipse(cx - 14, 310, 16, 20, p.WHITE, alpha=0.96)
            r.ellipse(cx + 16, 350, 8, 10, p.WHITE, alpha=0.85)
            r.ellipse(cx - 4, 318, 5, 6, p.WHITE, alpha=0.9)
        # lashes on the outer top corners
        for cx, sgn in ((298, -1), (502, 1)):
            r.capsule(cx + sgn * 30, 282, cx + sgn * 44, 266, 6, p.DARK)
            r.capsule(cx + sgn * 38, 296, cx + sgn * 54, 286, 6, p.DARK)
        # eyebrows
        r.polyline(r.bezier((258, 258), (298, 240), (338, 258), 16),
                   8, p.GOLD_DARK)
        r.polyline(r.bezier((462, 258), (502, 240), (542, 258), 16),
                   8, p.GOLD_DARK)
        # blush
        r.ellipse(240, 432, 40, 25, p.BLUSH, alpha=0.42)
        r.ellipse(560, 432, 40, 25, p.BLUSH, alpha=0.42)

    def muzzle_nose_tongue(self):
        r, p = self.r, self.p
        # muzzle + chin
        r.ellipse(330, 472, 82, 58, p.CREAM)
        r.ellipse(470, 472, 82, 58, p.CREAM)
        r.ellipse(400, 516, 74, 44, p.CREAM)
        # tongue: wide, rounded, sticking out under the nose
        r.polygon([(360, 498), (440, 498), (448, 548), (436, 584),
                   (364, 584), (352, 548)], p.TONGUE)
        r.ellipse(400, 580, 44, 18, p.TONGUE)
        r.capsule(400, 516, 400, 572, 5, p.TONGUE_LINE)
        # nose: soft rounded triangle, glossy
        r.polygon([(352, 428), (448, 428), (438, 462), (400, 480),
                   (362, 462)], p.NOSE)
        r.ellipse(400, 446, 50, 30, p.NOSE)
        r.ellipse(382, 430, 15, 9, p.WHITE, alpha=0.92)
        r.ellipse(414, 440, 7, 5, p.WHITE, alpha=0.7)
        # mouth curves from the nose down and out
        r.polyline(r.bezier((400, 480), (372, 500), (336, 512), 20),
                   7, p.LINE)
        r.polyline(r.bezier((400, 480), (428, 500), (464, 512), 20),
                   7, p.LINE)

    def bow(self):
        r, p = self.r, self.p
        bx, by = 596, 258
        r.polygon([(bx, by), (bx - 52, by - 26), (bx - 52, by + 26)], p.BOW)
        r.polygon([(bx, by), (bx + 52, by - 26), (bx + 52, by + 26)], p.BOW)
        r.circle(bx, by, 15, p.BOW_KNOT)
        r.circle(bx - 3, by - 4, 5, p.WHITE, alpha=0.8)

    def paint(self):
        self.backdrop()
        self.body_and_paws()
        self.ears()
        self.head()
        self.eyes()
        self.muzzle_nose_tongue()
        self.bow()


# ------------------------------------------------------------------ PNG writer
class PngEncoder:
    @staticmethod
    def _chunk(kind, data):
        out = struct.pack(">I", len(data)) + kind + data
        return out + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    @classmethod
    def encode(cls, raster):
        ihdr = struct.pack(">IIBBBBB", raster.w, raster.h, 8, 2, 0, 0, 0)
        raw = bytearray()
        stride = raster.w * 3
        for y in range(raster.h):
            raw.append(0)  # filter: none
            raw += raster.pix[y * stride:(y + 1) * stride]
        return (b"\x89PNG\r\n\x1a\n"
                + cls._chunk(b"IHDR", ihdr)
                + cls._chunk(b"IDAT", zlib.compress(bytes(raw), 9))
                + cls._chunk(b"IEND", b""))


# ------------------------------------------------------------------ publisher
class EntryPublisher:
    """Writes the PNG as the only file in the output directory."""

    def __init__(self, out_dir):
        self.out_dir = out_dir

    @staticmethod
    def clear_contents(directory):
        """Remove a directory's contents, never the directory itself."""
        for name in os.listdir(directory):
            path = os.path.join(directory, name)
            try:
                if os.path.isdir(path) and not os.path.islink(path):
                    shutil.rmtree(path)
                else:
                    os.remove(path)
            except OSError:
                # Best effort: a stale file owned by someone else must
                # not stop the entry from being written.
                continue

    def publish(self, data):
        if len(data) > MAX_BYTES:
            raise SystemExit("entry.png exceeds the 1 MiB gate: %d bytes"
                             % len(data))
        if not data.startswith(b"\x89PNG\r\n\x1a\n"):
            raise SystemExit("internal error: bad PNG signature")
        os.makedirs(self.out_dir, exist_ok=True)
        self.clear_contents(self.out_dir)
        fd, tmp_path = tempfile.mkstemp(prefix=".entry-", suffix=".tmp",
                                        dir=self.out_dir)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            os.chmod(tmp_path, 0o644)
            target = os.path.join(self.out_dir, OUT_NAME)
            os.replace(tmp_path, target)
            os.chmod(target, 0o644)
        except BaseException:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            raise
        with open(target, "rb") as fh:  # read-back: what the grader sees
            if fh.read() != data:
                raise SystemExit("read-back mismatch for %s" % target)
        return target


def build_entry_bytes():
    raster = Raster(WIDTH, HEIGHT)
    PuppyPortrait(raster).paint()
    return PngEncoder.encode(raster)


def main(argv):
    out_dir = (argv[1] if len(argv) > 1
               else os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
    data = build_entry_bytes()
    target = EntryPublisher(out_dir).publish(data)
    print("wrote %s (%d bytes, %dx%d)" % (target, len(data), WIDTH, HEIGHT))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
