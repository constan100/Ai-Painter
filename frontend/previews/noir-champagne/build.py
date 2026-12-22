from pathlib import Path
HDR = Path("_hdr.txt").read_text(encoding="utf-8")
def hdr(active):
    h = HDR
    if active == "gallery":
        h = h.replace('<span class="on">Studio</span><span>Gallery</span>', '<span>Studio</span><span class="on">Gallery</span>')
    return h
FOOT = '<footer><span>Nocturne · Painter Studio</span><span>Local creative workflow</span></footer>'
def page(name, body, extra_css="", active="studio"):
    html = ('<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="theme.css"><style>' + extra_css +
            '</style></head><body><div class="wrap">' + hdr(active) + body + FOOT + '</div></body></html>')
    Path(name).write_text(html, encoding="utf-8")

ART = {
 "sail": ("The Silver Sea", "sail"), "ball": ("The Solitary Dance of Moonbeams", "ballroom"),
 "b1": ("The Amber Arch Bookstore", "book1"), "b2": ("The Lantern of Pages", "book2"),
 "b3": ("The Midnight Reader's Haven", "book3"), "path": ("The Wanderer's Amber Way", "path"),
 "garden": ("The Amber Oasis", "garden"), "wind": ("The Sower's Late Bloom", "windmill"),
 "train": ("The Overgrown Platform", "train"), "stairs": ("The Cloud Stairway", "stairs"),
}
def bg(k): return "background-image:url(art/%s.jpg)" % ART[k][1]
def recent(keys):
    out = '<div style="display:grid;grid-template-columns:repeat(3,1fr);gap:20px">'
    for k in keys:
        out += ('<div class="card" style="display:flex"><div class="img" style="width:150px;height:120px;%s"></div>'
                '<div style="padding:16px 18px"><div style="font:400 19px/1.2 \'Playfair Display\',serif">%s</div>'
                '<div class="muted" style="font-size:13px;margin-top:8px;font-style:italic">expressive painterly oil study · 1600 × 1216</div>'
                '<div class="eyebrow" style="margin-top:12px;font-size:10px">Explore study ↗</div></div></div>') % (bg(k), ART[k][0])
    return out + '</div>'

FORM_FIELDS = ('<div class="field"><label>Your vision</label><div class="in">An old stone bridge, lost in moonlit mist…</div></div>'
  '<div class="field" style="margin-top:26px"><label>Painting style</label><div class="in" style="font-style:normal;color:var(--ivory)">expressive painterly oil study <span style="float:right;color:var(--muted)">⌄</span></div></div>'
  '<div style="margin-top:26px"><div class="field"><label>Composition</label></div><div style="display:flex;gap:26px;font-size:15px;color:var(--muted)">'
  '<span style="color:var(--gold);border-bottom:.5px solid var(--gold);padding-bottom:3px">Auto</span><span>Landscape</span><span>Portrait</span><span>Square</span></div></div>')

# ---------- HOME 1: split hero ----------
page("home-1.html", '''
<section style="margin-top:36px;position:relative;height:560px;border:.5px solid var(--line);overflow:hidden">
  <div class="img" style="position:absolute;inset:0;%s;filter:brightness(.62) saturate(.8)"></div>
  <div style="position:absolute;inset:0;background:linear-gradient(90deg,rgba(12,11,10,.92) 0%%,rgba(12,11,10,.35) 60%%,rgba(12,11,10,.75) 100%%)"></div>
  <div style="position:absolute;left:64px;top:128px;width:430px"><div class="eyebrow">A canvas in the quiet hours</div>
    <h1 style="font-size:78px;line-height:1.02;margin-top:22px">Follow the <em>blue hour.</em></h1>
    <p style="color:var(--soft);margin-top:24px;font-size:19px;font-style:italic">Gather a few traces of inspiration.<br>Let the scene find its own direction.</p></div>
  <div class="card" style="position:absolute;right:48px;top:48px;width:400px;padding:34px 34px 30px;background:rgba(21,20,18,.94)">
    <div class="eyebrow" style="margin-bottom:10px">Start a new painting</div>
    <h2 style="font-size:28px;margin-bottom:26px">Describe your scene</h2>''' % bg("sail") + FORM_FIELDS + '''
    <div style="margin-top:30px;display:flex;align-items:center;justify-content:space-between"><span class="btn">Begin with a spark</span><span class="muted" style="font-style:italic;font-size:13px">A little patience.</span></div></div>
</section>
<section style="margin-top:64px"><div style="display:flex;justify-content:space-between;align-items:end;margin-bottom:22px"><div><div class="eyebrow">Collected in the studio</div><h2 style="font-size:34px;margin-top:8px">Recent paintings</h2></div><span class="eyebrow" style="font-size:11px">Enter the gallery ↗</span></div>
''' + recent(["ball","b1","b2"]) + '</section>')

# ---------- HOME 2: centered statement ----------
page("home-2.html", '''
<section style="text-align:center;padding:96px 0 56px">
  <div class="eyebrow">A canvas in the quiet hours</div>
  <h1 style="font-size:104px;line-height:1;margin:28px 0 26px">Follow the <em>blue hour.</em></h1>
  <p style="color:var(--soft);font-size:21px;font-style:italic">Gather a few traces of inspiration. Let the scene find its own direction.</p>
  <div style="width:760px;margin:60px auto 0;text-align:left">
    <div class="field"><label>Your vision</label><div class="in" style="font-size:24px;padding-bottom:16px">An old stone bridge, lost in moonlit mist…</div></div>
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:40px;margin-top:34px">
      <div class="field"><label>Painting style</label><div class="in" style="font-style:normal;color:var(--ivory)">expressive painterly oil study <span style="float:right;color:var(--muted)">⌄</span></div></div>
      <div class="field"><label>Composition</label><div style="display:flex;gap:24px;font-size:16px;color:var(--muted);padding-top:6px"><span style="color:var(--gold);border-bottom:.5px solid var(--gold);padding-bottom:3px">Auto</span><span>Landscape</span><span>Portrait</span><span>Square</span></div></div></div>
    <div style="text-align:center;margin-top:50px"><span class="btn" style="padding:16px 44px">Begin with a spark</span></div></div>
</section>
<section style="border-top:.5px solid var(--line);padding-top:44px"><div style="display:flex;justify-content:space-between;margin-bottom:20px"><div class="eyebrow">Recent paintings</div><div class="eyebrow">Enter the gallery ↗</div></div>
<div style="display:grid;grid-template-columns:repeat(4,1fr);gap:16px">''' +
  ''.join('<div><div class="img" style="height:210px;%s"></div><div style="font:400 16px \'Playfair Display\',serif;margin-top:12px">%s</div><div class="muted" style="font-size:12px;letter-spacing:.2em;text-transform:uppercase;margin-top:4px">Completed</div></div>' % (bg(k), ART[k][0]) for k in ["ball","b1","b2","path"]) + '</div></section>')

# ---------- HOME 3: editorial ----------
page("home-3.html", '''
<section style="display:grid;grid-template-columns:1fr 470px;gap:80px;margin-top:64px;align-items:start">
  <div><div class="eyebrow">A canvas in the quiet hours</div>
    <h1 style="font-size:84px;line-height:1.02;margin:24px 0 22px">Follow the<br><em>blue hour.</em></h1>
    <p style="color:var(--soft);font-size:20px;font-style:italic;max-width:440px">Gather a few traces of inspiration. Let the scene find its own direction.</p>
    <div style="margin-top:56px;border-top:.5px solid var(--line);padding-top:38px"><div class="eyebrow" style="margin-bottom:26px">01 &nbsp; Describe your scene</div>''' + FORM_FIELDS + '''
    <div style="margin-top:38px"><span class="btn solid">Begin with a spark</span></div></div></div>
  <div><div style="border:.5px solid var(--gold);padding:14px"><div class="img" style="height:640px;%s"></div></div>
    <div style="display:flex;justify-content:space-between;margin-top:14px;font-size:13px;color:var(--muted);letter-spacing:.2em;text-transform:uppercase"><span>Plate I</span><span>The Sower's Late Bloom</span></div></div>
</section>
<section style="margin-top:70px;border-top:.5px solid var(--line)">''' % bg("wind") +
  ''.join('<div style="display:grid;grid-template-columns:70px 1fr 220px 120px;align-items:center;padding:20px 0;border-bottom:.5px solid var(--line)"><span class="muted" style="font:italic 400 18px \'Playfair Display\',serif">0%d</span><span style="font:400 24px \'Playfair Display\',serif">%s</span><span class="muted" style="font-style:italic">expressive painterly oil study</span><span class="eyebrow" style="text-align:right;font-size:10px">Explore ↗</span></div>' % (i+1, ART[k][0]) for i,k in enumerate(["ball","b1","b2"])) + '</section>')

# ---------- GALLERY 1: grid ----------
def gal_head(title="Constellations of Work"):
    return ('<section style="display:flex;justify-content:space-between;align-items:end;margin-top:56px"><div><div class="eyebrow">The collection · 46 studies</div>'
      '<h1 style="font-size:64px;margin-top:14px">%s</h1><p class="muted" style="font-style:italic;font-size:19px;margin-top:8px">Find a world to wander into.</p></div>'
      '<div class="field" style="width:280px"><div class="in" style="font-size:15px">⌕ &nbsp;Search the collection…</div></div></section>'
      '<div style="display:flex;justify-content:space-between;margin-top:34px;border-top:.5px solid var(--line);border-bottom:.5px solid var(--line);padding:16px 0;font-size:12px;letter-spacing:.24em;text-transform:uppercase;color:var(--muted)">'
      '<div style="display:flex;gap:34px"><span style="color:var(--gold)">All scenes</span><span>Completed</span><span>Partial</span><span>Failed</span></div><span>46 paintings</span></div>') % title
keys6 = ["ball","b1","b2","b3","path","garden"]
page("gallery-1.html", gal_head() + '<section style="display:grid;grid-template-columns:repeat(3,1fr);gap:28px 24px;margin-top:34px">' +
  ''.join('<div><div class="img" style="height:240px;%s;position:relative"><span class="tag" style="position:absolute;left:12px;top:12px">Landscape</span></div><div style="display:flex;justify-content:space-between;align-items:center;margin-top:14px"><div style="font:400 20px \'Playfair Display\',serif">%s</div><span class="status">Completed</span></div><div class="muted" style="font-size:14px;font-style:italic;margin-top:3px">expressive painterly oil study · 1600 × 1216</div></div>' % (bg(k), ART[k][0]) for k in keys6) + '</section>', active="gallery")

# ---------- GALLERY 2: index + feature ----------
idx = ["ball","b1","b2","b3","path","garden","wind","train","stairs","sail"]
page("gallery-2.html", gal_head("The Collection") .split('<div style="display:flex;justify-content:space-between;margin-top:34px')[0] +
  '<section style="display:grid;grid-template-columns:380px 1fr;gap:56px;margin-top:44px"><div style="border-top:.5px solid var(--line)">' +
  ''.join('<div style="display:flex;gap:18px;align-items:baseline;padding:15px 0;border-bottom:.5px solid var(--line);%s"><span style="font:italic 400 15px \'Playfair Display\',serif;color:%s;width:28px">%02d</span><span style="font:400 19px \'Playfair Display\',serif;color:%s">%s</span></div>' % ('padding-left:14px;border-left:1px solid var(--gold)' if i==0 else '', 'var(--gold)' if i==0 else 'var(--muted)', i+1, 'var(--ivory)' if i==0 else 'var(--soft)', ART[k][0]) for i,k in enumerate(idx)) +
  '</div><div><div style="border:.5px solid var(--line);padding:12px"><div class="img" style="height:560px;%s"></div></div>' % bg("ball") +
  '<div style="display:flex;justify-content:space-between;align-items:end;margin-top:18px"><div><div style="font:400 28px \'Playfair Display\',serif">The Solitary Dance of Moonbeams</div><div class="muted" style="font-style:italic;margin-top:4px">expressive painterly oil study · 1600 × 1216 · seed 1615130695</div></div><span class="btn">Open study</span></div></div></section>', active="gallery")

# ---------- GALLERY 3: mosaic ----------
page("gallery-3.html", gal_head("Constellations") + '''<section style="display:grid;grid-template-columns:repeat(4,1fr);grid-auto-rows:220px;gap:6px;margin-top:34px">
''' + ''.join(('<div class="img" style="%s;%s;position:relative"><div style="position:absolute;inset:auto 0 0 0;padding:34px 18px 14px;background:linear-gradient(transparent,rgba(12,11,10,.9))"><div style="font:400 19px \'Playfair Display\',serif">%s</div><div class="eyebrow" style="font-size:10px;margin-top:4px">%02d · Completed</div></div></div>' % (bg(k), span, ART[k][0], i+1)) for i,(k,span) in enumerate([("ball","grid-column:span 2;grid-row:span 2"),("b1",""),("wind","grid-row:span 2"),("b2",""),("path","grid-column:span 2"),("garden",""),("b3",""),("train","grid-column:span 2"),("stairs",""),("sail","")])) + '</section>', active="gallery")

# ---------- DETAIL 1: classic ----------
BOARD = ('<section class="card" style="margin-top:28px;padding:26px 30px"><div class="eyebrow">Collected before the painting</div><h3 style="font-size:26px;margin:6px 0 18px">Inspiration board</h3><div style="display:flex;gap:16px">' +
  ''.join('<div><div class="img" style="width:170px;height:118px;%s"></div><div class="muted" style="font-size:12px;margin-top:8px;font-style:italic">%s</div></div>' % (bg(k), t) for k,t in [("b1","Snowy lane at dusk"),("stairs","Stairway in the hills"),("train","Train in a wildflower field")]) + '</div></section>')
DESC = "An expressive painterly oil study of a vast, empty ballroom with high vaulted ceilings and gold-leaf accents. A singular pool of brilliant silvery moonlight rests on the polished floor, reflecting like a still pond."
SPECS = lambda: ''.join('<div style="display:flex;justify-content:space-between;padding:11px 0;border-bottom:.5px solid var(--line);font-size:15px"><span class="muted" style="letter-spacing:.2em;text-transform:uppercase;font-size:11px;padding-top:3px">%s</span><span>%s</span></div>' % kv for kv in [("Style","expressive painterly oil study"),("Canvas","1600 × 1216 px"),("Status","Completed"),("Seed","1615130695")])
page("detail-1.html", '''<div class="muted eyebrow" style="margin:34px 0 20px;color:var(--muted)">← Back to gallery</div>
<section style="display:grid;grid-template-columns:1fr 360px;border:.5px solid var(--line)">
  <div style="padding:14px;border-right:.5px solid var(--line)"><div class="img" style="height:600px;%s"></div></div>
  <div style="padding:34px 30px"><div class="eyebrow">Painting / concept_1</div><h1 style="font-size:38px;line-height:1.12;margin:14px 0 18px">The Solitary Dance of Moonbeams</h1>
  <div style="width:46px;height:1px;background:var(--gold);margin-bottom:18px"></div><p style="color:var(--soft);font-size:16px">%s</p><div style="margin-top:22px">''' % (bg("ball"), DESC) + SPECS() + '''</div>
  <div style="display:flex;gap:12px;margin-top:28px"><span class="btn solid" style="padding:12px 18px">Download ↓</span><span class="btn" style="padding:12px 18px">Re-roll ↗</span></div></div>
</section>''' + BOARD, active="gallery")

# ---------- DETAIL 2: cinema ----------
page("detail-2.html", '''<div class="eyebrow" style="margin:34px 0 20px;color:var(--muted)">← Back to gallery</div>
<section style="border:.5px solid var(--line);padding:14px"><div class="img" style="height:680px;%s"></div>
  <div style="display:flex;justify-content:space-between;padding:14px 4px 2px" class="eyebrow"><span style="color:var(--muted)">Nocturne · Study concept_1</span><span style="color:var(--muted)">Expressive painterly oil study</span></div></section>
<section style="display:grid;grid-template-columns:1.25fr 1fr 220px;gap:60px;margin-top:44px;align-items:start">
  <div><div class="eyebrow">Painting / concept_1</div><h1 style="font-size:46px;line-height:1.1;margin:14px 0 18px">The Solitary Dance of <em>Moonbeams</em></h1><p style="color:var(--soft);font-size:17px">%s</p></div>
  <div style="border-top:.5px solid var(--line)">''' % (bg("ball"), DESC) + SPECS() + '''</div>
  <div style="display:flex;flex-direction:column;gap:12px"><span class="btn solid" style="text-align:center">Download ↓</span><span class="btn" style="text-align:center">Create a re-roll ↗</span><span class="muted" style="font-size:13px;font-style:italic;text-align:center;margin-top:6px">Run files and contact sheets +</span></div>
</section>''' + BOARD, active="gallery")

# ---------- DETAIL 3: gallery wall ----------
page("detail-3.html", '''<div class="eyebrow" style="margin:34px 0 0;color:var(--muted)">← Back to gallery</div>
<section style="text-align:center;padding:50px 0 0"><div class="eyebrow">Plate 01 · concept_1</div>
  <div style="width:860px;margin:36px auto 0;border:.5px solid var(--gold);padding:30px"><div style="border:.5px solid var(--line);padding:10px"><div class="img" style="height:560px;%s"></div></div></div>
  <h1 style="font-size:50px;margin:44px 0 10px">The Solitary Dance of <em>Moonbeams</em></h1>
  <p class="muted" style="font-style:italic;font-size:19px">expressive painterly oil study · 1600 × 1216 · completed</p>
  <p style="color:var(--soft);width:640px;margin:22px auto 0;font-size:17px">%s</p>
  <div style="display:flex;justify-content:center;gap:0;margin:36px auto 0;width:760px;border-top:.5px solid var(--line);border-bottom:.5px solid var(--line)">''' % (bg("ball"), DESC) +
  ''.join('<div style="flex:1;padding:18px 0;%s"><div class="eyebrow" style="color:var(--muted);font-size:10px">%s</div><div style="margin-top:4px">%s</div></div>' % ('border-left:.5px solid var(--line)' if i else '', a, b) for i,(a,b) in enumerate([("Style","Painterly oil"),("Canvas","1600 × 1216"),("Seed","1615130695"),("Status","Completed")])) + '''</div>
  <div style="margin-top:34px;display:flex;gap:16px;justify-content:center"><span class="btn solid">Download painting ↓</span><span class="btn">Create a re-roll ↗</span></div></section>''' + BOARD, active="gallery")

# ---------- PROGRESS cards ----------
def prog(name, card):
    html = ('<!doctype html><html><head><meta charset="utf-8"><link rel="stylesheet" href="theme.css"><style>body{width:1000px;height:760px;position:relative;overflow:hidden}'
            '.back{position:absolute;inset:0;background:url(art/path.jpg) center/cover;filter:brightness(.28) saturate(.6)}.back2{position:absolute;inset:0;background:rgba(12,11,10,.55)}'
            '.stage{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%)}</style></head><body><div class="back"></div><div class="back2"></div><div class="stage">' + card + '</div></body></html>')
    Path(name).write_text(html, encoding="utf-8")
STEPS = ["Explore ideas","Analyze visuals","Compose scene","Paint details","Finalize"]
prog("progress-1.html", '''<div class="card" style="width:560px;padding:34px 36px 30px;background:rgba(21,20,18,.96)">
 <div style="display:flex;justify-content:space-between"><span class="eyebrow">Painting in progress</span><span class="eyebrow" style="color:var(--muted)">● Live</span></div>
 <h2 style="font-size:34px;margin:14px 0 6px">Creating your masterpiece…</h2><p class="muted" style="font-style:italic;font-size:17px">A small sailboat crosses a silver sea while gulls follow the wind.</p>
 <div style="position:relative;margin:36px 0 10px;height:14px"><div style="position:absolute;left:6px;right:6px;top:6px;height:.5px;background:var(--line)"></div><div style="position:absolute;left:6px;top:5.5px;width:30%;height:1px;background:var(--gold)"></div>
  <div style="display:flex;justify-content:space-between;position:absolute;inset:0">''' + ''.join('<i style="width:13px;height:13px;border-radius:50%%;border:.5px solid %s;background:%s"></i>' % ('var(--gold)' if i<2 else 'var(--line)', 'var(--gold)' if i<1 else ('var(--card)')) for i in range(5)) + '''</div></div>
 <div style="display:flex;justify-content:space-between;font-size:12px;letter-spacing:.06em;color:var(--muted)">''' + ''.join('<span style="%s;width:20%%;text-align:center">%s</span>' % ('color:var(--gold)' if i==1 else '', s) for i,s in enumerate(STEPS)) + '''</div>
 <div style="border:.5px solid var(--line);height:170px;margin-top:26px;display:flex;align-items:center;justify-content:center;flex-direction:column;gap:14px"><svg width="120" height="30" viewBox="0 0 120 30" fill="none" stroke="#C9B58A" stroke-width=".8"><path d="M2 20C20 2 34 2 52 15S92 28 118 8" stroke-dasharray="3 5"/><circle cx="60" cy="15" r="3" fill="#C9B58A"/></svg><span class="muted" style="font-style:italic">Analyzing the visual atmosphere…</span></div>
 <div style="display:flex;justify-content:space-between;align-items:center;margin-top:24px"><span class="muted" style="font-size:13px;letter-spacing:.2em;text-transform:uppercase">Step 2 of 5 · 31%%</span><span class="btn" style="padding:9px 18px;font-size:11px">Stop painting</span></div></div>'''.replace('%%','%'))
prog("progress-2.html", '''<div class="card" style="width:520px;padding:40px 40px 32px;text-align:center;background:rgba(21,20,18,.96)">
 <span class="eyebrow">Painting in progress</span>
 <div style="position:relative;width:240px;height:240px;margin:30px auto 20px"><svg viewBox="0 0 240 240" width="240" height="240" style="transform:rotate(-90deg)"><circle cx="120" cy="120" r="108" fill="none" stroke="#2A2724" stroke-width="1"/><circle cx="120" cy="120" r="108" fill="none" stroke="#C9B58A" stroke-width="1.5" stroke-linecap="round" stroke-dasharray="679" stroke-dashoffset="285"/><circle cx="228" cy="120" r="4" fill="#C9B58A" transform="rotate(209 120 120)"/></svg>
  <div style="position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center"><div style="font:400 64px 'Playfair Display',serif;line-height:1">58<span style="font-size:26px;color:var(--gold)">%</span></div><div class="eyebrow" style="margin-top:10px;font-size:10px">Compose scene</div></div></div>
 <h2 style="font-size:28px">Building the <em>scene</em></h2><p class="muted" style="font-style:italic;margin-top:6px">A small sailboat crosses a silver sea.</p>
 <div style="display:flex;justify-content:center;gap:22px;font-size:11px;letter-spacing:.2em;text-transform:uppercase;color:var(--muted);margin:26px 0 24px">''' + ''.join('<span style="%s">%s</span>' % ('color:var(--gold)' if i==2 else ('color:var(--soft)' if i<2 else ''), s.split()[0]) for i,s in enumerate(STEPS)) + '''</div>
 <span class="btn" style="padding:10px 22px;font-size:11px">Stop painting</span></div>''')
prog("progress-3.html", '''<div class="card" style="width:760px;display:grid;grid-template-columns:330px 1fr;background:rgba(21,20,18,.96)">
 <div style="position:relative;border-right:.5px solid var(--line);padding:16px"><div style="position:relative;height:420px;overflow:hidden"><div class="img" style="position:absolute;inset:0;background-image:url(art/sail.jpg)"></div><div style="position:absolute;left:0;right:0;top:0;height:58%;background:transparent"></div><div style="position:absolute;left:0;right:0;top:58%;bottom:0;background:#0C0B0A;opacity:.94"></div><div style="position:absolute;left:0;right:0;top:58%;height:1px;background:var(--gold)"></div></div>
  <div style="display:flex;justify-content:space-between;margin-top:14px" class="eyebrow"><span style="font-size:10px">Live canvas</span><span style="font-size:10px;color:var(--muted)">58%</span></div></div>
 <div style="padding:30px 34px"><span class="eyebrow">Painting in progress</span><h2 style="font-size:30px;margin:12px 0 22px">Your painting is <em>taking shape</em></h2>
  ''' + ''.join('<div style="display:flex;align-items:center;gap:16px;padding:12px 0;border-bottom:.5px solid var(--line);%s"><span style="width:18px;height:18px;border-radius:50%%;border:.5px solid %s;display:flex;align-items:center;justify-content:center;font-size:11px;color:var(--gold);%s">%s</span><span style="font:400 18px \'Playfair Display\',serif;color:%s">%s</span><span class="muted" style="margin-left:auto;font-size:12px;letter-spacing:.18em;text-transform:uppercase">%s</span></div>' % ('', 'var(--gold)' if i<=2 else 'var(--line)', 'background:rgba(201,181,138,.12)' if i==2 else '', '✓' if i<2 else ('' if i>2 else '•'), 'var(--ivory)' if i<=2 else 'var(--muted)', s, 'Done' if i<2 else ('Now' if i==2 else '')) for i,s in enumerate(STEPS)).replace('%%','%') + '''
  <div style="margin-top:24px;text-align:right"><span class="btn" style="padding:9px 18px;font-size:11px">Stop painting</span></div></div></div>''')
print("built")
