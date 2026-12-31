#!/usr/bin/env python3
"""Draw the help screen's remotes, number badge and icon into skin.estuary.

Usage: make_remotes.py <source root> [--font InterDisplay-Bold.otf]
Needs Pillow. The numbers match the ones in the skin's Custom_1111_Help.xml.
"""
import argparse
import os

from PIL import Image, ImageDraw, ImageFont

S = 4  # supersampling
W, H = 300, 860
AMBER = (245, 166, 35, 255)
DARK = (28, 20, 38, 255)


class Remote:
    def __init__(self, font, body, edge, button, glyph):
        self.image = Image.new("RGBA", (W * S, H * S))
        self.draw = ImageDraw.Draw(self.image)
        self.font, self.button, self.glyph = font, button, glyph
        self.draw.rounded_rectangle([S * 25, S * 5, S * (W - 25), S * (H - 5)],
                                    radius=70 * S, fill=body, outline=edge, width=3 * S)

    def circle(self, x, y, r, fill=None, outline=None):
        self.draw.ellipse([S * (x - r), S * (y - r), S * (x + r), S * (y + r)],
                          fill=fill or self.button, outline=outline, width=3 * S)

    def pill(self, x0, y0, x1, y1):
        self.draw.rounded_rectangle([S * x0, S * y0, S * x1, S * y1],
                                    radius=S * min(x1 - x0, y1 - y0) / 2, fill=self.button)

    def lines(self, *segments, width=5):
        for points in segments:
            points = [(S * x, S * y) for x, y in points]
            self.draw.line(points, fill=self.glyph, width=width * S, joint="curve")
            for x, y in points:
                r = width * S / 2
                self.draw.ellipse([x - r, y - r, x + r, y + r], fill=self.glyph)

    def badge(self, x, y, number):
        self.circle(x, y, 23, AMBER, DARK)
        self.draw.text((S * x, S * y), str(number), font=self.font, fill=DARK, anchor="mm")

    def back(self, x, y):
        self.lines([(x + 7, y - 14), (x - 8, y), (x + 7, y + 14)])

    def power(self, x, y, r):
        self.draw.arc([S * (x - r), S * (y - r), S * (x + r), S * (y + r)], -50, 230,
                      fill=self.glyph, width=4 * S)
        self.lines([(x, y - r - 3), (x, y - 2)], width=4)

    def save(self, path):
        self.image.resize((W, H), Image.LANCZOS).save(path, optimize=True)


def siri_remote(font, path):
    r = Remote(font, (196, 198, 204, 255), (232, 233, 238, 255), (24, 24, 28, 255),
               (235, 235, 240, 255))
    r.circle(222, 62, 20)
    r.power(222, 63, 8)
    r.circle(150, 210, 100)
    r.circle(150, 210, 60, (44, 44, 50, 255), (70, 70, 78, 255))
    for x, y in ((150, 130), (150, 290), (70, 210), (230, 210)):
        r.circle(x, y, 4, r.glyph)
    left, right = 94, 206
    for y in (375, 485, 595):
        r.circle(left, y, 44)
    r.circle(right, 375, 44)
    r.pill(right - 44, 441, right + 44, 639)
    r.back(left, 375)
    r.draw.rounded_rectangle([S * (right - 20), S * 360, S * (right + 20), S * 385],
                             radius=4 * S, outline=r.glyph, width=4 * S)
    r.lines([(right - 9, 394), (right + 9, 394)], width=4)
    r.draw.polygon([(S * 76, S * 471), (S * 76, S * 499), (S * 97, S * 485)], fill=r.glyph)
    r.lines([(104, 473), (104, 497)], [(114, 473), (114, 497)])
    r.lines([(right - 13, 485), (right + 13, 485)], [(right, 472), (right, 498)],
            [(right - 13, 595), (right + 13, 595)])
    r.draw.polygon([(S * x, S * y) for x, y in
                    ((78, 587), (87, 587), (99, 577), (99, 613), (87, 603), (78, 603))],
                   fill=r.glyph)
    r.lines([(76, 577), (112, 613)], width=4)
    r.badge(236, 148, 1)
    r.badge(150, 210, 2)
    r.badge(50, 345, 3)
    r.badge(50, 455, 4)
    r.save(path)


def tv_remote(font, path):
    r = Remote(font, (238, 238, 240, 255), (255, 255, 255, 255), (212, 213, 218, 255),
               (70, 70, 78, 255))
    r.circle(150, 150, 100)
    r.circle(150, 150, 52, (250, 250, 252, 255), (190, 191, 198, 255))
    for x, y in ((150, 74), (150, 226), (74, 150), (226, 150)):
        r.circle(x, y, 4, r.glyph)
    left, right = 94, 206
    for y in (320, 425):
        r.circle(left, y, 42)
        r.circle(right, y, 42)
    r.back(left, 320)
    for i, colour in enumerate(((66, 133, 244), (234, 67, 53), (251, 188, 5), (52, 168, 83))):
        r.circle(right - 13 + 26 * (i % 2), 307 + 26 * (i // 2), 8, colour + (255,))
    r.lines([(left - 17, 425), (left, 409), (left + 17, 425)],
            [(left - 11, 424), (left - 11, 440), (left + 11, 440), (left + 11, 424)], width=4)
    r.draw.polygon([(S * (right + x), S * (425 + y)) for x, y in
                    ((-16, -8), (-7, -8), (5, -18), (5, 18), (-7, 8), (-16, 8))], fill=r.glyph)
    r.lines([(right - 18, 407), (right + 18, 443)], width=4)
    r.pill(56, 500, 244, 560)
    r.pill(56, 590, 244, 650)
    r.circle(left, 725, 30)
    r.power(left, 726, 11)
    r.circle(right, 725, 30)
    r.draw.rectangle([S * (right - 13), S * 716, S * (right + 13), S * 734],
                     outline=r.glyph, width=4 * S)
    r.badge(236, 88, 1)
    r.badge(150, 150, 2)
    r.badge(50, 292, 3)
    r.save(path)


def badge(path):
    image = Image.new("RGBA", (56 * S, 56 * S))
    ImageDraw.Draw(image).ellipse([S, S, 55 * S, 55 * S], fill=(255, 255, 255, 255))
    image.resize((56, 56), Image.LANCZOS).save(path, optimize=True)


def help_icon(font_path, path, size, radius):
    image = Image.new("RGBA", (size * S, size * S))
    draw = ImageDraw.Draw(image)
    centre, r = size * S / 2, size * S * radius
    draw.ellipse([centre - r, centre - r, centre + r, centre + r],
                 outline=(255, 255, 255, 255), width=int(size * S * 0.055))
    draw.text((centre, centre), "?", font=ImageFont.truetype(font_path, int(r * 1.35)),
              fill=(255, 255, 255, 255), anchor="mm")
    image.resize((size, size), Image.LANCZOS).save(path, optimize=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root")
    parser.add_argument("--font", default="/usr/share/fonts/opentype/inter/InterDisplay-Bold.otf")
    args = parser.parse_args()

    media = os.path.join(args.root, "addons/skin.estuary/media")
    folder = os.path.join(media, "help")
    os.makedirs(folder, exist_ok=True)
    font = ImageFont.truetype(args.font, 30 * S)
    siri_remote(font, os.path.join(folder, "siri-remote.png"))
    tv_remote(font, os.path.join(folder, "tv-remote.png"))
    badge(os.path.join(folder, "badge.png"))
    help_icon(args.font, os.path.join(media, "icons/settings/help.png"), 256, 0.24)
    help_icon(args.font, os.path.join(media, "icons/help.png"), 80, 0.46)
    help_icon(args.font, os.path.join(media, "osd/fullscreen/buttons/help.png"), 128, 0.32)


if __name__ == "__main__":
    main()
