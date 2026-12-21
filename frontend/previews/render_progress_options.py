from __future__ import annotations

import math
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

from render_page_concepts import ART

OUT = Path(__file__).resolve().parent / "progress-options"
W, H = 1440, 900
BG = (10, 9, 8)
PANEL = (17, 15, 13)
PANEL2 = (22, 19, 16)
INK = (240, 226, 202)
MUTED = (165, 151, 129)
GOLD = (224, 185, 112)
LINE = (83, 63, 39)
SERIF = r"C:\Windows\Fonts\georgia.ttf"
SERIF_ITALIC = r"C:\Windows\Fonts\georgiai.ttf"
SANS = r"C:\Windows\Fonts\segoeui.ttf"
SANS_BOLD = r"C:\Windows\Fonts\segoeuib.ttf"
SYMBOL = r"C:\Windows\Fonts\seguisym.ttf"


def font(size: int, kind: str = "sans"):
    path = {"serif": SERIF, "italic": SERIF_ITALIC, "sans": SANS, "bold": SANS_BOLD, "symbol": SYMBOL}[kind]
    return ImageFont.truetype(path, size)


def text(d, xy, value, size=13, color=INK, kind="sans", anchor=None):
    d.text(xy, value, font=font(size, kind), fill=color, anchor=anchor)


def rounded(d, coords, radius=10, fill=PANEL, outline=LINE, width=1):
    d.rounded_rectangle(coords, radius, fill=fill, outline=outline, width=width)


def cover(image: Image.Image, box, path: Path, dim=1.0):
    x1, y1, x2, y2 = box
    target_w, target_h = x2 - x1, y2 - y1
    source = Image.open(path).convert("RGB")
    scale = max(target_w / source.width, target_h / source.height)
    source = source.resize((int(source.width * scale), int(source.height * scale)), Image.Resampling.LANCZOS)
    left = (source.width - target_w) // 2
    top = (source.height - target_h) // 2
    source = source.crop((left, top, left + target_w, top + target_h))
    if dim != 1:
        source = source.point(lambda px: int(px * dim))
    image.paste(source, (x1, y1))
    mask = Image.new("L", (target_w, target_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, target_w - 1, target_h - 1), 8, fill=255)
    image.paste(source, (x1, y1), mask)


def atmos(image, d, box, mode=0):
    x1, y1, x2, y2 = box
    # Abstract gold and indigo light trails: motion cue only, no painting shown.
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for j in range(3):
        pts = []
        for x in range(x1 + 6, x2 - 4, 4):
            t = (x - x1) / max(1, x2 - x1)
            y = y1 + (y2 - y1) * (0.50 + .15 * math.sin(t * math.pi * 2 + mode * .8 + j * .8))
            pts.append((x, y))
        color = [(232, 174, 87, 100), (95, 140, 180, 62), (240, 211, 157, 88)][j]
        gd.line(pts, fill=color, width=4 if j == 0 else 2)
    glow = glow.filter(ImageFilter.GaussianBlur(12))
    image.alpha_composite(glow)
    d = ImageDraw.Draw(image)
    for j in range(2):
        pts = []
        for x in range(x1 + 6, x2 - 4, 4):
            t = (x - x1) / max(1, x2 - x1)
            y = y1 + (y2 - y1) * (0.50 + .15 * math.sin(t * math.pi * 2 + mode * .8 + j * 1.2))
            pts.append((x, y))
        d.line(pts, fill=(155, 110, 53, 185) if j == 0 else (73, 110, 132, 145), width=2 if j == 0 else 1)
    # bright pinpoints suggest a moving glow without implying generated artwork
    for x, y, r in [(x1 + 65, y1 + 50, 3), (x1 + 182, y1 + 27, 2), (x1 + 344, y2 - 35, 3), (x2 - 62, y1 + 42, 2)]:
        d.ellipse((x-r, y-r, x+r, y+r), fill=GOLD)


def stepper(d, panel, y, mode, state="running", vertical=False):
    stages = [("Explore", "⌕"), ("Analyze", "◉"), ("Compose", "✿"), ("Paint", "✎"), ("Finalize", "☆")]
    current = 2 if state == "running" else 4
    if vertical:
        x = panel[0] + 30
        top = y
        gap = 61
        for i, (name, icon) in enumerate(stages):
            cy = top + i * gap
            if i < 4:
                d.line((x + 15, cy + 16, x + 15, cy + gap - 15), fill=GOLD if i < current else LINE, width=2)
            color = GOLD if i <= current else MUTED
            r = 17 if i == current else 13
            d.ellipse((x + 15 - r, cy + 15 - r, x + 15 + r, cy + 15 + r), fill=(37, 27, 17) if i == current else PANEL2, outline=color, width=2)
            text(d, (x + 15, cy + 15), "✓" if i < current else icon, 13, color, "symbol", "mm")
            text(d, (x + 44, cy + 15), name, 12, INK if i <= current else MUTED, "bold" if i == current else "sans", "lm")
        return
    if mode == 2:
        left, right = panel[0] + 25, panel[2] - 25
        gap = 5
        width = (right - left - gap * 4) // 5
        top = y + 3
        for i, (name, icon) in enumerate(stages):
            x = left + i * (width + gap)
            active = i == current
            done = i < current
            fill = (47, 34, 20) if active else ((26, 23, 19) if done else (16, 14, 12))
            outline = (169, 123, 61) if active else ((91, 77, 52) if done else (55, 45, 33))
            d.rounded_rectangle((x, top, x + width, top + 44), 5, fill=fill, outline=outline, width=1)
            text(d, (x + 12, top + 22), "✓" if done else f"0{i+1}", 10, GOLD if i <= current else MUTED, "bold", "lm")
            text(d, (x + 34, top + 22), name, 9, INK if i <= current else MUTED, "bold" if active else "sans", "lm")
        return
    start = panel[0] + 60
    end = panel[2] - 60
    cy = y + 22
    xs = [int(start + (end - start) * i / 4) for i in range(5)]
    for x0, x1 in zip(xs[:-1], xs[1:]):
        d.line((x0 + 17, cy, x1 - 17, cy), fill=(156, 114, 55) if x0 < xs[current] else (61, 50, 35), width=2)
        if mode == 0 and x0 <= xs[current]:
            d.line((x0 + 25, cy - 1, min(x0 + 80, x1 - 18), cy - 1), fill=GOLD, width=1)
    for i, (x, (name, icon)) in enumerate(zip(xs, stages)):
        done = i < current
        active = i == current
        r = 18 if active else 15
        d.ellipse((x-r, cy-r, x+r, cy+r), fill=(52, 37, 19) if active else PANEL2, outline=GOLD if i <= current else LINE, width=2 if active else 1)
        if active:
            d.ellipse((x-r-7, cy-r-7, x+r+7, cy+r+7), outline=(115, 82, 43), width=1)
        text(d, (x, cy), "✓" if done else icon, 14, GOLD if i <= current else MUTED, "symbol", "mm")
        text(d, (x, cy+30), name, 10, INK if active or done else MUTED, "bold" if active else "sans", "ma")


def make_option(code: str, title: str, description: str, mode: int):
    im = Image.new("RGBA", (W, H), (*BG, 255))
    d = ImageDraw.Draw(im)
    # subtle warm glow backdrop
    halo = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    hd = ImageDraw.Draw(halo)
    hd.ellipse((430, 50, 1060, 590), fill=(104, 70, 30, 30))
    halo = halo.filter(ImageFilter.GaussianBlur(95))
    im.alpha_composite(halo)
    d = ImageDraw.Draw(im)
    d.line((32, 68, W - 32, 68), fill=LINE, width=1)
    d.ellipse((38, 22, 68, 52), outline=GOLD, width=1)
    text(d, (53, 37), "☾", 16, GOLD, "symbol", "mm")
    text(d, (82, 24), "NOCTURNE", 16, INK, "serif")
    text(d, (220, 29), "PAINTER STUDIO", 9, MUTED, "bold")
    text(d, (W - 40, 35), f"PROGRESS STUDY  /  {code}", 10, GOLD, "bold", "ra")
    text(d, (42, 96), title, 31, INK, "serif")
    text(d, (44, 140), description, 13, MUTED, "serif")

    # Two states side by side make the "image only appears when ready" behavior explicit.
    panels = [(34, 190, 704, 844), (736, 190, 1406, 844)]
    painting = ART["citadel"] if ART["citadel"].is_file() else ART["forest"]
    for idx, panel in enumerate(panels):
        running = idx == 0
        state = "running" if running else "done"
        rounded(d, panel, 12, (15, 13, 11), (102, 74, 41) if running else (123, 92, 48), 1)
        text(d, (panel[0] + 23, panel[1] + 18), "01  /  IN PROGRESS" if running else "02  /  COMPLETED", 10, GOLD, "bold")
        text(d, (panel[2] - 24, panel[1] + 18), "●  PAINTING" if running else "✓  READY", 10, GOLD if running else (180, 205, 157), "bold", "ra")
        text(d, (panel[0] + 23, panel[1] + 45), "Creating your masterpiece…" if running else "Your painting is ready.", 22, INK, "serif")
        text(d, (panel[0] + 24, panel[1] + 77), "A blend of inspiration, analysis and artistic imagination." if running else "The finished canvas is waiting in your gallery.", 10, MUTED)

        if mode == 1:
            stepper(d, panel, panel[1] + 125, mode, state, vertical=True)
            canvas = (panel[0] + 168, panel[1] + 127, panel[2] - 22, panel[1] + 499)
        else:
            stepper(d, panel, panel[1] + 124, mode, state)
            canvas = (panel[0] + 24, panel[1] + 200, panel[2] - 24, panel[1] + 491)

        rounded(d, canvas, 9, (11, 10, 9), (111, 81, 43) if not running else (56, 45, 31), 1)
        inner = (canvas[0] + 7, canvas[1] + 7, canvas[2] - 7, canvas[3] - 7)
        if running:
            # empty canvas: only an ambient motion field, with no painting thumbnail
            d.rectangle((inner[0], inner[1], inner[2], inner[3]), fill=(8, 8, 8, 116))
            atmos(im, d, inner, mode)
            d = ImageDraw.Draw(im)
            cx, cy = (inner[0] + inner[2]) // 2, (inner[1] + inner[3]) // 2
            d.ellipse((cx-29, cy-29, cx+29, cy+29), outline=(136, 101, 51), width=2)
            d.arc((cx-37, cy-37, cx+37, cy+37), start=210, end=323, fill=GOLD, width=3)
            text(d, (cx, cy), "✦", 21, GOLD, "symbol", "mm")
            text(d, (cx, cy + 53), "The canvas opens when your painting is ready", 10, (196, 177, 143), "serif", "ma")
            text(d, (canvas[0] + 18, canvas[3] - 17), "Gathering inspiration  ·  Composing the scene", 9, MUTED, "sans", "ls")
            # little event rail, never a bottom progress bar
            text(d, (panel[0] + 25, panel[3] - 53), "COMPOSE SCENE", 9, GOLD, "bold")
            text(d, (panel[2] - 25, panel[3] - 53), "The next light will carry the painting forward", 9, MUTED, "serif", "ra")
        else:
            cover(im, inner, painting, 1)
            d = ImageDraw.Draw(im)
            # subtle image caption overlay
            d.rectangle((inner[0], inner[3]-36, inner[2], inner[3]), fill=(7, 6, 5, 200))
            text(d, (inner[0] + 14, inner[3] - 18), "THE FORGOTTEN CITADEL  ·  NOCTURNE STUDY", 9, INK, "bold", "lm")
            text(d, (panel[0] + 25, panel[3] - 53), "ALL FIVE STEPS COMPLETE", 9, (180, 205, 157), "bold")
            # call-to-action stays below image and status, no decorative bottom bar
            rounded(d, (panel[2] - 231, panel[3] - 72, panel[2] - 24, panel[3] - 34), 5, GOLD, (238, 204, 144), 1)
            text(d, (panel[2] - 127, panel[3] - 53), "VIEW PAINTINGS  >", 10, (26, 19, 11), "bold", "mm")

    return im.convert("RGB")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    options = [
        ("A", "Luminous Path", "Closest to your reference: warm light travels along each step; the image stays hidden until ready.", 0),
        ("B", "Atelier Timeline", "A more legible studio timeline, with the live canvas taking most of the panel.", 1),
        ("C", "Canvas Reveal", "A clean step sequence over an expansive canvas, with a persistent finished state.", 2),
    ]
    for code, title, description, mode in options:
        image = make_option(code, title, description, mode)
        image.save(OUT / f"progress-{code.lower()}-{title.lower().replace(' ', '-')}.png")


if __name__ == "__main__":
    main()
