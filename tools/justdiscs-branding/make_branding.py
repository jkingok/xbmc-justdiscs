#!/usr/bin/env python3
"""Render the JustDiscs artwork (app icons, launch/splash screens, logos).

Usage: make_branding.py <source root> [--font InterDisplay-Bold.otf]
Needs Pillow and NumPy. The wordmark uses Inter Display Bold (SIL OFL).
"""
import argparse
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

BG_TOP = (20, 11, 31)
BG_BOTTOM = (46, 18, 66)
SHEEN = [(245, 166, 35), (224, 69, 123), (123, 75, 255), (62, 198, 224),
         (245, 166, 35)]
WHITE = (244, 240, 250)
TAGLINE = (200, 186, 220)


def background(w, h):
    t = np.linspace(0, 1, h)[:, None, None]
    top, bottom = np.array(BG_TOP), np.array(BG_BOTTOM)
    rows = (top * (1 - t) + bottom * t).repeat(w, axis=1)
    # soft glow behind the disc position (centre)
    yy, xx = np.mgrid[0:h, 0:w]
    d = np.hypot((xx - w / 2) / (0.6 * w), (yy - h / 2) / (0.9 * h))
    glow = np.clip(1 - d, 0, 1)[..., None] ** 2 * np.array([60, 25, 70])
    return Image.fromarray(np.clip(rows + glow, 0, 255).astype(np.uint8), "RGB")


def disc(size, mono=False):
    """A shiny disc with grooves and a centre hole, as RGBA."""
    s = size * 4  # supersample
    yy, xx = np.mgrid[0:s, 0:s] - (s - 1) / 2
    r = np.hypot(xx, yy) / (s / 2)
    ang = (np.arctan2(yy, xx) / (2 * np.pi) + 0.5) * 2 % 1  # two sheen cycles
    stops = np.array(SHEEN, float)
    pos = ang * (len(stops) - 1)
    i = np.floor(pos).astype(int)
    f = (pos - i)[..., None]
    rgb = stops[i] * (1 - f) + stops[np.minimum(i + 1, len(stops) - 1)] * f
    grooves = 0.92 + 0.08 * np.cos(r * 140)
    rgb = rgb * grooves[..., None]
    alpha = np.zeros(r.shape)
    alpha[(r <= 1.0) & (r >= 0.36)] = 255           # data area
    hub = (r < 0.36) & (r >= 0.13)
    alpha[hub] = 120                                 # clear hub ring
    rgb[hub] = (235, 230, 245)
    rim = (r <= 1.0) & (r > 0.97)
    rgb[rim] = rgb[rim] * 0.7 + 255 * 0.3
    if mono:
        rgb[:] = 255
        alpha[hub] = 90
    img = Image.fromarray(np.dstack([np.clip(rgb, 0, 255), alpha]).astype(np.uint8), "RGBA")
    return img.resize((size, size), Image.LANCZOS)


def disc_highlight(size):
    """A soft specular sweep, for the front layer of the tvOS parallax icon."""
    s = size
    yy, xx = np.mgrid[0:s, 0:s] - (s - 1) / 2
    r = np.hypot(xx, yy) / (s / 2)
    band = np.exp(-(((xx + yy) / (s * 0.12)) ** 2))
    a = np.where((r <= 1.0) & (r >= 0.36), band * 110, 0)
    rgba = np.dstack([np.full_like(a, 255)] * 3 + [a]).astype(np.uint8)
    return Image.fromarray(rgba, "RGBA").filter(ImageFilter.GaussianBlur(s / 80))


def paste_center(canvas, img, cx, cy):
    canvas.alpha_composite(img, (int(cx - img.width / 2), int(cy - img.height / 2)))


def text(canvas, xy, s, font, fill, anchor="lm"):
    ImageDraw.Draw(canvas).text(xy, s, font=font, fill=fill, anchor=anchor)


def lockup(w, h, font_path, disc_frac=0.42, tagline=None):
    """Background + disc + wordmark, centred."""
    img = background(w, h).convert("RGBA")
    d = int(h * disc_frac)
    big = ImageFont.truetype(font_path, int(d * 0.42))
    tw = big.getlength("JustDiscs")
    gap = d * 0.18
    x0 = (w - (d + gap + tw)) / 2
    cy = h / 2 - (h * 0.04 if tagline else 0)
    paste_center(img, disc(d), x0 + d / 2, cy)
    text(img, (x0 + d + gap, cy), "JustDiscs", big, WHITE)
    if tagline:
        small = ImageFont.truetype(font_path, int(d * 0.12))
        text(img, (w / 2, cy + d * 0.75), tagline, small, TAGLINE, "mm")
    return img


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("root")
    ap.add_argument("--font", default="/usr/share/fonts/opentype/inter/InterDisplay-Bold.otf")
    a = ap.parse_args()
    R = a.root
    def p(*parts):
        return os.path.join(R, *parts)
    tv = p("xbmc/platform/darwin/tvos/Assets.xcassets")
    tagline = "Play your discs, menus and all."

    # Launch image and splash
    launch = lockup(1920, 1080, a.font, tagline=tagline)
    launch.convert("RGB").save(p("media/applaunch_screen.png"))
    launch.convert("RGB").save(os.path.join(tv, "LaunchImage.launchimage/applaunch_screen.png"))
    launch.convert("RGB").save(p("media/splash.jpg"), quality=90)

    # tvOS layered icons: back = background, middle = disc, front = highlight
    def stack(w, h, folder, names):
        d = int(h * 0.78)
        layers = {
            names[0]: Image.new("RGBA", (w, h)),
            names[-1]: background(w, h),
        }
        mid = Image.new("RGBA", (w, h)); paste_center(mid, disc(d), w / 2, h / 2)
        hi = Image.new("RGBA", (w, h)); paste_center(hi, disc_highlight(d), w / 2, h / 2)
        layers[names[0]] = hi
        layers[names[len(names) // 2]] = mid
        for n in names:
            img = layers.get(n, Image.new("RGBA", (w, h)))
            img.save(os.path.join(tv, "Assets.brandassets", folder,
                                  n + ".imagestacklayer/Content.imageset/image@2x.png"))
    stack(800, 480, "icon.imagestack", ["Layer1", "Layer2", "Layer3", "Layer4", "Layer5"])
    stack(1280, 768, "icon_appstore.imagestack",
          ["Front", "UpperMiddle", "Middle", "LowerMiddle", "Back"])

    lockup(2320, 720, a.font, disc_frac=0.5, tagline=tagline).convert("RGB").save(
        os.path.join(tv, "Assets.brandassets/topshelf_wide.imageset/image.png"))

    # Logos used by the skin (vendor_icon is tinted by the skin, so it is white)
    logo = Image.new("RGBA", (465, 128))
    paste_center(logo, disc(112), 64, 64)
    text(logo, (136, 64), "JustDiscs", ImageFont.truetype(a.font, 62), WHITE)
    logo.save(p("media/vendor_logo.png"))
    disc(128, mono=True).convert("LA").save(p("media/vendor_icon.png"))

    # Desktop icons and banner
    for n in (16, 32, 48, 80, 120, 256):
        sq = background(n, n).convert("RGBA")
        paste_center(sq, disc(int(n * 0.86)), n / 2, n / 2)
        sq.convert("RGB").save(p(f"media/icon{n}x{n}.png"))
        if n == 256:
            sq.convert("RGB").save(p("addons/skin.estuary/resources/icon.png"))
    lockup(320, 180, a.font).convert("RGB").save(p("media/banner.png"))
    # Android: legacy icons, and layers of 108 dp (at 4 px per dp) with the middle 72 dp safe
    android = p("tools/android/packaging")
    icons = {"media/mipmap-ldpi/ic_launcher": 36, "media/mipmap-mdpi/ic_launcher": 48,
             "media/mipmap-hdpi/ic_launcher": 72, "media/mipmap-xhdpi/ic_launcher": 96,
             "media/mipmap-xxhdpi/ic_launcher": 144, "media/mipmap-xxxhdpi/ic_launcher": 192,
             "media/playstore": 512, "xbmc/res/drawable/ic_recommendation_80dp": 80}
    for name, n in icons.items():
        sq = background(n, n).convert("RGBA")
        paste_center(sq, disc(int(n * 0.86)), n / 2, n / 2)
        sq.save(os.path.join(android, name + ".png"))
    for name, mono in (("ic_launcher_foreground", False), ("ic_monochrome_foreground", True)):
        layer = Image.new("RGBA", (432, 432))
        paste_center(layer, disc(240, mono), 216, 216)
        layer.save(os.path.join(android, "xbmc/res/drawable-xxxhdpi", name + ".png"))
    disc(36, mono=True).save(os.path.join(android, "xbmc/res/drawable/notif_icon.png"))
    lockup(320, 180, a.font).convert("RGB").save(
        os.path.join(android, "media/mipmap-xhdpi/banner.png"))
    background(1280, 720).save(p("addons/skin.estuary/resources/fanart.jpg"), quality=90)


if __name__ == "__main__":
    main()
