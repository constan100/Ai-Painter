from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw

from render_page_concepts import ART, H, W, font, image_cover

OUT = Path(__file__).resolve().parent / "style-explorations"
PALETTES = {
    "archive": {"bg": (226, 216, 194), "panel": (242, 235, 219), "ink": (35, 31, 26), "muted": (105, 95, 78), "accent": (145, 90, 43), "line": (179, 157, 121), "surface": (233, 223, 202)},
    "indigo": {"bg": (10, 15, 25), "panel": (17, 26, 42), "ink": (233, 238, 242), "muted": (143, 160, 180), "accent": (112, 177, 219), "line": (48, 73, 101), "surface": (21, 33, 50)},
    "pigment": {"bg": (239, 233, 220), "panel": (249, 246, 238), "ink": (27, 35, 38), "muted": (91, 103, 105), "accent": (198, 93, 56), "line": (200, 190, 172), "surface": (229, 224, 212)},
}

def txt(d, xy, value, size=14, color=None, kind="sans"):
    d.text(xy, value, font=font(size, kind), fill=color, spacing=4)

def label(d, xy, value, c):
    d.text(xy, value.upper(), font=font(12, "sansbold"), fill=c, spacing=3)

def box(d, coords, radius=8, fill=None, outline=None, width=1):
    d.rounded_rectangle(coords, radius, fill=fill, outline=outline, width=width)

def button(d, coords, value, p, inverse=False):
    fill = p["accent"]
    fg = (248, 243, 231) if p["ink"] != (35,31,26) else (252, 245, 229)
    box(d, coords, 6, fill, fill)
    txt(d, (coords[0]+15, coords[1]+11), value, 12, fg, "sansbold")

def header(d, p, page, code):
    d.rectangle((0,0,W,76), fill=p["panel"])
    d.line((0,76,W,76), fill=p["line"], width=1)
    if p["bg"] == (226,216,194):
        d.rectangle((34,20,64,50), outline=p["accent"], width=2)
        txt(d,(42,22),"N",20,p["accent"],"serif")
    elif p["bg"] == (10,15,25):
        d.ellipse((35,21,64,50), outline=p["accent"], width=1)
        txt(d,(43,22),"✦",17,p["accent"],"serif")
    else:
        d.ellipse((35,21,64,50), fill=p["accent"])
        txt(d,(43,22),"N",16,(249,246,238),"serif")
    txt(d,(77,24),"NOCTURNE",18,p["ink"],"serif")
    txt(d,(220,31),"PAINTER STUDIO",10,p["muted"],"sansbold")
    txt(d,(1040,29),"STUDIO",12,p["muted"])
    txt(d,(1135,29),"GALLERY",12,p["accent"] if page=="GALLERY" else p["muted"])
    txt(d,(1245,29),"COLLECTION",12,p["muted"])
    label(d,(42,102),f"{page}  /  STYLE {code}",p["accent"])

def new_base(style, page, code, name):
    p=PALETTES[style]
    im=Image.new("RGB",(W,H),p["bg"])
    d=ImageDraw.Draw(im)
    # quiet paper grain for the two light directions, fine drafting grid for indigo
    if style=="archive":
        for y in range(90,H,22): d.line((0,y,W,y),fill=(222,211,188),width=1)
    elif style=="indigo":
        for x in range(0,W,80): d.line((x,78,x,H),fill=(15,22,34),width=1)
        for y in range(78,H,80): d.line((0,y,W,y),fill=(15,22,34),width=1)
    else:
        d.ellipse((1060,85,1470,495),fill=(231,216,191))
    header(d,p,page,code)
    txt(d,(42,122),name,22,p["ink"],"serif")
    return im,d,p

def home_archive():
    im,d,p=new_base("archive","STUDIO","A","The Painter's Folio")
    txt(d,(44,196),"Make a painting\nworth keeping.",58,p["ink"],"serif")
    txt(d,(48,346),"A considered process for collecting references\nand turning them into a personal study.",17,p["muted"],"serif")
    image_cover(im,"citadel",(792,170,1398,612),.94,5); d=ImageDraw.Draw(im); d.rectangle((792,170,1398,612),outline=p["accent"],width=2)
    box(d,(48,482,746,812),7,p["panel"],p["line"])
    label(d,(78,511),"A new entry in the folio",p["accent"])
    txt(d,(78,548),"What scene should we study?",25,p["ink"],"serif")
    box(d,(78,594,716,658),5,p["bg"],p["line"]); txt(d,(96,615),"A lantern-lit path through the old forest…",14,p["muted"],"serif")
    label(d,(78,684),"Treatment",p["muted"])
    for i,(name,x) in enumerate((("Oil study",78),("Cinematic",194),("Watercolour",310))):
        box(d,(x,710,x+103,741),15,p["accent"] if i==0 else p["bg"],p["accent"] if i==0 else p["line"])
        txt(d,(x+11,718),name,10,(248,243,231) if i==0 else p["muted"])
    button(d,(78,762,278,799),"COMPOSE STUDY  →",p)
    label(d,(830,656),"Featured painting  /  01",p["accent"])
    txt(d,(830,682),"Empire at the edge of morning",24,p["ink"],"serif")
    txt(d,(830,720),"From an earlier Nocturne session",13,p["muted"],"serif")
    return im

def home_indigo():
    im,d,p=new_base("indigo","STUDIO","B","The Blue Hour Atelier")
    image_cover(im,"forest",(42,172,1398,826),.58,10)
    veil=Image.new("RGBA",(W,H),(6,10,19,84)); im=Image.alpha_composite(im.convert("RGBA"),veil).convert("RGB"); d=ImageDraw.Draw(im)
    label(d,(100,217),"A canvas in the quiet hours",p["accent"])
    txt(d,(96,255),"Follow the\nblue hour.",66,p["ink"],"serif")
    txt(d,(101,411),"Build a scene from art, memory,\nand the things between them.",16,(198,211,224),"serif")
    box(d,(734,221,1328,704),12,(12,20,34),(68,106,144),2)
    label(d,(772,260),"START A NEW PAINTING",p["accent"])
    txt(d,(772,295),"Describe your scene",27,p["ink"],"serif")
    box(d,(772,346,1290,439),7,(17,27,42),(57,82,111)); txt(d,(793,366),"An old stone bridge, lost in\nmoonlit mist…",15,(181,196,211),"serif")
    label(d,(772,471),"MOOD",p["muted"])
    for x,name in ((772,"Nocturne"),(895,"Dreamlike"),(1020,"Dramatic")):
        box(d,(x,497,x+109,530),16,(22,42,61),(77,121,161)); txt(d,(x+13,506),name,11,p["ink"])
    d.line((772,571,1290,571),fill=(55,82,109),width=1)
    label(d,(772,596),"REFERENCE SOURCES",p["muted"]); txt(d,(772,621),"Commons   ·   The Met   ·   Openverse",12,p["ink"])
    button(d,(772,655,1038,696),"BEGIN WITH A SPARK  →",p)
    txt(d,(101,768),"01  Imagine     ━━━     02  Gather     ━━━     03  Paint",13,p["ink"],"sansbold")
    return im

def home_pigment():
    im,d,p=new_base("pigment","STUDIO","C","Pigment / Studio")
    d.rectangle((0,173,W,852),fill=(246,243,235))
    image_cover(im,"beast",(758,173,1398,852),.96,0)
    d=ImageDraw.Draw(im); d.rectangle((42,173,1398,852),outline=(186,174,151),width=1)
    label(d,(83,220),"A studio for curious minds",p["accent"])
    txt(d,(78,262),"Paint a feeling,\nnot just a scene.",53,p["ink"],"serif")
    txt(d,(82,408),"A few words can become a world.\nBring a fragment of an idea; leave\nwith a painting of your own.",16,p["muted"],"serif")
    box(d,(82,568,702,789),7,(250,248,242),(202,190,170))
    label(d,(108,592),"YOUR STARTING POINT",p["accent"])
    txt(d,(108,625),"The forest after the storm",21,p["ink"],"serif")
    d.line((108,660,674,660),fill=p["line"])
    label(d,(108,681),"STYLE",p["muted"]); txt(d,(108,705),"Loose oil  /  warm shadows",14,p["ink"],"serif")
    button(d,(108,738,326,776),"MAKE A FIRST STUDY  →",p)
    return im

def gallery_archive():
    im,d,p=new_base("archive","GALLERY","A","The Illustrated Catalogue")
    txt(d,(42,176),"A catalogue of places, characters, and passing light.",16,p["muted"],"serif")
    for x,v in ((42,"All works"),(152,"Oil studies"),(262,"Dreamscapes"),(372,"Recent")):
        box(d,(x,218,x+98,250),14,p["accent"] if x==42 else p["panel"],p["accent"] if x==42 else p["line"])
        txt(d,(x+11,226),v,10,(248,243,231) if x==42 else p["muted"])
    cards=[(42,282,468,750,"citadel","A city at first light","01"),(496,282,922,750,"beast","The keeper of the wood","02"),(950,282,1398,750,"forest","The white fox","03")]
    for x1,y1,x2,y2,art,title,no in cards:
        image_cover(im,art,(x1,y1,x2,y2),.9,5); d=ImageDraw.Draw(im); d.rectangle((x1,y1,x2,y2),outline=p["line"],width=2)
        d.rectangle((x1+16,y1+16,x1+52,y1+44),fill=p["panel"],outline=p["accent"]); txt(d,(x1+25,y1+21),no,12,p["accent"],"sansbold")
        d.rectangle((x1,y2-100,x2,y2),fill=p["panel"]); label(d,(x1+18,y2-83),"Nocturne study",p["accent"]); txt(d,(x1+18,y2-57),title,21,p["ink"],"serif")
        txt(d,(x1+18,y2-27),"VIEW DETAILS  →",10,p["muted"],"sansbold")
    return im

def gallery_indigo():
    im,d,p=new_base("indigo","GALLERY","B","Constellations of Work")
    label(d,(42,178),"THE COLLECTION · 18 STUDIES",p["accent"])
    txt(d,(42,207),"Find a world to wander into.",31,p["ink"],"serif")
    # filter chips and luminous grid
    for x,name in ((760,"All scenes"),(886,"Forest"),(995,"Mythic"),(1088,"Quiet")):
        box(d,(x,206,x+110,239),16,(21,34,52),(54,83,115)); txt(d,(x+14,215),name,11,p["ink"])
    arts=["forest","citadel","harbor","beast","heaven","forest"]
    titles=["The blue hour fox","Empire at dusk","Still water","Old wood keeper","Gold horizon","Forest after rain"]
    for i,(art,title) in enumerate(zip(arts,titles)):
        row,col=divmod(i,3); x=42+col*456; y=273+row*268
        image_cover(im,art,(x,y,x+428,y+218),.85,8)
        d=ImageDraw.Draw(im); d.rounded_rectangle((x,y,x+428,y+218),8,outline=(57,98,137),width=1)
        d.ellipse((x+385,y+14,x+405,y+34),fill=(19,31,47),outline=p["accent"])
        txt(d,(x+17,y+181),title,19,p["ink"],"serif")
        txt(d,(x+17,y+207),"OPEN STUDY  ↗",10,p["accent"],"sansbold")
    return im

def gallery_pigment():
    im,d,p=new_base("pigment","GALLERY","C","Pigment Index")
    image_cover(im,"citadel",(42,174,1398,503),.95,0)
    d=ImageDraw.Draw(im); d.rectangle((42,174,1398,503),outline=p["ink"],width=1)
    d.rectangle((42,174,500,503),fill=(246,243,235))
    label(d,(75,210),"SELECTED WORK  /  01",p["accent"])
    txt(d,(72,251),"Empire at\nblue hour",38,p["ink"],"serif")
    txt(d,(76,360),"A tower held in the last warmth\nof the evening sky.",14,p["muted"],"serif")
    txt(d,(76,450),"EXPLORE PAINTING  →",11,p["accent"],"sansbold")
    label(d,(42,541),"MORE FROM THE STUDIO",p["muted"])
    arts=["forest","harbor","beast","heaven"]
    titles=["Blue hour fox","Harbour / study 2","Old wood","Golden distance"]
    for i,(art,title) in enumerate(zip(arts,titles)):
        x=42+i*342
        image_cover(im,art,(x,580,x+314,779),.94,0)
        d=ImageDraw.Draw(im); d.rectangle((x,580,x+314,779),outline=p["ink"],width=1)
        d.rectangle((x,779,x+314,840),fill=(246,243,235))
        txt(d,(x+14,791),f"0{i+2}  /  {title}",14,p["ink"],"serif")
        d.rectangle((x+14,820,x+58,824),fill=(p["accent"] if i%2==0 else (66,113,133)))
    return im

def detail_archive():
    im,d,p=new_base("archive","DETAIL","A","A Painting, Considered")
    image_cover(im,"beast",(42,174,948,777),.98,3); d=ImageDraw.Draw(im); d.rectangle((42,174,948,777),outline=p["accent"],width=2)
    box(d,(982,174,1398,777),4,p["panel"],p["line"])
    label(d,(1012,207),"PLATE 04 · THE OLD WOOD",p["accent"])
    txt(d,(1012,244),"The keeper\nof the wood",35,p["ink"],"serif")
    d.line((1012,345,1367,345),fill=p["line"])
    txt(d,(1012,368),"A hulking figure passes through\nthe old forest, where the path\nturns amber beneath its feet.",14,p["muted"],"serif")
    label(d,(1012,473),"PALETTE NOTES",p["accent"])
    for i,c in enumerate(((61,48,41),(123,66,50),(178,101,47),(196,166,122))):
        d.rectangle((1012+i*52,501,1052+i*52,531),fill=c)
    d.line((1012,562,1367,562),fill=p["line"])
    label(d,(1012,584),"MEDIUM",p["muted"]); txt(d,(1113,582),"Moody cinematic",13,p["ink"],"serif")
    label(d,(1012,620),"FORMAT",p["muted"]); txt(d,(1113,618),"Portrait · 1536 px",13,p["ink"],"serif")
    button(d,(1012,695,1247,735),"DOWNLOAD THE STUDY  ↓",p)
    label(d,(42,807),"OTHER PLATES IN THIS SERIES",p["accent"])
    return im

def detail_indigo():
    im,d,p=new_base("indigo","DETAIL","B","The Night Study")
    image_cover(im,"forest",(42,174,1058,825),.8,9)
    d=ImageDraw.Draw(im); d.rounded_rectangle((42,174,1058,825),9,outline=(62,112,151),width=2)
    box(d,(1080,174,1398,825),10,(13,21,35),(57,93,128),1)
    label(d,(1110,207),"NOCTURNE  /  02",p["accent"])
    txt(d,(1110,245),"The blue\nhour fox",31,p["ink"],"serif")
    txt(d,(1110,332),"A pause in the forest\nbefore dawn.",14,p["muted"],"serif")
    d.line((1110,407,1367,407),fill=p["line"])
    label(d,(1110,431),"CREATED WITH",p["muted"])
    txt(d,(1110,456),"Moody cinematic",14,p["ink"],"serif")
    label(d,(1110,497),"CANVAS",p["muted"])
    txt(d,(1110,522),"1600 × 1024 px",14,p["ink"],"serif")
    label(d,(1110,574),"SOURCE BOARD",p["muted"])
    for i,art in enumerate(("citadel","harbor","heaven")):
        image_cover(im,art,(1110,600+i*61,1163,649+i*61),.83,4)
    button(d,(1190,600,1368,640),"SAVE IMAGE  ↓",p)
    txt(d,(1190,660),"REVISIT PROMPT  ↗",11,p["accent"],"sansbold")
    txt(d,(1190,700),"01 / 04",12,p["muted"],"sansbold")
    return im

def detail_pigment():
    im,d,p=new_base("pigment","DETAIL","C","The Painting & Its Story")
    d.rectangle((42,174,1398,820),fill=(247,244,237),outline=p["line"])
    image_cover(im,"citadel",(42,174,1018,820),.98,0)
    d=ImageDraw.Draw(im); d.rectangle((42,174,1018,820),outline=p["ink"],width=1)
    d.rectangle((1050,174,1398,820),fill=(247,244,237),outline=p["ink"],width=1)
    label(d,(1080,211),"PAINTING  /  NO. 01",p["accent"])
    txt(d,(1078,252),"Empire at\nthe edge of\nmorning",36,p["ink"],"serif")
    d.rectangle((1080,388,1114,392),fill=(p["accent"])); d.rectangle((1122,388,1156,392),fill=(56,104,123)); d.rectangle((1164,388,1198,392),fill=(201,171,122))
    txt(d,(1080,422),"The city glows before the\nworld has fully woken.",14,p["muted"],"serif")
    label(d,(1080,513),"PROCESS",p["accent"])
    for i,(num,val) in enumerate((("01","References gathered"),("02","Scene composed"),("03","Paint finished"))):
        y=547+i*44
        txt(d,(1080,y),num,11,p["accent"],"sansbold")
        txt(d,(1120,y-1),val,12,p["ink"],"serif")
        if i<2: d.line((1090,y+18,1090,y+43),fill=p["line"])
    d.line((1080,690,1368,690),fill=p["line"])
    label(d,(1080,714),"MOODY CINEMATIC · 1536 PX",p["muted"])
    button(d,(1080,757,1308,799),"DOWNLOAD PAINTING  ↓",p)
    return im

PREVIEWS = [
    ("style-a-home-folio.png","PARCHMENT / HOME","The Painter's Folio",home_archive),
    ("style-b-home-blue-hour.png","INDIGO / HOME","The Blue Hour Atelier",home_indigo),
    ("style-c-home-pigment.png","PIGMENT / HOME","Pigment / Studio",home_pigment),
    ("style-a-gallery-catalogue.png","PARCHMENT / GALLERY","The Illustrated Catalogue",gallery_archive),
    ("style-b-gallery-constellations.png","INDIGO / GALLERY","Constellations of Work",gallery_indigo),
    ("style-c-gallery-index.png","PIGMENT / GALLERY","Pigment Index",gallery_pigment),
    ("style-a-detail-plate.png","PARCHMENT / DETAIL","A Painting, Considered",detail_archive),
    ("style-b-detail-night-study.png","INDIGO / DETAIL","The Night Study",detail_indigo),
    ("style-c-detail-story.png","PIGMENT / DETAIL","The Painting & Its Story",detail_pigment),
]

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rendered=[]
    for name,tag,title,fn in PREVIEWS:
        im=fn(); im.save(OUT/name,optimize=True); rendered.append((tag,title,im))
    cell_w,cell_h,pad,head=490,342,22,46
    board=Image.new("RGB",(pad+3*(cell_w+pad),2*pad+3*(cell_h+head+pad)),(18,18,19))
    d=ImageDraw.Draw(board)
    for i,(tag,title,im) in enumerate(rendered):
        row,col=divmod(i,3); x=pad+col*(cell_w+pad); y=pad+row*(cell_h+head+pad)
        d.text((x,y),tag,font=font(12,"sansbold"),fill=(220,180,111))
        d.text((x+cell_w,y),title,font=font(13,"serif"),fill=(236,225,205),anchor="ra")
        board.paste(im.resize((cell_w,cell_h),Image.Resampling.LANCZOS),(x,y+head))
        d.rectangle((x,y+head,x+cell_w-1,y+head+cell_h-1),outline=(116,87,52),width=1)
    board.save(Path(__file__).resolve().parent/"nocturne-style-explorations.png",optimize=True)

if __name__=="__main__": main()
