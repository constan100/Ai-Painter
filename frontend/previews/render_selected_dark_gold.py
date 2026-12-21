from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw

from render_page_concepts import ART, H, W, font, image_cover

OUT = Path(__file__).resolve().parent / "selected-dark-gold"
BG=(10,9,8); PANEL=(16,14,12); PANEL2=(21,18,15); INK=(239,226,203); MUTED=(169,154,132); GOLD=(216,177,106); LINE=(92,69,39); GOLD_DARK=(133,97,51)

def txt(d,xy,s,size=14,color=INK,kind="sans"):
    d.text(xy,s,font=font(size,kind),fill=color,spacing=5)

def label(d,xy,s,color=GOLD):
    d.text(xy,s.upper(),font=font(11,"sansbold"),fill=color,spacing=3)

def box(d,coords,r=8,fill=PANEL,outline=LINE,width=1):
    d.rounded_rectangle(coords,r,fill=fill,outline=outline,width=width)

def button(d,coords,s):
    d.rounded_rectangle(coords,6,fill=GOLD,outline=(237,204,145),width=1)
    txt(d,(coords[0]+14,coords[1]+11),s,12,(24,18,11),"sansbold")

def page(page_name,code,title):
    im=Image.new("RGB",(W,H),BG); d=ImageDraw.Draw(im)
    # very restrained warm edge glow
    for y in range(80,H,5):
        tone=int(6*max(0,1-abs(y-390)/900))
        d.line((0,y,W,y),fill=(10+tone,9+tone//2,8))
    d.rectangle((0,0,W,76),fill=(12,10,9)); d.line((0,76,W,76),fill=LINE,width=1)
    d.ellipse((35,21,64,50),outline=GOLD,width=1); d.ellipse((47,16,68,39),fill=(12,10,9))
    txt(d,(78,22),"NOCTURNE",18,INK,"serif"); label(d,(210,29),"PAINTER STUDIO",MUTED)
    txt(d,(1020,28),"STUDIO",12,MUTED); txt(d,(1115,28),"GALLERY",12,GOLD if page_name=="GALLERY" else MUTED); txt(d,(1216,28),"COLLECTION",12,MUTED)
    label(d,(42,103),f"{page_name}  /  CONCEPT {code}")
    txt(d,(42,126),title,22,INK,"serif")
    return im,d

def home_b():
    im,d=page("STUDIO","B","The Blue Hour Atelier")
    image_cover(im,"forest",(42,176,1398,842),.43,10)
    layer=Image.new("RGBA",(W,H),(6,5,4,0)); ld=ImageDraw.Draw(layer)
    for x in range(W):
        alpha=int(205*max(0,1-x/1010)**1.2)
        ld.line((x,176,x,842),fill=(6,5,4,alpha))
    ld.rounded_rectangle((42,176,1398,842),10,outline=(129,94,49,255),width=1)
    im=Image.alpha_composite(im.convert("RGBA"),layer).convert("RGB"); d=ImageDraw.Draw(im)
    label(d,(100,221),"A CANVAS IN THE QUIET HOURS")
    txt(d,(96,260),"Follow the\nblue hour.",66,INK,"serif")
    txt(d,(101,420),"Gather a few traces of inspiration.\nLet the scene find its own direction.",16,(207,190,160),"serif")
    # journey markers
    txt(d,(100,757),"01  Imagine",12,INK,"sansbold"); d.line((193,766,310,766),fill=GOLD_DARK,width=1)
    txt(d,(328,757),"02  Gather",12,INK,"sansbold"); d.line((419,766,536,766),fill=GOLD_DARK,width=1)
    txt(d,(554,757),"03  Paint",12,INK,"sansbold")
    box(d,(742,220,1324,718),12,(14,12,10),(141,103,54),2)
    label(d,(779,258),"START A NEW PAINTING")
    txt(d,(779,293),"Describe your scene",27,INK,"serif")
    box(d,(779,345,1287,438),6,(10,9,8),(75,57,36))
    txt(d,(800,365),"An old stone bridge, lost in\nmoonlit mist…",15,(186,169,141),"serif")
    label(d,(779,472),"CHOOSE A MOOD",MUTED)
    for x,name,active in ((779,"Nocturne",True),(904,"Dreamlike",False),(1029,"Dramatic",False)):
        box(d,(x,499,x+110,533),16,(56,40,22) if active else (18,16,13),GOLD_DARK if active else LINE)
        txt(d,(x+13,508),name,11,INK if active else MUTED)
    d.line((779,572,1287,572),fill=LINE)
    label(d,(779,596),"REFERENCE SOURCES",MUTED)
    txt(d,(779,620),"Commons    ·    The Met    ·    Openverse",12,INK)
    button(d,(779,658,1045,700),"BEGIN WITH A SPARK  →")
    txt(d,(1063,674),"A little patience goes a long way.",11,MUTED,"serif")
    return im

def gallery_b():
    im,d=page("GALLERY","B","Constellations of Work")
    label(d,(42,179),"THE COLLECTION · 18 STUDIES",GOLD_DARK)
    txt(d,(42,207),"Find a world to wander into.",31,INK,"serif")
    for x,name,active in ((784,"All scenes",True),(910,"Forest",False),(1017,"Mythic",False),(1105,"Quiet",False)):
        box(d,(x,206,x+110,239),16,(59,42,23) if active else (18,16,13),GOLD_DARK if active else LINE)
        txt(d,(x+14,215),name,11,INK if active else MUTED)
    arts=["forest","citadel","harbor","beast","heaven","forest"]
    titles=["The blue hour fox","Empire at dusk","Still water","Old wood keeper","Gold horizon","Forest after rain"]
    desc=["A hush between night and morning","A city held in the last light","The evening settles on the bay","A presence in the ancient trees","The world beyond the veil","One final walk through the pines"]
    for i,(art,title,sub) in enumerate(zip(arts,titles,desc)):
        row,col=divmod(i,3); x=42+col*456; y=268+row*282
        image_cover(im,art,(x,y,x+428,y+206),.8,7)
        d=ImageDraw.Draw(im); d.rounded_rectangle((x,y,x+428,y+206),7,outline=(115,83,44),width=1)
        d.rectangle((x+14,y+14,x+49,y+41),fill=(12,10,9),outline=GOLD_DARK)
        txt(d,(x+23,y+19),f"0{i+1}",11,GOLD,"sansbold")
        d.rectangle((x,y+174,x+428,y+206),fill=(11,9,8))
        box(d,(x,y+206,x+428,y+258),0,(16,14,12),(69,52,34))
        txt(d,(x+14,y+213),title,17,INK,"serif")
        txt(d,(x+14,y+237),sub,10,MUTED,"serif")
        txt(d,(x+376,y+221),"↗",14,GOLD,"serif")
    return im

def detail_c():
    im,d=page("PAINTING DETAIL","C","The Painting & Its Story")
    box(d,(42,176,1398,841),9,(12,10,9),(104,76,41),1)
    image_cover(im,"citadel",(43,177,1018,840),.91,8)
    d=ImageDraw.Draw(im); d.rectangle((43,177,1018,840),outline=(125,92,50),width=1)
    # thin gold divider makes the editorial side note feel printed into the frame
    d.rectangle((1032,198,1034,819),fill=GOLD_DARK)
    label(d,(1065,214),"PAINTING  /  NO. 01")
    txt(d,(1063,258),"Empire at\nthe edge of\nmorning",39,INK,"serif")
    for i,c in enumerate(((201,163,99),(79,104,121),(151,96,59),(91,87,92))):
        d.rectangle((1066+i*45,395,1100+i*45,399),fill=c)
    txt(d,(1065,430),"A city glows before the world\nhas fully woken. The towers catch\nthe last warmth of evening, while\nthe lower streets have gone quiet.",14,(183,169,147),"serif")
    label(d,(1065,541),"PROCESS",GOLD_DARK)
    steps=[("01","References gathered"),("02","Scene composed"),("03","Paint finished")]
    for i,(num,val) in enumerate(steps):
        y=578+i*49
        d.ellipse((1066,y+1,1081,y+16),fill=GOLD if i<2 else (30,25,19),outline=GOLD_DARK,width=1)
        if i<2: d.line((1073,y+16,1073,y+47),fill=GOLD_DARK)
        txt(d,(1097,y),num,10,GOLD,"sansbold"); txt(d,(1133,y-1),val,12,INK,"serif")
    d.line((1065,744,1366,744),fill=LINE)
    label(d,(1065,765),"MOODY CINEMATIC  ·  1536 PX",MUTED)
    button(d,(1065,791,1319,829),"DOWNLOAD PAINTING  ↓")
    txt(d,(66,801),"NOCTURNE  ·  STUDY 01",11,(242,221,183),"sansbold")
    return im

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    items=[("home-b-blue-hour-charcoal-gold.png","HOME B · BLUE HOUR ATELIER",home_b()),("gallery-b-constellations-charcoal-gold.png","GALLERY B · CONSTELLATIONS",gallery_b()),("detail-c-story-charcoal-gold.png","DETAIL C · PAINTING & STORY",detail_c())]
    for name,_,im in items: im.save(OUT/name,optimize=True)
    cw,ch,pad,head=620,388,24,44
    board=Image.new("RGB",(pad+cw+pad,2*pad+3*(ch+head+pad)),(9,8,7)); d=ImageDraw.Draw(board)
    for i,(name,tag,im) in enumerate(items):
        y=pad+i*(ch+head+pad); d.text((pad,y),tag,font=font(13,"sansbold"),fill=GOLD)
        board.paste(im.resize((cw,ch),Image.Resampling.LANCZOS),(pad,y+head))
        d.rectangle((pad,y+head,pad+cw-1,y+head+ch-1),outline=GOLD_DARK,width=1)
    board.save(Path(__file__).resolve().parent/"selected-dark-gold-examples.png",optimize=True)

if __name__=="__main__": main()
