from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent / "page-concepts"
W, H = 1440, 900
BG = (10, 9, 8)
PANEL = (19, 16, 13)
GOLD = (218, 179, 110)
PALE = (241, 226, 199)
MUTED = (167, 154, 132)
LINE = (80, 61, 38)
SERIF = r"C:\Windows\Fonts\georgia.ttf"
SERIF_ITALIC = r"C:\Windows\Fonts\georgiai.ttf"
SERIF_BOLD = r"C:\Windows\Fonts\georgiab.ttf"
SANS = r"C:\Windows\Fonts\segoeui.ttf"
SANS_BOLD = r"C:\Windows\Fonts\segoeuib.ttf"

ART = {
    "citadel": ROOT / "runs/20261221-024451-empire-building/concepts/concept_1/final.png",
    "forest": ROOT / "runs/20261221-052939-dark-forest/concepts/concept_1/final.png",
    "beast": ROOT / "runs/20261221-032408-horror-scene/concepts/concept_1/final.png",
    "harbor": ROOT / "runs/20261221-001205-a-quiet-harbor-with-sailboats-at-blue-hour/concepts/concept_1/final.png",
    "heaven": ROOT / "runs/20261221-074200-heaven/concepts/concept_1/final.png",
}

def font(size: int, kind: str = "sans") -> ImageFont.FreeTypeFont:
    path = {"serif": SERIF, "italic": SERIF_ITALIC, "bold": SERIF_BOLD, "sans": SANS, "sansbold": SANS_BOLD}[kind]
    return ImageFont.truetype(path, size)

def text(d: ImageDraw.ImageDraw, xy: tuple[int, int], value: str, size: int, color=PALE, kind="sans", spacing=5) -> None:
    d.text(xy, value, font=font(size, kind), fill=color, spacing=spacing)

def small(d: ImageDraw.ImageDraw, xy: tuple[int, int], value: str, color=GOLD) -> None:
    d.text(xy, value.upper(), font=font(12, "sansbold"), fill=color, spacing=3)

def rounded(d: ImageDraw.ImageDraw, box, radius=12, fill=PANEL, outline=LINE, width=1) -> None:
    d.rounded_rectangle(box, radius, fill=fill, outline=outline, width=width)

def image_cover(canvas: Image.Image, name: str, box: tuple[int, int, int, int], darken: float = 1.0, radius: int = 0) -> None:
    src = Image.open(ART[name]).convert("RGB")
    x1, y1, x2, y2 = box
    w, h = x2 - x1, y2 - y1
    scale = max(w / src.width, h / src.height)
    src = src.resize((int(src.width * scale), int(src.height * scale)), Image.Resampling.LANCZOS)
    left = (src.width - w) // 2
    top = (src.height - h) // 2
    src = src.crop((left, top, left + w, top + h))
    if darken != 1:
        src = Image.blend(src, Image.new("RGB", src.size, (6, 5, 5)), 1 - darken)
    if radius:
        mask = Image.new("L", (w, h), 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), radius, fill=255)
        canvas.paste(src, (x1, y1), mask)
    else:
        canvas.paste(src, (x1, y1))

def base(kicker: str, number: str, title: str) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    im = Image.new("RGB", (W, H), BG)
    p = im.load()
    for y in range(H):
        for x in range(W):
            glow = max(0, 1 - (((x - 1160) / 850) ** 2 + ((y - 300) / 650) ** 2) ** 0.5)
            p[x, y] = (10 + int(13 * glow), 9 + int(8 * glow), 8 + int(4 * glow))
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, W, 76), fill=(12, 10, 9))
    d.line((0, 76, W, 76), fill=LINE, width=1)
    # small crescent brand mark and restrained navigation
    d.ellipse((35, 22, 65, 52), outline=GOLD, width=1)
    d.ellipse((45, 17, 69, 43), fill=(12, 10, 9))
    text(d, (78, 20), "NOCTURNE", 19, PALE, "serif")
    small(d, (207, 27), "PAINTER STUDIO", MUTED)
    text(d, (1010, 28), "STUDIO", 12, MUTED)
    text(d, (1110, 28), "GALLERY", 12, GOLD)
    text(d, (1210, 28), "ABOUT", 12, MUTED)
    d.ellipse((1360, 31, 1368, 39), fill=GOLD)
    small(d, (40, 100), f"{kicker}  /  CONCEPT {number}", GOLD)
    text(d, (40, 124), title, 22, PALE, "serif")
    return im, d

def field(d, x, y, w, label, value, h=48):
    small(d, (x, y), label, MUTED)
    rounded(d, (x, y + 23, x + w, y + 23 + h), 7, (15, 13, 11), (69, 53, 35))
    text(d, (x + 14, y + 36), value, 14, (217, 204, 182), "serif")

def button(d, box, label):
    d.rounded_rectangle(box, 7, fill=(205, 161, 89), outline=(231, 195, 129), width=1)
    text(d, (box[0] + 16, box[1] + 12), label, 13, (19, 15, 10), "sansbold")

def chip(d, x, y, label, active=False):
    fill = (67, 49, 28) if active else (20, 17, 14)
    outline = (159, 117, 61) if active else (61, 48, 34)
    d.rounded_rectangle((x, y, x + 106, y + 28), 14, fill=fill, outline=outline, width=1)
    text(d, (x + 10, y + 7), label, 10, GOLD if active else MUTED)

def make_home_dreaming() -> Image.Image:
    im, d = base("STUDIO", "A", "The Dreaming Studio")
    image_cover(im, "citadel", (720, 78, 1440, 900), .74)
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for x in range(W):
        a = int(246 * max(0, 1 - x / 1020) ** 1.65)
        od.line((x, 76, x, H), fill=(9, 8, 7, a))
    for y in range(H):
        od.line((0, y, W, y), fill=(7, 6, 5, int(95 * max(0, (y - 570) / 330))))
    im = Image.alpha_composite(im.convert("RGBA"), overlay).convert("RGB")
    d = ImageDraw.Draw(im)
    small(d, (72, 198), "A quiet place to begin", GOLD)
    text(d, (68, 238), "Bring your idea\nto life.", 65, PALE, "italic", 0)
    text(d, (72, 405), "Gather inspiration, then let the scene\nbecome something entirely your own.", 18, (199, 186, 163), "serif", 9)
    rounded(d, (68, 520, 670, 838), 14, (15, 13, 11), (116, 84, 45), 2)
    small(d, (94, 544), "YOUR NEXT PAINTING", GOLD)
    field(d, 94, 572, 540, "SUBJECT", "A citadel above the last clouds", 55)
    chip(d, 94, 676, "Cinematic", True); chip(d, 209, 676, "Oil study"); chip(d, 324, 676, "Watercolour")
    d.line((94, 728, 644, 728), fill=(59, 45, 30), width=1)
    text(d, (94, 748), "References  ·  4 concepts  ·  Auto framing", 12, MUTED)
    button(d, (94, 785, 309, 824), "BEGIN YOUR PAINTING   ↗")
    small(d, (1070, 820), "A WORLD IN THE MAKING", (236, 212, 169))
    return im

def make_home_atelier() -> Image.Image:
    im, d = base("STUDIO", "B", "The Atelier Desk")
    rounded(d, (42, 178, 536, 818), 13, (16, 14, 12), (91, 67, 38))
    small(d, (72, 210), "THE PAINTER'S BRIEF")
    text(d, (72, 244), "What world\nshall we make?", 42, PALE, "serif", 0)
    text(d, (72, 348), "Describe a place, a feeling, or a passing\nimage. The studio will find a way in.", 14, MUTED, "serif", 8)
    field(d, 72, 432, 430, "A SCENE TO PAINT", "A lone traveler at the forest edge", 64)
    small(d, (72, 542), "CHOOSE A MOOD", MUTED)
    chip(d, 72, 567, "Cinematic", True); chip(d, 188, 567, "Old master")
    chip(d, 72, 606, "Storybook"); chip(d, 188, 606, "Chiaroscuro")
    button(d, (72, 681, 302, 727), "GATHER INSPIRATION   ↗")
    text(d, (72, 759), "Your settings can be refined at any time.", 11, MUTED, "italic")
    image_cover(im, "forest", (570, 178, 1398, 720), .96, 12)
    d = ImageDraw.Draw(im)
    rounded(d, (590, 626, 1378, 798), 12, (15, 13, 11), (84, 63, 39))
    small(d, (620, 648), "A FEW DIRECTIONS TO EXPLORE")
    for i, art in enumerate(("citadel", "harbor", "beast")):
        x = 620 + i * 238
        image_cover(im, art, (x, 682, x + 205, 773), .8, 5)
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((x, 682, x + 205, 773), 5, outline=(112, 82, 46), width=1)
    return im

def make_home_cinematic() -> Image.Image:
    im, d = base("STUDIO", "C", "Cinematic Progress")
    image_cover(im, "heaven", (42, 178, 1398, 840), .48, 13)
    # dark veil for type over painterly scene
    veil = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    vd = ImageDraw.Draw(veil)
    vd.rounded_rectangle((42, 178, 1398, 840), 13, fill=(8, 7, 7, 105))
    im = Image.alpha_composite(im.convert("RGBA"), veil).convert("RGB")
    d = ImageDraw.Draw(im)
    small(d, (609, 226), "A NEW CANVAS AWAITS", (231, 194, 127))
    text(d, (366, 260), "Make a world of your own.", 48, PALE, "serif")
    text(d, (506, 326), "Begin with a thought. Follow where the light leads.", 16, (217, 202, 177), "serif")
    steps = [(280, "01", "Imagine"), (510, "02", "Gather"), (740, "03", "Compose"), (970, "04", "Paint"), (1200, "05", "Keep")]
    d.line((280, 430, 1200, 430), fill=(120, 89, 46), width=2)
    for i, (x, n, label) in enumerate(steps):
        d.ellipse((x - 28, 402, x + 28, 458), fill=(19, 16, 13), outline=GOLD if i == 2 else (126, 96, 55), width=2)
        text(d, (x - 12, 416), n, 13, PALE if i == 2 else MUTED, "sansbold")
        text(d, (x - 36, 470), label, 13, PALE if i == 2 else MUTED, "serif")
    rounded(d, (242, 566, 1198, 786), 14, (13, 11, 10), (122, 88, 46), 1)
    small(d, (276, 593), "FIRST, TELL US WHAT YOU SEE")
    field(d, 276, 619, 634, "YOUR SCENE", "A lantern-lit path into an ancient forest", 50)
    button(d, (940, 671, 1152, 716), "START THE JOURNEY  ↗")
    text(d, (940, 736), "Cinematic  ·  Landscape  ·  1 study", 11, MUTED)
    return im

def make_gallery_archive() -> Image.Image:
    im, d = base("GALLERY", "A", "The Candlelit Archive")
    text(d, (42, 181), "Paintings gathered in the quiet hours.", 16, MUTED, "serif")
    chip(d, 42, 220, "All studies", True); chip(d, 158, 220, "Cinematic"); chip(d, 274, 220, "Oil painting"); chip(d, 390, 220, "Watercolour")
    image_cover(im, "beast", (42, 279, 874, 744), .86, 10)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((42, 279, 874, 744), 10, outline=(110, 82, 47), width=1)
    small(d, (72, 653), "FEATURED STUDY  ·  04 CONCEPTS")
    text(d, (72, 680), "The keeper of the old wood", 31, PALE, "serif")
    image_cover(im, "forest", (900, 279, 1398, 501), .88, 9)
    d = ImageDraw.Draw(im); d.rounded_rectangle((900,279,1398,501),9,outline=LINE,width=1)
    text(d, (924, 452), "A white fox in the blue hour", 18, PALE, "serif")
    image_cover(im, "citadel", (900, 521, 1140, 744), .82, 9)
    image_cover(im, "harbor", (1158, 521, 1398, 744), .82, 9)
    d = ImageDraw.Draw(im)
    text(d, (900, 760), "Empire at dusk", 14, PALE, "serif")
    text(d, (1158, 760), "Still water, last light", 14, PALE, "serif")
    return im

def make_gallery_editorial() -> Image.Image:
    im, d = base("GALLERY", "B", "The Curated Collection")
    text(d, (42, 178), "A small collection of imagined places.", 16, MUTED, "serif")
    rounded(d, (42, 226, 274, 820), 12, (15, 13, 11), (76, 57, 36))
    small(d, (68, 251), "EXPLORE BY")
    for i, label in enumerate(("All paintings", "Forest stories", "Quiet waters", "Castles & cities", "Studies in gold")):
        y = 298 + i * 54
        if i == 0: rounded(d, (60, y - 7, 256, y + 32), 6, (43, 33, 22), (115, 82, 42))
        text(d, (79, y), label, 13, PALE if i == 0 else MUTED, "serif")
    small(d, (68, 595), "SORT")
    text(d, (79, 628), "Recently painted  ⌄", 13, MUTED)
    text(d, (68, 748), "18 studies", 12, GOLD)
    image_cover(im, "citadel", (302, 226, 1398, 531), .9, 10)
    d = ImageDraw.Draw(im); d.rounded_rectangle((302,226,1398,531),10,outline=(112,82,46),width=1)
    small(d, (332, 425), "FEATURED  ·  EMPIRE BUILDING")
    text(d, (332, 452), "A city at the edge of morning", 31, PALE, "serif")
    for i, art in enumerate(("forest", "harbor", "beast")):
        x = 302 + i * 374
        image_cover(im, art, (x, 554, x + 351, 785), .88, 8)
        d = ImageDraw.Draw(im); d.rounded_rectangle((x,554,x+351,785),8,outline=LINE,width=1)
    text(d, (302, 797), "The blue hour fox", 14, PALE, "serif")
    text(d, (676, 797), "Harbor after rain", 14, PALE, "serif")
    text(d, (1050, 797), "The old wood", 14, PALE, "serif")
    return im

def make_gallery_stage() -> Image.Image:
    im, d = base("GALLERY", "C", "The Immersive Stage")
    small(d, (42, 180), "A SELECTION OF RECENT WORK")
    # wide, filmstrip-like gallery with asymmetrical painting cards
    cards = [(42, 222, 442, 764, "citadel", "Empire at dusk", "01"), (462, 222, 862, 764, "forest", "The blue hour fox", "02"), (882, 222, 1398, 764, "beast", "Keeper of the wood", "03")]
    for x1,y1,x2,y2,art,title,no in cards:
        image_cover(im, art, (x1,y1,x2,y2), .9, 9)
        d = ImageDraw.Draw(im); d.rounded_rectangle((x1,y1,x2,y2),9,outline=(116,86,49),width=1)
        d.rectangle((x1+16,y1+16,x1+52,y1+45),fill=(14,12,10),outline=GOLD,width=1)
        text(d, (x1+25,y1+22), no, 13, GOLD, "sansbold")
        d.rectangle((x1,y2-122,x2,y2),fill=(11,9,8))
        text(d, (x1+22,y2-94), title, 24, PALE, "serif")
        text(d, (x1+22,y2-52), "Open painting  ↗", 12, GOLD)
    text(d, (42, 802), "←  DRAG TO WANDER THROUGH THE COLLECTION  →", 11, MUTED, "sansbold")
    return im

def make_detail_wall() -> Image.Image:
    im, d = base("PAINTING DETAIL", "A", "The Gallery Wall")
    image_cover(im, "beast", (42, 178, 934, 764), .97, 10)
    d = ImageDraw.Draw(im); d.rounded_rectangle((42,178,934,764),10,outline=(125,92,50),width=1)
    rounded(d, (958, 178, 1398, 764), 10, (15, 13, 11), (78, 58, 36))
    small(d, (989, 210), "STUDY  ·  CONCEPT 01")
    text(d, (989, 246), "The keeper\nof the old wood", 33, PALE, "serif", 2)
    text(d, (989, 347), "A quiet presence in the\nheart of a haunted forest.", 15, MUTED, "serif", 8)
    d.line((989, 416, 1366, 416), fill=LINE)
    small(d, (989, 442), "PAINTED IN")
    text(d, (989, 464), "Moody cinematic", 15, PALE, "serif")
    small(d, (989, 506), "CANVAS")
    text(d, (989, 528), "1024  ×  1536 px", 15, PALE, "serif")
    small(d, (989, 570), "INSPIRED BY")
    image_cover(im, "forest", (989, 595, 1094, 688), .9, 5)
    text(d, (1110, 612), "A fox in blue\nmoonlight", 13, PALE, "serif", 5)
    text(d, (989, 716), "DOWNLOAD PAINTING  ↓", 12, GOLD, "sansbold")
    small(d, (42, 795), "OTHER INTERPRETATIONS")
    for i, art in enumerate(("citadel", "harbor", "heaven", "forest")):
        image_cover(im, art, (280 + i*172, 786, 434 + i*172, 870), .82, 5)
    return im

def make_detail_fullbleed() -> Image.Image:
    im, d = base("PAINTING DETAIL", "B", "The Full-Bleed Study")
    image_cover(im, "citadel", (42, 178, 1398, 844), .8, 10)
    veil = Image.new("RGBA", (W,H), (0,0,0,0)); vd=ImageDraw.Draw(veil)
    vd.rectangle((42, 580, 1398, 844), fill=(7,6,6,166))
    im=Image.alpha_composite(im.convert("RGBA"),veil).convert("RGB"); d=ImageDraw.Draw(im)
    d.rounded_rectangle((42,178,1398,844),10,outline=(130,96,52),width=1)
    small(d, (82, 642), "A PAINTING FROM THE NOCTURNE STUDIO")
    text(d, (82, 675), "Empire at the edge of morning", 38, PALE, "serif")
    text(d, (84, 728), "A city held between the final stars and first light.", 15, (206,190,165), "serif")
    text(d, (84, 782), "01 / 04     ·     MOODY CINEMATIC     ·     1536 PX", 11, GOLD, "sansbold")
    d.ellipse((1290, 670, 1356, 736), fill=(15,13,11), outline=GOLD, width=1)
    text(d, (1312, 687), "↓", 22, GOLD, "serif")
    return im

def make_detail_notes() -> Image.Image:
    im, d = base("PAINTING DETAIL", "C", "The Studio Notes")
    image_cover(im, "forest", (42, 178, 835, 748), .95, 10)
    d = ImageDraw.Draw(im); d.rounded_rectangle((42,178,835,748),10,outline=(119,87,48),width=1)
    small(d, (42, 778), "THE BLUE HOUR FOX  ·  STUDY 02")
    rounded(d, (862, 178, 1398, 844), 10, (15, 13, 11), (78, 58, 36))
    small(d, (896, 210), "FIELD NOTES  /  04")
    text(d, (896, 245), "Where the forest\nkeeps its secrets", 31, PALE, "serif", 2)
    text(d, (896, 340), "A pale fox pauses beneath the\nold trees, just beyond the reach\nof the last blue light.", 14, MUTED, "serif", 8)
    d.line((896, 431, 1363, 431), fill=LINE)
    for i,(label,value) in enumerate((("STYLE","Moody cinematic"),("FORMAT","Landscape"),("RESOLUTION","1600 × 1024"))):
        y=453+i*58; small(d,(896,y),label,MUTED); text(d,(1040,y-1),value,13,PALE,"serif")
    d.line((896, 630, 1363, 630), fill=LINE)
    small(d, (896, 651), "PROCESS")
    labels=["Inspiration gathered", "Scene composed", "Paint finished"]
    for i,label in enumerate(labels):
        y=680+i*38; d.ellipse((899,y+2,911,y+14), fill=GOLD if i<2 else (45,39,30), outline=GOLD)
        if i<2: d.line((905,y+14,905,y+37), fill=(123,91,49), width=1)
        text(d,(924,y),label,12,PALE if i<2 else MUTED,"serif")
    button(d, (896, 804, 1112, 838), "DOWNLOAD STUDY  ↓")
    return im

PREVIEWS = [
    ("home-a-dreaming-studio.png", "STUDIO / A", "The Dreaming Studio", make_home_dreaming),
    ("home-b-atelier-desk.png", "STUDIO / B", "The Atelier Desk", make_home_atelier),
    ("home-c-cinematic-progress.png", "STUDIO / C", "Cinematic Progress", make_home_cinematic),
    ("gallery-a-candlelit-archive.png", "GALLERY / A", "The Candlelit Archive", make_gallery_archive),
    ("gallery-b-curated-collection.png", "GALLERY / B", "The Curated Collection", make_gallery_editorial),
    ("gallery-c-immersive-stage.png", "GALLERY / C", "The Immersive Stage", make_gallery_stage),
    ("detail-a-gallery-wall.png", "DETAIL / A", "The Gallery Wall", make_detail_wall),
    ("detail-b-full-bleed.png", "DETAIL / B", "The Full-Bleed Study", make_detail_fullbleed),
    ("detail-c-studio-notes.png", "DETAIL / C", "The Studio Notes", make_detail_notes),
]

def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    thumbs = []
    for filename, tag, title, render in PREVIEWS:
        image = render()
        image.save(OUT / filename, optimize=True)
        thumbs.append((tag, title, image.copy()))
    cell_w, cell_h, pad, head = 490, 342, 22, 46
    board = Image.new("RGB", (pad + 3 * (cell_w + pad), 2 * pad + 3 * (cell_h + head + pad)), (9, 8, 7))
    bd = ImageDraw.Draw(board)
    for i,(tag,title,image) in enumerate(thumbs):
        row, col = divmod(i, 3)
        x = pad + col * (cell_w + pad)
        y = pad + row * (cell_h + head + pad)
        small(bd, (x, y), tag, GOLD)
        bd.text((x+cell_w, y+1), title, font=font(13,"serif"), fill=PALE, anchor="ra")
        thumb = image.resize((cell_w, cell_h), Image.Resampling.LANCZOS)
        board.paste(thumb, (x, y+head))
        bd.rectangle((x, y+head, x+cell_w-1, y+head+cell_h-1), outline=(118,87,48), width=1)
    board.save(Path(__file__).resolve().parent / "nocturne-page-concepts.png", optimize=True)

if __name__ == "__main__":
    main()
