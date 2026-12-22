from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any


def _e(value: object) -> str:
    return html.escape(str(value), quote=True)


_ASSET_TYPES = {
    "nocturne-logo.svg": "image/svg+xml",
    "nocturne-favicon.svg": "image/svg+xml",
    "nocturne-favicon.png": "image/png",
}


def asset(name: str) -> tuple[str, bytes] | None:
    content_type = _ASSET_TYPES.get(name)
    if content_type is None:
        return None
    try:
        return content_type, (Path(__file__).with_name("assets") / name).read_bytes()
    except OSError:
        return None


COMMON_CSS = r"""
:root { --ink:#f3ebdd; --muted:#b6a891; --dim:#786c5a; --gold:#d8ae70; --gold2:#f0d09a; --line:rgba(227,190,131,.20); --black:#080706; }
* { box-sizing:border-box; }
body { margin:0; color:var(--ink); background:var(--black); font-family:"Segoe UI",Arial,sans-serif; -webkit-font-smoothing:antialiased; }
a { color:inherit; text-decoration:none; }
button,input,select,textarea { font:inherit; }
button { cursor:pointer; }
.page { max-width:1600px; margin:0 auto; padding:0 42px 20px; }
.top { height:80px; display:flex; align-items:center; justify-content:space-between; gap:20px; border-bottom:1px solid rgba(227,190,131,.17); }
.brand { display:flex; align-items:baseline; gap:13px; }
.brand-name { font-family:Georgia,"Times New Roman",serif; font-size:22px; letter-spacing:.25em; color:var(--gold2); }
.brand-sub { font-size:9px; letter-spacing:.28em; color:#9d8b74; text-transform:uppercase; padding-left:13px; border-left:1px solid rgba(230,199,146,.27); }
nav { display:flex; align-items:center; gap:31px; font-size:10px; letter-spacing:.17em; text-transform:uppercase; }
nav a { color:#a99b86; } nav a:hover { color:var(--gold2); } nav a.active { color:var(--gold2); border-bottom:1px solid var(--gold); padding-bottom:6px; }
.nav-engine { color:#786b57; font-size:8px; letter-spacing:.12em; padding-left:16px; border-left:1px solid rgba(230,199,146,.19); max-width:250px; overflow:hidden; white-space:nowrap; text-overflow:ellipsis; }
.btn { display:inline-flex; align-items:center; justify-content:center; gap:6px; border-radius:1px; padding:10px 14px; font-size:9px; letter-spacing:.11em; text-transform:uppercase; font-weight:650; cursor:pointer; white-space:nowrap; transition:filter .15s, border-color .15s; }
.btn:hover { filter:brightness(1.1); }
.btn.gold { color:#1d160a; background:linear-gradient(105deg,var(--gold2),#c49756); border:0; box-shadow:0 8px 23px rgba(203,161,99,.13); }
.btn.outline { color:#d8c9b1; border:1px solid var(--line); background:rgba(10,9,7,.45); }
.btn.plain { color:#9f9078; border:1px solid rgba(227,190,131,.13); background:transparent; }
.btn.danger { color:#ffc2b4; border:1px solid rgba(190,95,78,.35); background:rgba(94,38,31,.45); }
.btn:disabled { opacity:.4; cursor:not-allowed; }
.pill { display:inline-flex; align-items:center; gap:6px; border:1px solid rgba(216,174,112,.30); border-radius:100px; padding:4px 9px; font-size:8px; line-height:1.2; letter-spacing:.11em; text-transform:uppercase; color:var(--gold2); white-space:nowrap; }
.pill.completed { color:#a5f2df; border-color:rgba(125,230,207,.35); background:rgba(32,104,88,.15); }
.pill.partial { color:#f0d09a; border-color:rgba(216,174,112,.40); background:rgba(105,76,36,.14); }
.pill.failed, .pill.stopped { color:#ffc2b4; border-color:rgba(190,95,78,.38); background:rgba(94,38,31,.2); }
.pill.running::before { content:"●"; font-size:6px; }
.footer { display:flex; justify-content:space-between; color:#6d604e; font-size:9px; letter-spacing:.14em; text-transform:uppercase; border-top:1px solid rgba(227,190,131,.12); margin-top:15px; padding-top:12px; }
.empty-state { color:#9e8e77; border:1px solid var(--line); padding:24px; text-align:center; font-family:Georgia,serif; font-style:italic; }
"""


STUDIO_CSS = COMMON_CSS + r"""
.hero { height:662px; position:relative; overflow:hidden; background:#16130f; }
.hero > img.bg { position:absolute; inset:0; width:100%; height:100%; object-fit:cover; object-position:center 48%; opacity:.9; filter:saturate(.9) contrast(1.04); }
.hero::before { content:""; position:absolute; inset:0; z-index:1; background:linear-gradient(90deg,rgba(7,6,5,.98) 0%,rgba(7,6,5,.91) 24%,rgba(7,6,5,.60) 48%,rgba(7,6,5,.12) 72%,rgba(7,6,5,.22) 100%),linear-gradient(0deg,rgba(7,6,5,.93) 0%,transparent 39%,rgba(7,6,5,.23) 100%); }
.hero::after { content:""; position:absolute; inset:0; z-index:1; opacity:.17; background-image:radial-gradient(#fff .5px,transparent .5px); background-size:4px 4px; pointer-events:none; }
.hero .top { position:absolute; z-index:3; left:0; right:0; top:0; padding:0 42px; margin:0; max-width:none; }
.hero-content { position:relative; z-index:3; padding:106px 43px 0; width:720px; max-width:calc(100% - 86px); }
.eyebrow { display:flex; align-items:center; gap:11px; color:var(--gold); font-size:9px; letter-spacing:.28em; text-transform:uppercase; font-weight:650; }
.eyebrow::before { content:""; width:34px; height:1px; background:var(--gold); }
.hero h1 { font-family:Georgia,"Times New Roman",serif; font-weight:400; font-size:64px; line-height:1.03; letter-spacing:-.038em; margin:19px 0 12px; }
.hero h1 em { color:var(--gold2); font-weight:400; }
.lead { color:#b8ab97; font-size:13px; line-height:1.75; max-width:470px; margin:0 0 17px; }
.compose { width:640px; max-width:100%; padding:18px 20px 15px; background:rgba(12,10,8,.60); border:1px solid var(--line); border-radius:2px; backdrop-filter:blur(13px); box-shadow:0 24px 70px rgba(0,0,0,.32); }
.subject { width:100%; background:transparent; border:0; border-bottom:1px solid var(--line); color:#f5e8d2; font-family:Georgia,serif; font-size:21px; line-height:1.3; padding:4px 0 11px; height:43px; resize:none; outline:0; }
.subject::placeholder { color:#887b68; }
.form-row { display:grid; grid-template-columns:1.22fr .74fr .55fr .62fr .55fr; gap:9px; margin-top:12px; }
.field label { display:block; color:#8e806e; font-size:8px; letter-spacing:.17em; text-transform:uppercase; margin-bottom:5px; }
select, input[type=number] { width:100%; background:rgba(9,8,7,.67); border:1px solid var(--line); border-radius:1px; color:#dfd4c1; padding:7px 7px; font-size:10px; outline:0; }
select:focus, input:focus, .subject:focus { border-color:rgba(216,174,112,.55); }
.source-row { display:flex; flex-wrap:wrap; gap:5px; margin-top:11px; }
.source-chip { position:relative; display:inline-flex; align-items:center; border:1px solid rgba(230,199,146,.18); border-radius:100px; padding:4px 8px; color:#81745e; font-size:8px; letter-spacing:.06em; text-transform:uppercase; cursor:pointer; user-select:none; }
.source-chip input { position:absolute; opacity:0; pointer-events:none; width:1px; height:1px; }
.source-chip.on { color:var(--gold2); border-color:rgba(217,178,118,.48); background:rgba(217,178,118,.08); }
.source-chip.on::before { content:"◆ "; font-size:5px; }
.actions { display:flex; align-items:center; gap:12px; margin-top:14px; }
.note { color:#80715d; font-family:Georgia,serif; font-size:10px; font-style:italic; margin-left:auto; }
.form-error { min-height:16px; margin-top:8px; color:#ffb09b; font-size:10px; line-height:1.4; }
.now-playing { position:absolute; right:42px; bottom:33px; z-index:4; width:390px; background:rgba(10,9,8,.74); border:1px solid var(--line); border-radius:2px; padding:12px; display:flex; gap:12px; backdrop-filter:blur(16px); box-shadow:0 18px 45px rgba(0,0,0,.29); }
.now-media { width:96px; flex:0 0 96px; }
.now-media img, .now-placeholder { width:95px; height:98px; object-fit:cover; display:grid; place-items:center; border:1px solid rgba(228,194,141,.20); background:radial-gradient(circle at 50% 40%,rgba(217,178,118,.18),rgba(16,13,10,.8)); color:var(--gold2); font-size:23px; }
.now-copy { flex:1; min-width:0; }
.now-label { color:var(--gold); font-size:8px; letter-spacing:.19em; text-transform:uppercase; margin-bottom:5px; }
.now-copy h3 { font-family:Georgia,serif; font-weight:400; font-size:18px; line-height:1.1; margin:0 0 4px; overflow-wrap:anywhere; }
.now-copy p { color:#a79985; font-size:9px; margin:0 0 8px; line-height:1.4; }
.mini-stages { display:flex; gap:3px; margin-bottom:5px; }
.mini-stages span { height:2px; flex:1; background:rgba(220,190,140,.18); } .mini-stages span.done { background:var(--gold); } .mini-stages span.now { background:var(--gold2); }
.now-event { color:#897b67; font-size:8px; line-height:1.35; margin:5px 0 7px; overflow-wrap:anywhere; }
.now-actions { display:flex; gap:5px; flex-wrap:wrap; align-items:center; }
.now-actions .btn { padding:5px 7px; font-size:7px; letter-spacing:.09em; }
.now-idle { display:flex; gap:13px; align-items:center; width:100%; }
.now-orb { width:48px; height:48px; flex:0 0 48px; border:1px solid rgba(216,174,112,.33); border-radius:50%; display:grid; place-items:center; color:var(--gold2); font-family:Georgia,serif; font-size:19px; background:radial-gradient(circle at 38% 32%,rgba(241,209,154,.28),rgba(52,37,20,.35) 58%,rgba(10,9,7,.5)); }
.now-idle h3 { margin:0 0 3px; font-family:Georgia,serif; font-weight:400; font-size:18px; } .now-idle p { margin:0 0 4px; color:#9f9078; font-size:9px; line-height:1.4; } .now-idle a { color:var(--gold2); font-size:8px; letter-spacing:.1em; text-transform:uppercase; }
.archive { padding:25px 42px 20px; background:radial-gradient(1000px 420px at 50% 0%,#16130f 0,#080706 78%); }
.archive-head { display:flex; justify-content:space-between; align-items:flex-end; margin-bottom:15px; }
.archive-head h2 { font-family:Georgia,serif; font-weight:400; font-size:27px; margin:0; letter-spacing:-.02em; } .archive-head .side { color:#897b67; font-size:9px; letter-spacing:.15em; text-transform:uppercase; } .archive-head a { color:var(--gold); margin-left:15px; }
.works { display:grid; grid-template-columns:1.35fr 1fr 1fr; gap:14px; }
.work { display:grid; grid-template-columns:196px 1fr; min-height:156px; background:#0f0d0b; border:1px solid rgba(230,199,146,.14); border-radius:2px; overflow:hidden; }
.work.big { grid-template-columns:250px 1fr; }
.work-image { display:block; min-height:155px; overflow:hidden; background:#110f0c; }
.work-image img { width:100%; height:100%; object-fit:cover; display:block; min-height:155px; filter:saturate(.9); }
.work-body { padding:15px 15px 12px; display:flex; flex-direction:column; align-items:flex-start; min-width:0; }
.work .style { font-size:8px; color:var(--gold); letter-spacing:.16em; text-transform:uppercase; margin-bottom:6px; }
.work h3 { font-family:Georgia,serif; font-weight:400; font-size:20px; line-height:1.12; margin:0 0 5px; }
.work h3 a:hover { color:var(--gold2); } .work p { font-size:10px; color:#8d806c; line-height:1.55; margin:0 0 9px; }
.work .meta { color:#9e907a; font-size:9px; margin-bottom:10px; line-height:1.45; } .work .link { margin-top:auto; color:var(--gold2); font-size:9px; letter-spacing:.11em; text-transform:uppercase; }
.work .status { font-size:8px; border:1px solid rgba(217,178,118,.38); padding:3px 6px; color:var(--gold2); border-radius:100px; letter-spacing:.1em; text-transform:uppercase; margin-left:auto; }
.work .status.completed { color:#a5f2df; border-color:rgba(125,230,207,.35); } .work .status.partial { color:#f0d09a; }
@media (max-width:1100px) { .works { grid-template-columns:1fr; } .work.big { grid-template-columns:196px 1fr; } }
@media (max-width:760px) { .page { padding:0 18px 20px; } .hero { height:auto; min-height:760px; padding-bottom:260px; } .hero-content { padding:100px 0 0; width:100%; max-width:none; } .hero h1 { font-size:46px; } .hero .top { padding:0 18px; } .form-row { grid-template-columns:1fr 1fr; } .now-playing { right:18px; left:18px; bottom:18px; width:auto; } .archive { padding:22px 18px; } }
"""


GALLERY_CSS = COMMON_CSS + r"""
.intro { display:flex; justify-content:space-between; align-items:flex-end; gap:24px; padding:29px 0 23px; }
.eyebrow { color:var(--gold); font-size:9px; letter-spacing:.27em; text-transform:uppercase; font-weight:650; display:flex; align-items:center; gap:11px; margin-bottom:10px; }
.eyebrow::before { content:""; width:33px; height:1px; background:var(--gold); }
.intro h1 { font-family:Georgia,"Times New Roman",serif; font-weight:400; font-size:54px; line-height:1; letter-spacing:-.035em; margin:0 0 9px; }
.intro h1 em { font-weight:400; color:var(--gold2); }
.intro .lead { color:#a99b86; font-size:12px; line-height:1.6; margin:0; max-width:540px; }
.controls { display:flex; align-items:center; gap:7px; padding-bottom:3px; flex-wrap:wrap; justify-content:flex-end; }
.search { width:215px; border:1px solid var(--line); background:rgba(14,12,10,.7); color:#b8a88e; font-size:10px; padding:9px 11px; border-radius:1px; outline:0; }
.search::placeholder { color:#9c8d76; }
.filter { border:1px solid var(--line); border-radius:100px; padding:7px 10px; color:#a99b86; font-size:9px; letter-spacing:.12em; text-transform:uppercase; background:transparent; }
.filter.on { color:var(--gold2); border-color:rgba(216,174,112,.5); background:rgba(216,174,112,.09); }
.gallery-grid { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:19px 18px; }
.gallery-card { min-width:0; }
.gallery-card .image-wrap { position:relative; overflow:hidden; border:1px solid rgba(227,190,131,.18); background:#12100d; display:block; }
.gallery-card .image-wrap img { width:100%; height:202px; object-fit:cover; display:block; transition:transform .3s; }
.gallery-card:hover .image-wrap img { transform:scale(1.025); }
.gallery-card .image-wrap::after { content:""; position:absolute; inset:0; pointer-events:none; box-shadow:inset 0 0 0 1px rgba(255,240,215,.035),inset 0 0 60px rgba(0,0,0,.18); }
.gallery-card .status { position:absolute; z-index:2; right:10px; top:10px; font-size:8px; text-transform:uppercase; letter-spacing:.12em; border:1px solid rgba(216,174,112,.36); border-radius:100px; padding:4px 7px; background:rgba(9,7,5,.58); color:var(--gold2); backdrop-filter:blur(7px); }
.gallery-card .status.completed { color:#a5f2df; border-color:rgba(125,230,207,.35); }
.gallery-card .body { padding:10px 1px 0; }
.gallery-card h2 { font-family:Georgia,serif; font-weight:400; font-size:20px; line-height:1.12; letter-spacing:-.02em; margin:0 0 5px; }
.gallery-card h2 a:hover { color:var(--gold2); }
.gallery-card .meta { color:#8e7f69; font-size:9px; letter-spacing:.05em; line-height:1.45; margin:0 0 7px; }
.gallery-card .foot { display:flex; justify-content:space-between; align-items:center; color:#9d8d76; font-size:9px; border-top:1px solid rgba(227,190,131,.12); padding-top:7px; gap:8px; }
.gallery-card .foot a { color:var(--gold); font-size:9px; letter-spacing:.1em; text-transform:uppercase; }
.gallery-empty { grid-column:1/-1; }
.gallery-hidden { display:none !important; }
@media (max-width:1100px) { .gallery-grid { grid-template-columns:repeat(3,1fr); } .intro { align-items:flex-start; flex-direction:column; } .controls { justify-content:flex-start; } }
@media (max-width:760px) { .gallery-grid { grid-template-columns:1fr 1fr; } }
"""


DETAIL_CSS = COMMON_CSS + r"""
.crumb { display:flex; align-items:center; justify-content:space-between; padding:13px 0 11px; color:#7e705b; font-size:9px; letter-spacing:.14em; text-transform:uppercase; gap:15px; }
.crumb a { color:var(--gold); }
.concept-tabs { display:flex; gap:7px; flex-wrap:wrap; margin:3px 0 14px; }
.concept-tab { border:1px solid var(--line); border-radius:100px; color:#a99b86; font-size:8px; letter-spacing:.1em; text-transform:uppercase; padding:6px 10px; }
.concept-tab:hover { color:var(--gold2); border-color:rgba(216,174,112,.5); }
.detail-section { margin-bottom:23px; }
.hero { display:grid; grid-template-columns:1.31fr .69fr; gap:28px; align-items:start; }
.painting-frame { position:relative; background:linear-gradient(135deg,#19140e,#0e0b08); border:1px solid rgba(225,185,124,.34); padding:10px; box-shadow:0 26px 65px rgba(0,0,0,.44); }
.painting-frame::before { content:""; position:absolute; inset:4px; border:1px solid rgba(230,196,146,.12); pointer-events:none; z-index:2; }
.painting-frame img { width:100%; height:574px; display:block; object-fit:cover; filter:saturate(.93) contrast(1.015); }
.painting-frame.empty { display:grid; place-items:center; height:574px; color:#9e8e77; font-family:Georgia,serif; font-style:italic; }
.frame-foot { display:flex; justify-content:space-between; align-items:center; padding:10px 3px 1px; color:#8f8069; font-size:9px; letter-spacing:.08em; gap:10px; flex-wrap:wrap; }
.frame-foot .links { display:flex; gap:7px; } .frame-foot a { color:#d9c5a4; border-bottom:1px solid rgba(216,174,112,.28); padding-bottom:2px; }
.info { padding:7px 0 0; min-width:0; }
.eyebrow { display:flex; align-items:center; gap:10px; color:var(--gold); font-size:9px; letter-spacing:.24em; text-transform:uppercase; font-weight:650; margin-bottom:11px; }
.eyebrow::before { content:""; width:31px; height:1px; background:var(--gold); }
.info h1 { font-family:Georgia,"Times New Roman",serif; font-weight:400; font-size:48px; line-height:1.02; letter-spacing:-.037em; margin:0 0 8px; overflow-wrap:anywhere; }
.subtitle { font-family:Georgia,serif; font-size:16px; font-style:italic; color:#c9b99f; line-height:1.35; margin:0 0 17px; }
.meta-grid { display:grid; grid-template-columns:1fr 1fr; gap:0 21px; border-top:1px solid var(--line); margin-bottom:16px; }
.meta { padding:10px 0 9px; border-bottom:1px solid rgba(227,190,131,.13); min-width:0; }
.meta label { display:block; color:#81735f; font-size:8px; letter-spacing:.17em; text-transform:uppercase; margin-bottom:4px; }
.meta b { color:#e5d5b9; font-weight:550; font-size:11px; overflow-wrap:anywhere; }
.meta .dot { color:var(--gold); font-size:8px; margin-right:5px; }
.quote { border-left:1px solid var(--gold); padding:3px 0 3px 15px; margin:0 0 14px; color:#bcae98; font-family:Georgia,serif; font-size:14px; line-height:1.55; font-style:italic; }
.quote small { display:block; margin-top:5px; color:#82735e; font-family:"Segoe UI",Arial,sans-serif; font-size:8px; font-style:normal; letter-spacing:.14em; text-transform:uppercase; }
.actions { display:flex; flex-wrap:wrap; gap:8px; margin:15px 0 13px; }
.idea-line { display:flex; align-items:center; gap:8px; color:#877962; font-size:9px; margin-top:3px; }
.idea-line img { width:30px; height:24px; object-fit:cover; border:1px solid var(--line); display:block; }
.passage { margin-top:17px; padding-top:15px; border-top:1px solid rgba(227,190,131,.13); }
.passage-head { display:flex; justify-content:space-between; align-items:baseline; margin-bottom:9px; gap:12px; }
.passage-head h2 { font-family:Georgia,serif; font-weight:400; font-size:19px; letter-spacing:-.01em; margin:0; } .passage-head .hint { color:#80725e; font-size:9px; letter-spacing:.08em; text-align:right; }
.passage-grid { display:grid; grid-template-columns:1.05fr 1fr .75fr .92fr; gap:12px; }
.stage-card { background:rgba(16,13,10,.78); border:1px solid rgba(227,190,131,.15); padding:10px; min-height:132px; min-width:0; }
.stage-card .label { color:var(--gold); font-size:8px; letter-spacing:.15em; text-transform:uppercase; margin-bottom:7px; }
.thumbs { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:5px; }
.thumbs.grid2 { grid-template-columns:repeat(4,minmax(0,1fr)); }
.thumb-wrap { position:relative; }
.thumb-wrap > a > img { width:100%; height:67px; object-fit:cover; border:1px solid rgba(227,190,131,.16); display:block; }
.thumb-wrap .thumb-dl { position:absolute; right:3px; bottom:3px; width:16px; height:16px; display:grid; place-items:center; color:#1b1308; background:rgba(240,208,154,.94); font:700 10px Consolas,monospace; border-radius:1px; }
.thumb-wrap .thumb-cap { display:block; color:#8b7c66; font-size:7px; line-height:1.25; margin-top:3px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.thumb-wrap.chosen > a > img { border-color:rgba(216,174,112,.7); box-shadow:0 0 0 1px rgba(216,174,112,.2); }
.single-thumb .thumb-wrap > a > img { height:74px; }
.stage-card .note { margin-top:7px; color:#857660; font-size:8px; letter-spacing:.03em; line-height:1.45; }
.stage-card .download { display:inline-block; margin-top:6px; color:var(--gold2); font-size:8px; letter-spacing:.1em; text-transform:uppercase; border-bottom:1px solid rgba(216,174,112,.26); padding-bottom:2px; }
.dl-list { display:flex; flex-direction:column; gap:5px; }
.dl-list a { color:#c4b294; font-size:9px; display:flex; justify-content:space-between; border-bottom:1px solid rgba(227,190,131,.11); padding-bottom:4px; } .dl-list a span { color:var(--gold); }
.variants { margin-top:18px; padding-top:15px; border-top:1px solid rgba(227,190,131,.13); }
.variants-head { display:flex; justify-content:space-between; align-items:baseline; margin-bottom:9px; } .variants-head h2 { font-family:Georgia,serif; font-weight:400; font-size:19px; margin:0; } .variants-head span { color:#80725e; font-size:9px; letter-spacing:.08em; }
.variant-card { border:1px solid rgba(227,190,131,.15); background:rgba(16,13,10,.70); padding:12px; margin-bottom:10px; }
.variant-head { display:flex; justify-content:space-between; align-items:center; gap:10px; margin-bottom:8px; } .variant-head h3 { font-family:Georgia,serif; font-weight:400; font-size:18px; margin:0; } .variant-meta { color:#8e7f69; font-size:8px; margin-top:3px; }
.variant-thumbs { display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:7px; } .variant-thumbs .thumb-wrap > a > img { height:82px; }
.variant-error { color:#ffb09b; font-size:10px; margin:7px 0; }
.form-error { color:#ffb09b; font-size:11px; margin-top:8px; min-height:16px; }
.empty-state { margin:18px 0; }
.page-footer { display:flex; justify-content:space-between; color:#6d604e; font-size:9px; letter-spacing:.14em; text-transform:uppercase; border-top:1px solid rgba(227,190,131,.12); margin-top:15px; padding-top:12px; }
@media (max-width:1050px) { .hero { grid-template-columns:1fr; } .passage-grid { grid-template-columns:1fr 1fr; } .painting-frame img { height:auto; max-height:600px; } }
@media (max-width:720px) { .page { padding:0 18px 18px; } .meta-grid { grid-template-columns:1fr; } .passage-grid { grid-template-columns:1fr; } .variant-thumbs { grid-template-columns:repeat(3,1fr); } .info h1 { font-size:37px; } }
"""


STUDIO_PAGE_TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Nocturne · Painter Studio</title><style>__STUDIO_CSS__</style></head>
<body><div class="page">
  <section class="hero">
    __HERO_IMG__
    <header class="top"><a class="brand" href="/"><img class="brand-logo" src="/assets/nocturne-logo.svg" alt="Nocturne logo"><span class="brand-name">NOCTURNE</span><span class="brand-sub">Painter Studio</span></a><nav><a class="active" href="/">Studio</a><a href="/gallery">Gallery</a><span class="nav-engine" id="engineLine">LOCAL ENGINE</span></nav></header>
    <div class="hero-content">
      <div class="eyebrow">A studio for slow looking</div>
      <h1>Quiet harbors.<br><em>Uncommon light.</em></h1>
      <p class="lead">Describe a place, a mood, a moment. Nocturne gathers the references, writes the scene anew, and paints it in oil.</p>
      <div class="compose">
        <textarea class="subject" id="subject" placeholder="a quiet harbor with sailboats at blue hour"></textarea>
        <div class="form-row">
          <div class="field"><label for="style">Visual style</label><select id="style"></select></div>
          <div class="field"><label for="aspect">Aspect</label><select id="aspect"><option value="auto">Auto</option><option value="landscape">Landscape</option><option value="portrait">Portrait</option><option value="square">Square</option></select></div>
          <div class="field"><label for="concepts">Concept</label><input id="concepts" type="number" min="1" value="1"></div>
          <div class="field"><label for="resolution">Canvas</label><input id="resolution" type="number" min="256" step="32" value="1600"></div>
          <div class="field"><label for="parallel">Parallel</label><input id="parallel" type="number" min="1" value="4"></div>
        </div>
        <div class="source-row" id="sourceChecks"></div>
        <div class="actions"><button id="startBtn" class="btn gold" type="button">Begin painting →</button><span class="note">Local only · your eyes only</span></div>
        <div class="form-error" id="formError" role="alert"></div>
      </div>
    </div>
    <aside class="now-playing" id="activeBox">
      <div class="now-idle"><div class="now-orb">✦</div><div><div class="now-label">● The studio is quiet</div><h3>A fresh canvas awaits.</h3><p>Your next painting begins with a subject.</p><a href="/gallery">Browse the archive →</a></div></div>
    </aside>
  </section>
  <section class="archive">
    <div class="archive-head"><h2>The archive</h2><div class="side">Recent works <a href="/gallery">View all runs →</a></div></div>
    <div class="works">__ARCHIVE_CARDS__</div>
    <div class="footer"><span>NOCTURNE · PAINTER STUDIO</span><span>LOCAL-ONLY ART PRACTICE</span></div>
  </section>
</div>
<script>
const $ = id => document.getElementById(id);
const sourceChecks = $('sourceChecks'), styleSelect = $('style'), aspect = $('aspect');
const concepts = $('concepts'), parallel = $('parallel'), resolution = $('resolution'), subject = $('subject');
const startBtn = $('startBtn'), formError = $('formError'), activeBox = $('activeBox');
function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function statusLabel(s) { const m = {running:'Running',stopping:'Stopping',completed:'Completed',failed:'Failed',stopped:'Stopped',interrupted:'Interrupted'}; return m[s] || (s ? String(s).replace(/_/g,' ') : 'ready'); }
function fillForm(state) {
  if (sourceChecks.children.length === 0) {
    state.sources.forEach(src => {
      const label = document.createElement('label'); label.className = 'source-chip on';
      const box = document.createElement('input'); box.type = 'checkbox'; box.value = src.id; box.checked = true;
      const text = document.createElement('span'); text.textContent = src.label;
      box.addEventListener('change', () => label.classList.toggle('on', box.checked));
      label.appendChild(box); label.appendChild(text); sourceChecks.appendChild(label);
    });
  }
  if (styleSelect.children.length === 0) {
    const styles = state.styles && state.styles.length ? state.styles : ['expressive painterly oil study'];
    styles.forEach(value => { const option = document.createElement('option'); option.value = value; option.textContent = value.replace(/\b\w/g, c => c.toUpperCase()); styleSelect.appendChild(option); });
    if (state.defaults) {
      styleSelect.value = state.defaults.style || styles[0];
      if (!styleSelect.value) { const option = document.createElement('option'); option.value = state.defaults.style || styles[0]; option.textContent = state.defaults.style || styles[0]; styleSelect.appendChild(option); styleSelect.value = option.value; }
      aspect.value = state.defaults.aspect || 'auto'; concepts.value = Math.max(1, Number(state.defaults.concepts) || 1);
      parallel.value = Number(state.defaults.parallel || 4); resolution.value = Number(state.defaults.resolution || 1600);
    }
  }
}
async function postJson(url, body) {
  const r = await fetch(url, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body || {})});
  let data = null; try { data = await r.json(); } catch (_) {}
  if (!r.ok) throw new Error((data && data.error) || ('HTTP ' + r.status));
  return data;
}
function latestEvent(log) {
  const lines = String(log || '').split('\n').map(x => x.trim()).filter(Boolean);
  for (let i = lines.length - 1; i >= 0; i--) {
    const m = lines[i].match(/^\[([^\]]+)\]\s*(.*)$/); if (!m) continue;
    if (['status:','imagegen_llm_unloaded','imagegen_llm_restored','hydrogen_repo'].includes(m[1])) continue;
    return m[2] || m[1];
  }
  return lines.length ? lines[lines.length - 1] : 'Waiting for the first event…';
}
function deriveStage(job, log) {
  if (!log) return 0;
  if (/\[run_(completed|failed)\]|\[reroll_(completed|failed)\]/.test(log)) return 4;
  let stage = job.kind === 'reroll' ? 2 : 0;
  const checks = [['[board_ready]',1],['[concept_brief_started]',1],['[concept_brief_created]',2],['[imagegen_batch_requested]',2],['[imagegen_worker_started]',2],['[generated_reference_ready]',3],['[paint_started]',3],['[paint_job_started]',3],['[parallel_paint_started]',3]];
  checks.forEach(([needle, value]) => { if (log.includes(needle)) stage = Math.max(stage, value); });
  return stage;
}
function elapsed(job) {
  const start = Date.parse(job.started_at || ''); if (Number.isNaN(start)) return '';
  const end = job.ended_at ? Date.parse(job.ended_at) : Date.now();
  const s = Math.max(0, Math.floor((end - start) / 1000)); return Math.floor(s / 60) + 'm ' + String(s % 60).padStart(2, '0') + 's';
}
async function stopJob() { formError.textContent = ''; try { await postJson('/api/stop', {}); await loadState(); } catch (err) { formError.textContent = err.message; } }
async function resumeJob(runId) { formError.textContent = ''; try { await postJson('/api/resume', {run_id:runId}); await loadState(); } catch (err) { formError.textContent = err.message; } }
function updateActive(job) {
  if (!job) {
    startBtn.disabled = false;
    activeBox.innerHTML = '<div class="now-idle"><div class="now-orb">✦</div><div><div class="now-label">● The studio is quiet</div><h3>A fresh canvas awaits.</h3><p>Your next painting begins with a subject.</p><a href="/gallery">Browse the archive →</a></div></div>';
    return;
  }
  startBtn.disabled = job.status === 'running' || job.status === 'stopping';
  const log = job.log_tail || ''; const stage = deriveStage(job, log);
  const title = job.kind === 'reroll' ? 'Re-rolling ' + (job.concept_id || 'concept') : (job.subject || 'Untitled painting');
  const labels = ['Search', 'Brief', 'Generate', 'Paint']; const stageName = job.kind === 'reroll' ? (stage >= 3 ? 'Paint' : 'Generate') : labels[Math.min(stage, 3)];
  const stageHtml = [0,1,2,3].map(i => '<span class="' + (stage > i ? 'done' : (stage === i && job.status === 'running' ? 'now' : '')) + '"></span>').join('');
  const preview = job.preview_url ? '<img src="' + esc(job.preview_url) + '" alt="Current generation preview">' : '<div class="now-placeholder">✦</div>';
  const meta = [job.style, job.aspect, job.resolution ? job.resolution + ' px' : ''].filter(Boolean).join(' · ');
  const links = [];
  if (job.gallery_url) links.push('<a class="btn gold" href="' + esc(job.gallery_url) + '" target="_blank" rel="noopener">Live gallery ↗</a>');
  if (job.run_id) links.push('<a class="btn outline" href="/run/' + encodeURIComponent(job.run_id) + '">Run details</a>');
  if (job.resume_available) links.push('<button class="btn gold" type="button" id="nowResume">Resume saved work</button>');
  if (job.status === 'running' || job.status === 'stopping') links.push('<button class="btn plain" type="button" id="nowStop">Stop</button>');
  activeBox.innerHTML = '<div class="now-media">' + preview + '</div><div class="now-copy"><div class="now-label">● ' + esc(statusLabel(job.status)) + ' · ' + esc(stageName) + '</div><h3>' + esc(title) + '</h3><p>' + esc(meta) + '</p><div class="mini-stages">' + stageHtml + '</div><div class="now-event">' + esc(latestEvent(log)) + '</div><div class="now-actions">' + links.join('') + '</div></div>';
  const stop = $('nowStop'); if (stop) stop.addEventListener('click', stopJob);
  const resume = $('nowResume'); if (resume) resume.addEventListener('click', () => resumeJob(job.run_id));
}
async function loadState() {
  try {
    const r = await fetch('/api/state', {cache:'no-store'}); const state = await r.json();
    fillForm(state);
    if (state.generator) $('engineLine').textContent = (state.generator.backend || 'local') + ' · ' + (state.generator.model || 'generator') + (state.generator.hires ? ' · hi-res ' + state.generator.hires_max_side + ' px' : '');
    const resumable = (state.jobs || []).find(job => job.resume_available && ['interrupted','stopped','failed'].includes(job.status));
    updateActive(state.active || resumable || null);
  } catch (err) { formError.textContent = 'Studio connection failed: ' + err.message; }
}
startBtn.addEventListener('click', async () => {
  formError.textContent = '';
  const sources = Array.from(sourceChecks.querySelectorAll('input:checked')).map(x => x.value);
  if (!subject.value.trim()) { formError.textContent = 'Enter something to paint.'; return; }
  if (!sources.length) { formError.textContent = 'Choose at least one inspiration source.'; return; }
  if (!styleSelect.value) { formError.textContent = 'Choose a style.'; return; }
  try { await postJson('/api/run', {subject: subject.value.trim(), sources, style: styleSelect.value, aspect: aspect.value, concepts: concepts.value, resolution: resolution.value, parallel: parallel.value}); await loadState(); }
  catch (err) { formError.textContent = err.message; }
});
loadState(); setInterval(loadState, 1200);
</script></body></html>
"""


GALLERY_PAGE_TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>The Archive · Nocturne</title><link rel="icon" type="image/svg+xml" href="/assets/nocturne-favicon.svg"><link rel="icon" type="image/png" href="/assets/nocturne-favicon.png"><style>__GALLERY_CSS__</style></head>
<body><div class="page">
  <header class="top"><a class="brand" href="/"><img class="brand-logo" src="/assets/nocturne-logo.svg" alt="Nocturne logo"><span class="brand-name">NOCTURNE</span><span class="brand-sub">Painter Studio</span></a><nav><a href="/">Studio</a><a class="active" href="/gallery">Gallery</a></nav></header>
  <section class="intro">
    <div><div class="eyebrow">The collected works · __COUNT__ paintings</div><h1>The <em>Archive.</em></h1><p class="lead">Every image the studio has made, kept together. Each one began with a single subject and a search for a little more light.</p></div>
    <div class="controls"><input class="search" id="gallerySearch" placeholder="Search the collection…"><button class="filter on" type="button" data-filter="all">All works · __COUNT__</button><button class="filter" type="button" data-filter="completed">Completed</button><button class="filter" type="button" data-filter="partial">Partial</button></div>
  </section>
  <section class="gallery-grid" id="galleryGrid">__CARDS__</section>
  <div class="footer"><span>NOCTURNE · THE ARCHIVE</span><span>GALLERY</span></div>
</div>
<script>
const search = document.getElementById('gallerySearch');
const cards = Array.from(document.querySelectorAll('.gallery-card'));
const buttons = Array.from(document.querySelectorAll('.filter'));
let activeFilter = 'all';
function applyGalleryFilter() {
  const query = (search.value || '').trim().toLowerCase(); let shown = 0;
  cards.forEach(card => {
    const okStatus = activeFilter === 'all' || card.dataset.status === activeFilter;
    const okQuery = !query || (card.dataset.search || '').includes(query);
    const visible = okStatus && okQuery; card.classList.toggle('gallery-hidden', !visible); if (visible) shown++;
  });
  let empty = document.getElementById('galleryNoResults');
  if (!empty) { empty = document.createElement('div'); empty.id = 'galleryNoResults'; empty.className = 'empty-state gallery-empty'; empty.textContent = 'No works match that search. Try another word or filter.'; document.getElementById('galleryGrid').appendChild(empty); }
  empty.style.display = shown ? 'none' : '';
}
search.addEventListener('input', applyGalleryFilter);
buttons.forEach(button => button.addEventListener('click', () => { buttons.forEach(b => b.classList.toggle('on', b === button)); activeFilter = button.dataset.filter; applyGalleryFilter(); }));
</script></body></html>
"""


def _pretty_time(value: object) -> str:
    if not value:
        return "—"
    return str(value).replace("T", " ").replace("Z", "")[:16]


def _duration(value: object) -> str:
    try:
        seconds = int(round(float(value)))
    except (TypeError, ValueError):
        return "—"
    return f"{seconds // 60} min {seconds % 60} s"


def _status_pill(status: object) -> str:
    value = str(status or "unknown")
    return f'<span class="pill {_e(value)}">{_e(value.replace("_", " "))}</span>'


def _studio_archive_card(artwork: dict[str, Any], index: int) -> str:
    big = " big" if index == 0 else ""
    title = artwork.get("title") or artwork.get("concept_id") or "Untitled"
    width = artwork.get("width")
    size = f"{width} px" if width else ""
    meta = " · ".join(str(x) for x in (artwork.get("style"), size) if x)
    count = artwork.get("concept_count") or 1
    return (
        f'<article class="work{big}">'
        f'<a class="work-image" href="{_e(artwork.get("details_url") or "/gallery")}"><img src="{_e(artwork.get("final_url") or "")}" alt="{_e(title)}"></a>'
        f'<div class="work-body"><div class="style">{_e(artwork.get("style") or "Original oil study")}</div>'
        f'<h3><a href="{_e(artwork.get("details_url") or "/gallery")}">{_e(title)}</a></h3>'
        f'<div class="meta">{_e(meta)}</div>'
        f'<span class="status {_e(artwork.get("status"))}">{_e(artwork.get("status") or "completed")}</span>'
        f'<span class="link" style="margin-top:9px">Concept {int(artwork.get("order") or 0) + 1} of {count} · {int(artwork.get("board_ideas") or 0)} board ideas</span>'
        f'<a class="link" style="margin-top:auto" href="{_e(artwork.get("details_url") or "/gallery")}">Open detailed page →</a>'
        f'</div></article>'
    )


def render_studio_page(artworks: list[dict[str, Any]], hero_url: str | None = None) -> str:
    hero_img = (
        f'<img class="bg" src="{_e(hero_url)}" alt="Latest Nocturne painting">' if hero_url else ""
    )
    cards = "".join(_studio_archive_card(artwork, i) for i, artwork in enumerate(artworks[:3]))
    if not cards:
        cards = '<div class="empty-state" style="grid-column:1/-1">The archive is still empty. Your first painting will appear here.</div>'
    return (
        STUDIO_PAGE_TEMPLATE.replace("__STUDIO_CSS__", STUDIO_CSS)
        .replace("__HERO_IMG__", hero_img)
        .replace("__ARCHIVE_CARDS__", cards)
    )


STUDIO_V3_CSS = r"""
.hero { height:742px; }
.form-row { grid-template-columns:1.55fr .9fr .7fr .75fr !important; }
.paint-option { display:flex; align-items:center; gap:13px; margin-top:14px; padding-top:13px; border-top:1px solid rgba(227,190,131,.14); }
.paint-option input { position:absolute; opacity:0; pointer-events:none; }
.paint-switch { position:relative; width:50px; height:27px; border-radius:30px; border:1px solid rgba(227,190,131,.26); background:#17130f; flex:0 0 auto; cursor:pointer; display:block; }
.paint-switch::after { content:""; position:absolute; top:3px; left:3px; width:19px; height:19px; border-radius:50%; background:#897b66; transition:left .16s, background .16s; }
.paint-option input:checked + .paint-switch { background:linear-gradient(105deg,#c69a5c,#f0d09a); border-color:#e5c187; box-shadow:0 0 18px rgba(239,187,108,.21); }
.paint-option input:checked + .paint-switch::after { left:24px; background:#2b1c0b; }
.paint-copy { flex:1; min-width:0; } .paint-copy label { display:block; color:#ead8bd; font-size:13px; font-weight:600; cursor:pointer; }
.paint-copy label span { color:#9f8f78; font-size:10px; letter-spacing:.12em; text-transform:uppercase; margin-left:8px; font-weight:500; }
.paint-copy p { margin:3px 0 0; color:#9a8b73; font-size:11px; line-height:1.45; }
.paint-option.on .paint-copy p { color:#c8b18b; }
.together { margin-top:11px; padding-top:10px; display:flex; align-items:center; gap:8px; color:#a9987f; font-size:11px; border-top:1px solid rgba(227,190,131,.10); }
.together b { color:#d8c09a; font-weight:550; } .together .spark { color:var(--gold2); }
.mp-shell { padding:16px 42px 24px; }
.mp-card { position:relative; overflow:hidden; border:1px solid var(--line); background:radial-gradient(ellipse 650px 330px at 50% 45%,rgba(95,77,135,.16),transparent 68%),linear-gradient(180deg,#0b0d14 0%,#090a0d 58%,#080807 100%); padding:17px 22px 16px; box-shadow:0 20px 55px rgba(0,0,0,.25); }
.mp-card::before { content:""; position:absolute; inset:0; opacity:.28; pointer-events:none; background-image:radial-gradient(circle at 8% 18%,rgba(255,217,150,.7) 0 .7px,transparent 1.5px),radial-gradient(circle at 24% 71%,rgba(255,225,178,.55) 0 .7px,transparent 1.5px),radial-gradient(circle at 42% 12%,rgba(255,225,178,.65) 0 .7px,transparent 1.5px),radial-gradient(circle at 65% 22%,rgba(255,225,178,.55) 0 .7px,transparent 1.5px),radial-gradient(circle at 84% 37%,rgba(255,217,150,.7) 0 .7px,transparent 1.5px),radial-gradient(circle at 92% 61%,rgba(255,225,178,.55) 0 .7px,transparent 1.5px); background-size:360px 270px; }
.mp-topline { position:relative; z-index:2; display:flex; justify-content:space-between; align-items:center; gap:15px; margin-bottom:7px; }
.mp-kicker { color:#91836c; font-size:10px; letter-spacing:.2em; text-transform:uppercase; }
.mp-note { color:#c7b18c; font-size:11px; display:flex; align-items:center; gap:7px; } .mp-note .dot { width:5px; height:5px; border-radius:50%; background:#e7b76c; box-shadow:0 0 8px #e7b76c; } .mp-note .dots { color:#e6c68e; letter-spacing:1px; font-size:14px; }
.mp-copy { position:relative; z-index:2; text-align:center; }
.mp-copy h1 { font-family:Georgia,"Times New Roman",serif; font-weight:400; font-size:47px; line-height:1; letter-spacing:-.035em; margin:0 0 8px; background:linear-gradient(100deg,#fff0d5 0,#f0cc92 42%,#f4dfb8 68%,#c8bcea 100%); -webkit-background-clip:text; background-clip:text; -webkit-text-fill-color:transparent; }
.mp-copy p { margin:0; color:#a7a1a1; font-size:13px; letter-spacing:.02em; }
.mp-ribbon { position:relative; z-index:1; width:min(1120px,100%); height:162px; margin:2px auto -4px; }
.mp-ribbon canvas { width:100%; height:100%; display:block; }
.mp-steps { position:relative; z-index:2; width:min(1000px,100%); margin:0 auto; }
.mp-track { position:absolute; left:63px; right:63px; top:27px; height:1px; background:rgba(199,182,160,.20); }
.mp-track .fill { position:absolute; left:0; top:0; height:2px; margin-top:-.5px; background:linear-gradient(90deg,rgba(220,183,119,.55),#ffdc98); box-shadow:0 0 10px rgba(239,190,111,.45); background-size:200% 100%; transition:width .35s ease; }
.mp-track .fill::after { content:""; position:absolute; right:-4px; top:-3px; width:8px; height:8px; border-radius:50%; background:#ffe2a7; box-shadow:0 0 12px #eebc73; }
.mp-steps-row { position:relative; display:flex; justify-content:space-between; align-items:flex-start; }
.mp-step { position:relative; z-index:1; width:126px; display:flex; flex-direction:column; align-items:center; text-align:center; }
.mp-icon { position:relative; width:54px; height:54px; border-radius:50%; display:grid; place-items:center; background:radial-gradient(circle at 50% 30%,#202830,#0b1018 72%); border:1px solid rgba(168,175,196,.29); box-shadow:0 0 0 1px rgba(0,0,0,.3),0 8px 20px rgba(0,0,0,.25); color:#8794ad; }
.mp-icon svg { width:22px; height:22px; display:block; stroke:currentColor; fill:none; stroke-width:1.35; stroke-linecap:round; stroke-linejoin:round; }
.mp-step.done .mp-icon { color:#d5ae74; border-color:rgba(216,174,112,.52); background:radial-gradient(circle at 50% 30%,#27231f,#0e0c0a 72%); }
.mp-step.current .mp-icon { width:62px; height:62px; margin:-4px 0 -4px; color:#fff4d6; border-color:#ffda96; background:radial-gradient(circle at 50% 36%,#77542f 0,#2a1d12 48%,#100b08 100%); box-shadow:0 0 0 4px rgba(255,216,150,.08),0 0 30px rgba(237,170,86,.43),inset 0 0 20px rgba(255,208,130,.16); }
.mp-step.current .mp-icon::after { content:""; position:absolute; inset:5px; border-radius:50%; background:radial-gradient(circle at 50% 36%,rgba(255,205,125,.27),transparent 69%); pointer-events:none; }
.mp-halo { position:absolute; inset:-15px; border-radius:50%; border:1px solid rgba(255,204,125,.5); pointer-events:none; box-shadow:0 0 22px rgba(255,193,101,.20); }
.mp-step-name { margin-top:10px; min-height:26px; line-height:1.3; color:#747987; font-size:11px; letter-spacing:.035em; }
.mp-step.done .mp-step-name { color:#bba47f; } .mp-step.current .mp-step-name { color:#ffe2a4; font-weight:650; }
.mp-status { position:relative; z-index:2; width:min(740px,100%); min-height:98px; margin:19px auto 0; display:flex; align-items:center; gap:16px; padding:10px 17px; border:1px solid rgba(227,190,131,.25); border-radius:15px; background:linear-gradient(110deg,rgba(20,18,22,.86),rgba(15,13,13,.76)); box-shadow:0 16px 40px rgba(0,0,0,.2),inset 0 1px 0 rgba(255,255,255,.035); }
.mp-thumb { width:128px; height:76px; flex:0 0 128px; border-radius:11px; overflow:hidden; border:1px solid rgba(232,196,140,.25); background:#15110d; }
.mp-thumb img { width:100%; height:100%; object-fit:cover; display:block; filter:saturate(.9); }
.mp-copy2 { flex:1; min-width:0; } .mp-copy2 h2 { margin:0 0 4px; color:#f1e4d4; font-size:17px; font-weight:600; letter-spacing:-.015em; }
.mp-copy2 p { margin:0; color:#9895a0; font-size:12px; }
.mp-dots { display:flex; gap:4px; align-items:center; padding-right:2px; } .mp-dots i { display:block; width:5px; height:5px; border-radius:50%; background:#e7b873; animation:mpDots 1.8s ease-in-out infinite; }
.mp-dots i:nth-child(2) { animation-delay:.2s; } .mp-dots i:nth-child(3) { animation-delay:.4s; } .mp-dots i:nth-child(4) { animation-delay:.6s; }
@keyframes mpDots { 0%,100% { opacity:.23; } 50% { opacity:.95; } }
.live-toolbar { display:flex; align-items:flex-end; justify-content:space-between; gap:22px; padding:20px 0 0; }
.live-toolbar .eyebrow { margin-bottom:6px; } .live-toolbar h2 { font-family:Georgia,serif; font-weight:400; font-size:31px; line-height:1.08; letter-spacing:-.03em; margin:0 0 5px; } .live-toolbar h2 em { color:var(--gold2); font-weight:400; }
.live-toolbar .sub { margin:0; color:#a99a83; font-size:12px; } .live-toolbar .sub b { color:#d2bea0; font-weight:550; }
.live-actions { display:flex; align-items:center; gap:8px; flex-wrap:wrap; justify-content:flex-end; padding-bottom:2px; }
.live-grid { display:grid; grid-template-columns:1fr 1fr; gap:14px 17px; margin-top:14px; }
.live-grid.single { grid-template-columns:1fr; }
.live-card { border:1px solid var(--line); background:rgba(15,13,10,.86); box-shadow:0 16px 45px rgba(0,0,0,.21); display:flex; flex-direction:column; min-width:0; }
.live-card .card-head { display:flex; align-items:flex-start; justify-content:space-between; gap:13px; padding:12px 14px 8px; }
.live-card .concept-no { color:var(--gold); font-size:9px; letter-spacing:.17em; text-transform:uppercase; margin-bottom:4px; }
.live-card h3 { margin:0; font-family:Georgia,serif; font-weight:400; font-size:23px; line-height:1.1; letter-spacing:-.02em; }
.live-card .card-meta { color:#a3937c; font-size:11px; margin-top:4px; }
.live-card .canvas { position:relative; height:246px; margin:0 10px; overflow:hidden; border:1px solid rgba(227,190,131,.22); background:#0f0d0b; }
.live-grid.single .live-card .canvas { height:430px; }
.live-card .canvas img { width:100%; height:100%; object-fit:cover; display:block; filter:saturate(.92); }
.live-card .canvas::after { content:""; position:absolute; inset:0; background:linear-gradient(to top,rgba(6,5,4,.88),transparent 40%); pointer-events:none; }
.live-card .friendly { position:absolute; z-index:2; left:14px; bottom:12px; color:#f0dfc5; font-family:Georgia,serif; font-size:22px; font-style:italic; text-shadow:0 2px 12px rgba(0,0,0,.6); }
.live-card .pct { position:absolute; z-index:2; right:13px; bottom:11px; font-family:Georgia,serif; font-size:30px; color:var(--gold2); line-height:1; }
.live-card .progress { height:3px; margin:11px 10px 0; background:rgba(220,190,140,.16); } .live-card .progress span { display:block; height:100%; background:linear-gradient(90deg,#b98d53,var(--gold2)); transition:width .4s ease; }
.live-card .card-foot { display:flex; justify-content:space-between; align-items:center; padding:8px 14px 11px; gap:12px; color:#a3937c; font-size:10px; }
.live-card .card-foot a { color:var(--gold2); text-transform:uppercase; letter-spacing:.09em; font-size:9px; }
.live-pill.green { color:#a7efd9; border-color:rgba(125,230,207,.33); }
.active-foot { display:flex; justify-content:space-between; align-items:center; margin-top:13px; border-top:1px solid rgba(227,190,131,.13); padding-top:11px; color:#8f8069; font-size:10px; letter-spacing:.09em; text-transform:uppercase; } .active-foot a { color:var(--gold2); } .active-foot b { color:#c5b397; font-weight:550; }
@media (prefers-reduced-motion: reduce) { .mp-dots i { animation:none; opacity:.55; } }
@media (max-width:900px) { .mp-shell { padding:14px 18px 20px; } .mp-copy h1 { font-size:36px; } .mp-step { width:20%; } .mp-step-name { font-size:9px; } .live-toolbar { align-items:flex-start; flex-direction:column; } .live-grid { grid-template-columns:1fr; } .mp-status { gap:10px; } .mp-thumb { width:92px; height:60px; flex-basis:92px; } }
"""


STUDIO_CSS = STUDIO_CSS + STUDIO_V3_CSS


STUDIO_PAGE_TEMPLATE_V3 = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Nocturne · Painter Studio</title><link rel="icon" type="image/svg+xml" href="/assets/nocturne-favicon.svg"><link rel="icon" type="image/png" href="/assets/nocturne-favicon.png"><style>__STUDIO_CSS__</style></head>
<body><div class="page">
  <section class="hero" id="studioHero">
    __HERO_IMG__
    <header class="top"><a class="brand" href="/"><img class="brand-logo" src="/assets/nocturne-logo.svg" alt="Nocturne logo"><span class="brand-name">NOCTURNE</span><span class="brand-sub">Painter Studio</span></a><nav><a class="active" href="/">Studio</a><a href="/gallery">Gallery</a><span class="nav-engine engine-line">LOCAL ENGINE</span></nav></header>
    <div class="hero-content">
      <div class="eyebrow">A studio for slow looking</div>
      <h1>Quiet harbors.<br><em>Uncommon light.</em></h1>
      <p class="lead">Describe a place, a mood, a moment. Nocturne gathers the references, writes the scene anew, and paints it in oil.</p>
      <div class="compose">
        <textarea class="subject" id="subject" placeholder="a quiet harbor with sailboats at blue hour"></textarea>
        <div class="form-row">
          <div class="field"><label for="style">Visual style</label><select id="style"></select></div>
          <div class="field"><label for="aspect">Aspect</label><select id="aspect"><option value="auto">Auto</option><option value="landscape">Landscape</option><option value="portrait">Portrait</option><option value="square">Square</option></select></div>
          <div class="field"><label for="concepts">Concepts</label><input id="concepts" type="number" min="1" value="1"></div>
          <div class="field"><label for="resolution">Canvas</label><input id="resolution" type="number" min="256" step="32" value="1600"></div>
        </div>
        <div class="source-row" id="sourceChecks"></div>
        <div class="paint-option" id="paintOption">
          <input type="checkbox" id="oilPainting">
          <label class="paint-switch" for="oilPainting" aria-label="Oil painting"></label>
          <div class="paint-copy"><label for="oilPainting">Oil painting <span>optional</span></label><p id="oilHint">Off — your chosen generated image becomes the final artwork.</p></div>
        </div>
        <div class="together"><span class="spark">✦</span><span id="togetherText"><b>All concepts paint together.</b> Parallel workers follow your concept count.</span></div>
        <div class="actions"><button id="startBtn" class="btn gold" type="button">Begin painting →</button><span class="note">Local only · your eyes only</span></div>
        <div class="form-error" id="formError" role="alert"></div>
      </div>
    </div>
    <aside class="now-playing" id="activeBox">
      <div class="now-idle"><div class="now-orb">✦</div><div><div class="now-label">● The studio is quiet</div><h3>A fresh canvas awaits.</h3><p>Your next painting begins with a subject.</p><a href="/gallery">Browse the archive →</a></div></div>
    </aside>
  </section>
  <section class="atelier" id="liveAtelier" hidden>
    <header class="top"><a class="brand" href="/"><img class="brand-logo" src="/assets/nocturne-logo.svg" alt="Nocturne logo"><span class="brand-name">NOCTURNE</span><span class="brand-sub">Painter Studio</span></a><nav><a class="active" href="/">Studio</a><a href="/gallery">Gallery</a><span class="nav-engine engine-line">LOCAL ENGINE</span></nav></header>
    <div class="mp-shell">
      <section class="mp-card" id="masterpieceCard">
        <div class="mp-topline"><div class="mp-kicker">A Nocturne work in progress</div><div class="mp-note"><span class="dot"></span><span id="mpNote">Composing the scene</span><span class="dots">•••</span></div></div>
        <div class="mp-copy"><h1 id="mpTitle">Creating your masterpiece</h1><p id="mpSub">A blend of inspiration, analysis and artistic imagination.</p></div>
        <div class="mp-ribbon"><canvas id="mpRibbon" width="1120" height="162"></canvas></div>
        <div class="mp-steps" id="mpSteps"></div>
        <div class="mp-status"><div class="mp-thumb"><img id="mpThumb" class="live-frame-img" alt="Current scene"></div><div class="mp-copy2"><h2 id="mpStatusTitle">Finding the perfect atmosphere…</h2><p id="mpStatusHint">This may take a moment.</p></div><div class="mp-dots"><i></i><i></i><i></i><i></i></div></div>
      </section>
      <div class="live-toolbar">
        <div><div class="eyebrow" id="liveEyebrow">Live atelier</div><h2 id="liveHeadline">Four canvases, <em>all in motion.</em></h2><p class="sub" id="liveSub"></p></div>
        <div class="live-actions"><span id="livePills"></span><a class="btn gold" id="liveGallery" href="#" target="_blank" rel="noopener">Open live gallery ↗</a><button class="btn danger" id="stopJob" type="button">■ Stop job</button></div>
      </div>
      <div id="liveCards" class="live-grid"></div>
      <div class="active-foot"><span id="activeFootText">One shared studio run · <b>all concepts are painted together</b> · no technical details in the live view</span><a href="/gallery">View the archive →</a></div>
    </div>
  </section>
  <section class="archive">
    <div class="archive-head"><h2>The archive</h2><div class="side">Recent works <a href="/gallery">View all works →</a></div></div>
    <div class="works">__ARCHIVE_CARDS__</div>
    <div class="footer"><span>NOCTURNE · PAINTER STUDIO</span><span>LOCAL-ONLY ART PRACTICE</span></div>
  </section>
</div>
<script>
const $ = id => document.getElementById(id);
const sourceChecks = $('sourceChecks'), styleSelect = $('style'), aspect = $('aspect');
const conceptsInput = $('concepts'), resolution = $('resolution'), subject = $('subject');
const startBtn = $('startBtn'), formError = $('formError'), activeBox = $('activeBox');
const oilPainting = $('oilPainting'), paintOption = $('paintOption'), oilHint = $('oilHint');
const studioHero = $('studioHero'), liveAtelier = $('liveAtelier');
let activeJob = null, activeConcepts = {}, activeKey = '', stepsKey = '', thumbConceptId = '';
function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function statusLabel(s) { const m = {running:'Running',stopping:'Stopping',completed:'Completed',failed:'Failed',stopped:'Stopped'}; return m[s] || (s ? String(s).replace(/_/g,' ') : 'ready'); }
function conceptLabel(s) { const m = {painting:'Painting the piece',completed:'Ready to view',ready:'Using the generated reference',generating:'Creating references',preparing:'Thinking about the scene'}; return m[s] || statusLabel(s); }
function conceptDetail(c) {
  if (!c) return 'Thinking about the scene';
  if (c.status === 'completed') return 'Ready to view';
  if (c.status === 'painting') { const p = c.progress_pct == null ? 0 : Number(c.progress_pct); if (p < 20) return 'Laying in the first strokes'; if (p < 45) return 'Building the scene'; if (p < 75) return 'Adding detail'; return 'Finishing touches'; }
  if (c.status === 'ready') return 'Using the generated reference';
  if (c.status === 'generating') return 'Picturing possibilities';
  return 'Thinking about the scene';
}
function fillForm(state) {
  if (sourceChecks.children.length === 0) {
    state.sources.forEach(src => {
      const label = document.createElement('label'); label.className = 'source-chip on';
      const box = document.createElement('input'); box.type = 'checkbox'; box.value = src.id; box.checked = true;
      const text = document.createElement('span'); text.textContent = src.label;
      box.addEventListener('change', () => label.classList.toggle('on', box.checked));
      label.appendChild(box); label.appendChild(text); sourceChecks.appendChild(label);
    });
    const styles = state.styles && state.styles.length ? state.styles : ['expressive painterly oil study'];
    styles.forEach(value => { const option = document.createElement('option'); option.value = value; option.textContent = value.replace(/\b\w/g, c => c.toUpperCase()); styleSelect.appendChild(option); });
    if (state.defaults) {
      styleSelect.value = state.defaults.style || styles[0];
      if (!styleSelect.value) { const option = document.createElement('option'); option.value = state.defaults.style || styles[0]; option.textContent = state.defaults.style || styles[0]; styleSelect.appendChild(option); styleSelect.value = option.value; }
      aspect.value = state.defaults.aspect || 'auto'; conceptsInput.value = Math.max(1, Number(state.defaults.concepts) || 1);
      resolution.value = Number(state.defaults.resolution || 1600);
      oilPainting.checked = Boolean(state.defaults.oil_painting);
    }
  }
  updateOilCopy();
}
function updateOilCopy() {
  paintOption.classList.toggle('on', oilPainting.checked);
  oilHint.textContent = oilPainting.checked ? 'On — Hydrogen Brush will paint the chosen references in oil.' : 'Off — your chosen generated image becomes the final artwork.';
  const count = Math.max(1, parseInt(conceptsInput.value, 10) || 1);
  const target = $('togetherText');
  if (!target) return;
  if (oilPainting.checked) {
    const word = count === 1 ? '1 concept paints' : count + ' concepts paint';
    target.innerHTML = '<b>' + esc(word) + ' together.</b> Parallel workers follow your concept count.';
  } else {
    const word = count === 1 ? '1 concept is created' : count + ' concepts are created';
    target.innerHTML = '<b>' + esc(word) + ' together.</b> Generated images are the final artwork.';
  }
}
async function postJson(url, body) {
  const r = await fetch(url, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body || {})});
  let data = null; try { data = await r.json(); } catch (_) {}
  if (!r.ok) throw new Error((data && data.error) || ('HTTP ' + r.status));
  return data;
}
function deriveStage(job) {
  const log = job.log_tail || ''; if (!log) return 0;
  if (/\[run_(completed|failed)\]|\[reroll_(completed|failed)\]/.test(log)) return 4;
  let stage = job.kind === 'reroll' ? 2 : 0;
  const checks = [['[board_ready]',1],['[concept_brief_started]',1],['[concept_brief_created]',2],['[imagegen_batch_requested]',2],['[imagegen_worker_started]',2],['[generated_reference_ready]',3],['[paint_started]',3],['[paint_job_started]',3],['[parallel_paint_started]',3]];
  checks.forEach(([needle, value]) => { if (log.includes(needle)) stage = Math.max(stage, value); });
  return stage;
}
function elapsed(job) {
  const start = Date.parse(job.started_at || ''); if (Number.isNaN(start)) return '';
  const end = job.ended_at ? Date.parse(job.ended_at) : Date.now(); const s = Math.max(0, Math.floor((end - start) / 1000));
  return String(Math.floor(s / 60)).padStart(2,'0') + ':' + String(s % 60).padStart(2,'0');
}
const MP_ICONS = [
  '<svg viewBox="0 0 24 24"><circle cx="10.4" cy="10.4" r="5.4"/><path d="M14.5 14.5l4.5 4.5"/></svg>',
  '<svg viewBox="0 0 24 24"><path d="M2.8 12s3.4-5.7 9.2-5.7S21.2 12 21.2 12s-3.4 5.7-9.2 5.7S2.8 12 2.8 12Z"/><circle cx="12" cy="12" r="2.7"/></svg>',
  '<svg viewBox="0 0 24 24"><path d="M12 3.3a8.7 8.7 0 1 0 0 17.4c1.45 0 2.2-.8 2.2-1.8 0-1.18-.9-1.65-.9-2.55 0-.92.72-1.47 1.82-1.47h1.34c2.54 0 4.3-1.22 4.3-3.65C20.76 6.04 16.75 3.3 12 3.3Z"/><circle cx="7.5" cy="10.3" r=".8" fill="currentColor" stroke="none"/><circle cx="10.1" cy="6.8" r=".8" fill="currentColor" stroke="none"/><circle cx="14.4" cy="6.8" r=".8" fill="currentColor" stroke="none"/><circle cx="16.3" cy="10.3" r=".8" fill="currentColor" stroke="none"/></svg>',
  '<svg viewBox="0 0 24 24"><path d="M14.2 4.1l5.7 5.7-8.8 8.8-5.7-5.7 8.8-8.8Z"/><path d="M5.4 12.9L3.6 20.4l7.5-1.8"/></svg>',
  '<svg viewBox="0 0 24 24"><path d="M12 3.3l2.7 5.5 6.1.9-4.4 4.3 1 6.1-5.4-2.9-5.4 2.9 1-6.1-4.4-4.3 6.1-.9L12 3.3Z"/></svg>'
];
function stepsFor(job) { return job.oil_painting ? ['Explore Ideas','Analyze Visuals','Compose Scene','Paint Details','Finalize'] : ['Explore Ideas','Analyze Visuals','Compose Scene','Finalize']; }
function iconsFor(job) { return job.oil_painting ? MP_ICONS : [MP_ICONS[0], MP_ICONS[1], MP_ICONS[2], MP_ICONS[4]]; }
function activeStepIndex(job, stage) {
  if (job.oil_painting) return Math.min(stage, 4);
  return stage >= 4 ? 3 : Math.min(stage, 2);
}
function buildSteps(activeIndex, labels, icons) {
  const nodes = labels.map((label, i) => {
    const cls = i < activeIndex ? 'done' : (i === activeIndex ? 'current' : '');
    return '<div class="mp-step ' + cls + '"><div class="mp-icon">' + (i === activeIndex ? '<span class="mp-halo" id="mpHalo"></span>' : '') + icons[i] + '</div><div class="mp-step-name">' + esc(label) + '</div></div>';
  }).join('');
  const width = labels.length > 1 ? (activeIndex / (labels.length - 1) * 100) : 0;
  return '<div class="mp-track"><div class="fill" id="mpTrackFill" style="width:' + width + '%"></div></div><div class="mp-steps-row">' + nodes + '</div>';
}
function shellKey(job, list) { return [job.id, job.oil_painting ? 'oil' : 'image', list.map(c => c.concept_id).join(',')].join('|'); }
function renderActiveShell(job, list) {
  const count = list.length; const oil = Boolean(job.oil_painting);
  $('mpTitle').textContent = oil ? 'Creating your masterpiece' : 'Creating your image';
  $('mpSub').textContent = oil ? 'A blend of inspiration, analysis and artistic imagination.' : 'A blend of inspiration and artistic imagination — no oil painting needed.';
  $('liveEyebrow').textContent = 'Live atelier · ' + (count || 1) + ' concept' + (count === 1 ? '' : 's') + (oil ? ' · all painting together' : ' · generated images');
  const words = ['Zero','One','Two','Three','Four','Five']; const word = words[count] || String(count);
  $('liveHeadline').innerHTML = count <= 1 ? 'One canvas, <em>coming to life.</em>' : word + ' canvases, <em>all in motion.</em>';
  $('liveSub').innerHTML = '<b>' + esc(job.subject || 'Untitled painting') + '</b>' + (job.style ? ' · ' + esc(job.style) : '') + ' · one shared board, distinct interpretations';
  $('activeFootText').innerHTML = oil
    ? 'One shared studio run · <b>all concepts are painted together</b> · no technical details in the live view'
    : 'One shared studio run · <b>generated images are the final artwork</b> · no oil painting and no technical details';
  $('liveCards').className = 'live-grid' + (count <= 1 ? ' single' : '');
  $('liveCards').innerHTML = list.map((c, i) => {
    const preview = c.preview_url ? 'src="' + esc(c.preview_url) + '" data-preview="' + esc(c.preview_url) + '"' : '';
    return '<article class="live-card" data-concept-id="' + esc(c.concept_id) + '"><div class="card-head"><div><div class="concept-no">Concept ' + String(i + 1).padStart(2, '0') + ' · ' + esc(c.concept_id) + '</div><h3>' + esc(c.title || 'Untitled painting') + '</h3><div class="card-meta">' + esc([job.style || '', job.resolution ? job.resolution + ' × ' + Math.round(job.resolution * .760) + ' px' : ''].filter(Boolean).join(' · ')) + '</div></div><span class="live-pill card-status">● Preparing</span></div><div class="canvas"><img class="live-frame-img" data-concept-id="' + esc(c.concept_id) + '" ' + preview + ' alt="Live painting — ' + esc(c.title || '') + '"><span class="friendly">Preparing</span><span class="pct">—</span></div><div class="progress"><span></span></div><div class="card-foot"><span class="foot-note">Preparing</span><a href="/run/' + encodeURIComponent(job.run_id || '') + '#' + encodeURIComponent(c.concept_id) + '">Open concept detail ↗</a></div></article>';
  }).join('');
  $('liveGallery').style.display = job.gallery_url ? '' : 'none';
  $('stopJob').onclick = stopJob;
  $('mpThumb').removeAttribute('src'); $('mpThumb').removeAttribute('data-concept-id'); thumbConceptId = '';
  stepsKey = '';
}
function updateActive(job) {
  activeJob = job || null; activeConcepts = {};
  if (!job) { startBtn.disabled = false; studioHero.hidden = false; liveAtelier.hidden = true; activeKey = ''; stepsKey = ''; activeBox.className = 'now-playing'; return; }
  startBtn.disabled = true; studioHero.hidden = true; liveAtelier.hidden = false;
  const list = job.live_concepts || []; list.forEach(c => { activeConcepts[c.concept_id] = c; });
  const key = shellKey(job, list); if (key !== activeKey) { activeKey = key; renderActiveShell(job, list); }
  const stage = deriveStage(job); const activeIndex = activeStepIndex(job, stage); const labels = stepsFor(job);
  const sk = job.id + '|' + labels.length + '|' + activeIndex;
  if (sk !== stepsKey) { stepsKey = sk; $('mpSteps').innerHTML = buildSteps(activeIndex, labels, iconsFor(job)); }
  const stageLabels = job.oil_painting ? ['Explore Ideas','Analyze Visuals','Compose Scene','Paint Details','Finalize'] : ['Explore Ideas','Analyze Visuals','Compose Scene','Finalize'];
  const stepName = stageLabels[Math.min(activeIndex, stageLabels.length - 1)] || stageLabels[0];
  $('mpNote').textContent = stepName;
  const selected = list.find(c => c.status === 'painting') || list[0] || null;
  if (selected) {
    if (thumbConceptId !== selected.concept_id) {
      thumbConceptId = selected.concept_id; const thumb = $('mpThumb'); thumb.dataset.conceptId = selected.concept_id; const prev = selected.preview_url || job.preview_url || '';
      if (prev) { thumb.src = prev; thumb.dataset.preview = prev; } else { thumb.removeAttribute('src'); thumb.dataset.preview = ''; }
    } else {
      const thumb = $('mpThumb'); const prev = selected.preview_url || job.preview_url || '';
      if (!selected.has_live_frame && prev && thumb.dataset.preview !== prev) { thumb.dataset.preview = prev; thumb.src = prev; }
    }
  }
  let title = 'Thinking about the scene…', hint = 'This may take a moment.';
  if (activeIndex === 0) title = 'Looking through your sources…';
  else if (activeIndex === 1) title = 'Thinking about the scene…';
  else if (activeIndex === 2) title = job.oil_painting ? 'Picturing possibilities…' : 'Creating your final images…';
  else if (activeIndex === 3 && job.oil_painting) title = (selected ? conceptDetail(selected) : 'Laying down the oil') + '…';
  else if (activeIndex >= 3) { title = 'Finishing touches…'; hint = 'Almost ready…'; }
  else if (selected) title = conceptDetail(selected) + '…';
  if (job.oil_painting && selected && selected.status === 'painting') title = conceptDetail(selected) + '…';
  $('mpStatusTitle').textContent = title; $('mpStatusHint').textContent = hint;
  const painting = list.filter(c => c.status === 'painting').length; const ready = list.filter(c => c.status === 'completed').length; const total = list.length || 1;
  const pills = [];
  if (painting) pills.push('<span class="live-pill">● ' + painting + ' painting</span>');
  if (ready) pills.push('<span class="live-pill green">● ' + ready + ' ready</span>');
  if (!painting && !ready) pills.push('<span class="live-pill">● ' + total + ' in progress</span>');
  pills.push('<span class="live-pill">elapsed ' + elapsed(job) + '</span>');
  $('livePills').innerHTML = pills.join('');
  const gal = $('liveGallery'); if (gal) { if (job.gallery_url) { gal.href = job.gallery_url; gal.style.display = ''; } else gal.style.display = 'none'; }
  document.querySelectorAll('.live-card').forEach(card => {
    const c = activeConcepts[card.dataset.conceptId]; if (!c) return;
    const pct = c.progress_pct; const pctText = pct != null ? Math.round(pct) + '%' : (c.status === 'completed' ? '✓' : '—');
    const status = card.querySelector('.card-status'); if (status) { status.textContent = '● ' + conceptLabel(c.status) + (c.status === 'painting' && pct != null ? ' · ' + Math.round(pct) + '%' : ''); status.className = 'live-pill card-status' + (c.status === 'completed' ? ' green' : ''); }
    const friendly = card.querySelector('.friendly'); if (friendly) friendly.textContent = conceptDetail(c);
    const pctEl = card.querySelector('.pct'); if (pctEl) pctEl.textContent = pctText;
    const bar = card.querySelector('.progress span'); if (bar) bar.style.width = (pct != null ? pct : (c.status === 'completed' ? 100 : 3)) + '%';
    const foot = card.querySelector('.foot-note'); if (foot) foot.textContent = (c.status === 'completed' ? 'Your image is ready' : (c.status === 'painting' ? 'Oil is meeting canvas' : (c.status === 'ready' ? 'Using the generated image' : (c.status === 'generating' ? 'Creating references' : 'Thinking'))));
    const img = card.querySelector('img.live-frame-img'); const prev = c.preview_url || job.preview_url || '';
    if (img && !c.has_live_frame && prev && img.dataset.preview !== prev) { img.dataset.preview = prev; img.src = prev; }
  });
  const halo = $('mpHalo'), fill = $('mpTrackFill');
  if (halo && !window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
    const t = performance.now() / 1000; const pulse = .5 + .5 * Math.sin(t * 2.25);
    halo.style.opacity = (.35 + pulse * .35).toFixed(3); halo.style.transform = 'scale(' + (1 + pulse * .09).toFixed(3) + ')';
    if (fill) { fill.style.backgroundPosition = ((t * 22) % 200) + '% 0'; fill.style.boxShadow = '0 0 ' + (10 + pulse * 16) + 'px rgba(239,190,111,' + (.24 + pulse * .28).toFixed(2) + ')'; }
  }
}
function initRibbon() {
  const canvas = $('mpRibbon'); if (!canvas) return; const ctx = canvas.getContext('2d'); const W = 1120, H = 162, DPR = 1;
  canvas.width = W * DPR; canvas.height = H * DPR; ctx.scale(DPR, DPR);
  function hash(n) { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); }
  const particles = []; for (let i = 0; i < 82; i++) particles.push({u:hash(i+1), off:hash(i+37)*2-1, size:.45+hash(i+53)*1.7, phase:hash(i+71)*Math.PI*2, speed:.5+hash(i+89)*1.65, stream:i%2, spark:hash(i+101)});
  const dust = []; for (let i = 0; i < 36; i++) dust.push({u:hash(i+201), y:.1+hash(i+223)*.8, size:.4+hash(i+241)*1.2, phase:hash(i+263)*Math.PI*2, speed:.35+hash(i+281)*1.1});
  function streamY(x, t, stream) { const u=x/W; const common=Math.sin(u*Math.PI*2.65+t*.5)*(stream?15:19)+Math.sin(u*Math.PI*5.4-t*.32+stream*1.3)*4.8; const bend=(stream?-1:1)*((u-.48)*(u-.48)*106-12); return H*.5+common+bend+(stream?-7:7); }
  function wavePath(stream,t){ctx.beginPath();for(let i=0;i<=230;i++){const x=i/230*W,y=streamY(x,t,stream);if(i===0)ctx.moveTo(x,y);else ctx.lineTo(x,y);}}
  function draw(t) {
    ctx.clearRect(0,0,W,H); ctx.save(); ctx.globalCompositeOperation='lighter';
    for (const d of dust) { const x=d.u*W+Math.sin(t*.2+d.phase)*10, y=d.y*H+Math.sin(t*.45+d.phase)*3, a=.08+.16*(.5+.5*Math.sin(t*d.speed+d.phase)); ctx.fillStyle=d.u<.55?`rgba(255,214,148,${a})`:`rgba(153,180,255,${a})`; ctx.beginPath(); ctx.arc(x,y,d.size,0,Math.PI*2); ctx.fill(); }
    for (const stream of [0,1]) { const g=ctx.createLinearGradient(0,0,W,0); if(stream===0){g.addColorStop(0,'rgba(161,117,62,0)');g.addColorStop(.2,'rgba(225,171,99,.35)');g.addColorStop(.46,'rgba(255,209,135,.88)');g.addColorStop(.68,'rgba(205,179,175,.38)');g.addColorStop(1,'rgba(131,158,255,0)');}else{g.addColorStop(0,'rgba(153,165,240,0)');g.addColorStop(.28,'rgba(148,162,235,.34)');g.addColorStop(.55,'rgba(182,185,255,.76)');g.addColorStop(.81,'rgba(165,142,213,.30)');g.addColorStop(1,'rgba(162,160,245,0)');} for(const [width,alpha,blur] of [[20,.035,20],[7,.10,14],[1.2,.87,6]]){ctx.save();ctx.globalAlpha=alpha;ctx.strokeStyle=g;ctx.lineWidth=width;ctx.shadowColor=stream===0?'#e7aa5f':'#8398ff';ctx.shadowBlur=blur;wavePath(stream,t);ctx.stroke();ctx.restore();} }
    const ox=W*.49+Math.sin(t*.33)*5, oy=H*.53+Math.cos(t*.41)*3; const orb=ctx.createRadialGradient(ox,oy,0,ox,oy,52); orb.addColorStop(0,'rgba(255,232,178,.4)'); orb.addColorStop(.25,'rgba(255,194,107,.2)'); orb.addColorStop(1,'rgba(255,194,107,0)'); ctx.fillStyle=orb; ctx.beginPath(); ctx.arc(ox,oy,54,0,Math.PI*2); ctx.fill();
    for(const p of particles){const x=p.u*W+Math.sin(t*.25+p.phase)*14,y=streamY(x,t,p.stream)+p.off*(6+p.spark*13)+Math.sin(t*.7+p.phase)*3,lum=.38+.55*(.5+.5*Math.sin(t*p.speed+p.phase)),gold=p.stream===0;const color=gold?`rgba(255,${Math.round(190+p.spark*40)},${Math.round(110+p.spark*56)},${lum})`:`rgba(${Math.round(136+p.spark*40)},${Math.round(160+p.spark*36)},255,${lum*.82})`;ctx.fillStyle=color;ctx.beginPath();ctx.arc(x,y,p.size,0,Math.PI*2);ctx.fill();}
    ctx.restore();
  }
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) { draw(0); return; }
  let start = null; function loop(now) { requestAnimationFrame(loop); if (!activeJob || liveAtelier.hidden) { start = null; return; } if (start === null) start = now; draw((now - start) / 1000); } requestAnimationFrame(loop);
}
function refreshLiveFrames() {
  if (!activeJob || !activeJob.gallery_url) return;
  const base = String(activeJob.gallery_url).replace(/\/$/, '');
  document.querySelectorAll('img.live-frame-img').forEach(img => {
    const c = activeConcepts[img.dataset.conceptId]; if (!c || !c.has_live_frame) return;
    if (img.dataset.loading === '1') return; img.dataset.loading = '1';
    const loader = new Image(); loader.onload = () => { img.src = loader.src; img.dataset.loading = '0'; }; loader.onerror = () => { img.dataset.loading = '0'; };
    loader.src = base + '/frame/' + encodeURIComponent(c.concept_id) + '?t=' + Date.now();
  });
}
async function stopJob() { formError.textContent = ''; try { await postJson('/api/stop', {}); await loadState(); } catch (err) { formError.textContent = err.message; } }
async function loadState() {
  try {
    const r = await fetch('/api/state', {cache:'no-store'}); const state = await r.json(); fillForm(state);
    if (state.generator) document.querySelectorAll('.engine-line').forEach(el => { el.textContent = (state.generator.backend || 'local') + ' · ' + (state.generator.model || 'generator') + (state.generator.hires ? ' · hi-res ' + state.generator.hires_max_side + ' px' : ''); });
    updateActive(state.active);
  } catch (err) { formError.textContent = 'Studio connection failed: ' + err.message; }
}
startBtn.addEventListener('click', async () => {
  formError.textContent = '';
  const sources = Array.from(sourceChecks.querySelectorAll('input:checked')).map(x => x.value);
  if (!subject.value.trim()) { formError.textContent = 'Enter something to paint.'; return; }
  if (!sources.length) { formError.textContent = 'Choose at least one inspiration source.'; return; }
  if (!styleSelect.value) { formError.textContent = 'Choose a style.'; return; }
  try { await postJson('/api/run', {subject: subject.value.trim(), sources, style: styleSelect.value, aspect: aspect.value, concepts: conceptsInput.value, resolution: resolution.value, oil_painting: oilPainting.checked}); await loadState(); }
  catch (err) { formError.textContent = err.message; }
});
oilPainting.addEventListener('change', updateOilCopy); conceptsInput.addEventListener('input', updateOilCopy);
initRibbon(); loadState(); setInterval(loadState, 1200); setInterval(refreshLiveFrames, 450); setInterval(() => { if (activeJob) updateActive(activeJob); }, 120);
</script></body></html>
"""


def render_studio_page(artworks: list[dict[str, Any]], hero_url: str | None = None) -> str:
    hero_img = f'<img class="bg" src="{_e(hero_url)}" alt="Latest Nocturne painting">' if hero_url else ""
    cards = "".join(_studio_archive_card(artwork, i) for i, artwork in enumerate(artworks[:3]))
    if not cards:
        cards = '<div class="empty-state" style="grid-column:1/-1">The archive is still empty. Your first painting will appear here.</div>'
    return (
        STUDIO_PAGE_TEMPLATE_V3.replace("__STUDIO_CSS__", STUDIO_CSS)
        .replace("__HERO_IMG__", hero_img)
        .replace("__ARCHIVE_CARDS__", cards)
    )


def _gallery_card(artwork: dict[str, Any]) -> str:
    title = artwork.get("title") or artwork.get("concept_id") or "Untitled"
    width, height = artwork.get("width"), artwork.get("height")
    size = f"{width} × {height}" if width and height else (f"{width} px" if width else "")
    meta_parts = [str(artwork.get("style") or "—")]
    if size:
        meta_parts.append(size)
    second = []
    if artwork.get("seed") is not None:
        second.append(f"Seed {artwork.get('seed')}")
    second.append(f"{int(artwork.get('concept_count') or 1)} concept{'s' if int(artwork.get('concept_count') or 1) != 1 else ''}")
    search = " ".join(str(artwork.get(k) or "") for k in ("title", "style", "subject", "run_id", "concept_id")).lower()
    status = str(artwork.get("status") or "completed")
    return (
        f'<article class="gallery-card" data-status="{_e(status)}" data-search="{_e(search)}">'
        f'<a class="image-wrap" href="{_e(artwork.get("details_url") or "/gallery")}"><img loading="lazy" src="{_e(artwork.get("final_url") or "")}" alt="{_e(title)}">'
        f'<span class="status {_e(status)}">{_e(status)}</span></a>'
        f'<div class="body"><h2><a href="{_e(artwork.get("details_url") or "/gallery")}">{_e(title)}</a></h2>'
        f'<div class="meta">{_e(" · ".join(meta_parts))}<br>{_e(" · ".join(second))}</div>'
        f'<div class="foot"><span>{int(artwork.get("board_ideas") or 0)} board ideas · {int(artwork.get("candidates") or 0)} candidates</span>'
        f'<a href="{_e(artwork.get("details_url") or "/gallery")}">Details →</a></div></div></article>'
    )


def render_gallery_page(artworks: list[dict[str, Any]]) -> str:
    cards = "".join(_gallery_card(artwork) for artwork in artworks)
    if not cards:
        cards = '<div class="empty-state gallery-empty">The archive is still empty. Paint something and it will appear here.</div>'
    return (
        GALLERY_PAGE_TEMPLATE.replace("__GALLERY_CSS__", GALLERY_CSS)
        .replace("__COUNT__", str(len(artworks)))
        .replace("__CARDS__", cards)
    )


def _thumb(media: dict[str, Any] | None, label: str, *, chosen: bool = False) -> str:
    if not media:
        return ""
    return (
        f'<div class="thumb-wrap{" chosen" if chosen else ""}">'
        f'<a href="{_e(media.get("url"))}" target="_blank" rel="noopener"><img loading="lazy" src="{_e(media.get("url"))}" alt="{_e(label)}"></a>'
        f'<a class="thumb-dl" href="{_e(media.get("download_url"))}" download title="Download {_e(label)}">↓</a>'
        f'<span class="thumb-cap">{_e(label)}</span></div>'
    )


def _variant_html(variant: dict[str, Any]) -> str:
    thumbs: list[str] = []
    if variant.get("final"):
        thumbs.append(_thumb(variant["final"], "Re-roll final"))
    if variant.get("reference"):
        thumbs.append(_thumb(variant["reference"], "Re-roll reference"))
    for i, item in enumerate(variant.get("candidates") or [], start=1):
        thumbs.append(_thumb(item, f"Candidate {i}"))
    for item in variant.get("stages") or []:
        thumbs.append(_thumb(item, item.get("caption") or item.get("name") or "stage"))
    meta = []
    if variant.get("seed") is not None:
        meta.append(f"seed {variant.get('seed')}")
    if variant.get("similarity") is not None:
        meta.append(f"similarity {variant.get('similarity')}/64")
    parts = [
        '<div class="variant-card"><div class="variant-head"><div>'
        f'<h3>{_e(variant.get("variant_id") or "Re-roll")} · {_e(variant.get("title") or "")}</h3>'
        f'<div class="variant-meta">{_e(" · ".join(meta))}</div></div>{_status_pill(variant.get("status"))}</div>'
    ]
    if variant.get("error"):
        parts.append(f'<div class="variant-error">{_e(variant.get("error"))}</div>')
    if thumbs:
        parts.append('<div class="variant-thumbs">' + "".join(thumbs) + "</div>")
    parts.append("</div>")
    return "".join(parts)


def _detail_concept_section(concept: dict[str, Any], detail: dict[str, Any], index: int, total: int) -> str:
    run_id = str(detail.get("run_id") or "")
    oil = bool(detail.get("oil_painting", True))
    title = concept.get("title") or concept.get("concept_id") or f"Concept {index}"
    final = concept.get("final")
    reference = concept.get("reference")
    ideas = concept.get("ideas") or []
    candidates = concept.get("candidates") or []
    stages = concept.get("stages") or []
    selected_candidate = next((i for i, item in enumerate(candidates, start=1) if item.get("selected")), None)
    chosen = candidates[selected_candidate - 1] if selected_candidate else (candidates[0] if candidates else None)
    if final:
        size = f'{concept.get("width")} × {concept.get("height")}' if concept.get("width") and concept.get("height") else "final image"
        frame_detail = "oil on hydrogen canvas" if oil else "AI-generated original · no oil pass"
        frame = f'<div class="painting-frame"><img src="{_e(final["url"])}" alt="{_e(title)} final {"oil painting" if oil else "generated image"}"><div class="frame-foot"><span>{_e(size)} · {frame_detail}</span><div class="links"><a href="{_e(final["url"])}" target="_blank" rel="noopener">Open full size ↗</a><a href="{_e(final["download_url"])}" download>Download PNG ↓</a></div></div></div>'
    else:
        frame = '<div class="painting-frame empty">No final painting was saved for this concept.</div>'
    originality = concept.get("originality_check") or {}
    if originality.get("hamming_distance") is not None:
        originality_text = f'{originality.get("hamming_distance")} / 64 bits from nearest reference'
    else:
        originality_text = "—"
    style = concept.get("style") or detail.get("style") or "—"
    seed = concept.get("seed") if concept.get("seed") is not None else "—"
    providers = ", ".join(str(item) for item in (concept.get("source_providers") or [])) or "shared board"
    rationale = concept.get("rationale") or ""
    quote = ""
    if rationale:
        candidate_note = f"VLM quality rationale · chosen candidate {selected_candidate} of {len(candidates)}" if selected_candidate else "VLM quality rationale"
        quote = f'<p class="quote">“{_e(rationale)}”<small>{_e(candidate_note)}</small></p>'
    reroll = ""
    if concept.get("status") == "completed":
        reroll_label = "Re-roll &amp; repaint" if oil else "Re-roll image"
        reroll = f'<button class="btn outline reroll-btn" type="button" data-run="{_e(run_id)}" data-concept="{_e(concept.get("concept_id"))}">{reroll_label}</button>'
    final_btn = f'<a class="btn gold" href="{_e(final["download_url"])}" download>Download final {"painting" if oil else "image"} ↓</a>' if final else ""
    gallery_btn = '<a class="btn plain" href="/gallery">Open the archive ↗</a>'
    idea_line = ""
    if ideas:
        idea_imgs = "".join(f'<img src="{_e(item["url"])}" alt="{_e(item.get("title") or item.get("name") or "idea")}">' for item in ideas[:3])
        idea_line = f'<div class="idea-line">{idea_imgs}<span>{len(ideas)} inspiration ideas used · {_e(providers)}</span></div>'

    idea_thumbs = "".join(_thumb(item, item.get("title") or item.get("name") or "idea") for item in ideas)
    if not idea_thumbs:
        idea_thumbs = '<div class="note">No board thumbnails were recorded for this concept.</div>'
    generation: list[str] = []
    for i, item in enumerate(candidates, start=1):
        generation.append(_thumb(item, f"Candidate {i}", chosen=item.get("selected", False)))
    for item in stages:
        generation.append(_thumb(item, item.get("caption") or item.get("name") or "High-res stage"))
    generation_html = "".join(generation) or '<div class="note">No generated candidates were recorded.</div>'
    ref_html = _thumb(reference, "Chosen generated reference") if reference else '<div class="note">No chosen reference was recorded.</div>'
    ref_note = ""
    if reference:
        ref_note = "Original AI-generated reference"
        if concept.get("width") and concept.get("height"):
            ref_note += f' · {concept.get("width")} × {concept.get("height")}'
        ref_note += " · used only for the oil pass" if oil else " · selected as the final image"

    links = detail.get("links") or {}
    downloads = detail.get("download_links") or {}
    take_links: list[str] = []
    for key, label in (
        ("zip", "paintings.zip"),
        ("contact_sheet", "contact-sheet.jpg"),
        ("result", "result.json"),
        ("run_log", "run.log"),
        ("board", "inspiration_board.html"),
        ("gallery", "live.html"),
    ):
        url = (links.get(key) or downloads.get(key)) if key in {"board", "gallery"} else (downloads.get(key) or links.get(key))
        if url:
            is_download = key in {"zip", "contact_sheet", "result", "run_log"}
            extra = " download" if is_download else ' target="_blank" rel="noopener"'
            take_links.append(f'<a href="{_e(url)}"{extra}><span>{label}</span><span>↓</span></a>' if is_download else f'<a href="{_e(url)}" target="_blank" rel="noopener"><span>{label}</span><span>↗</span></a>')
    take_html = "".join(take_links) or '<div class="note">No root artifacts were recorded.</div>'
    passage = (
        f'<section class="passage"><div class="passage-head"><h2>{"From board to canvas" if oil else "From board to final image"}</h2>'
        '<span class="hint">THE OTHER IMAGES BEHIND THIS PAINTING · CLICK ANY ONE TO OPEN · ↓ DOWNLOAD</span></div>'
        '<div class="passage-grid">'
        f'<div class="stage-card"><div class="label">01 · Inspiration board</div><div class="thumbs">{idea_thumbs}</div>'
        f'<div class="note">{len(ideas)} board ideas used · {_e(providers)}</div>'
        + (f'<a class="download" href="{_e(links.get("board"))}" target="_blank" rel="noopener">Open inspiration board ↗</a>' if links.get("board") else "")
        + '</div>'
        f'<div class="stage-card"><div class="label">02 · {"Generated candidates" if len(candidates) > 1 else "Generated reference"}</div><div class="thumbs grid2">{generation_html}</div>'
        + (f'<div class="note">{len(candidates)} candidates · candidate {selected_candidate} is the VLM choice · similarity {chosen.get("similarity")}/64</div>' if chosen and chosen.get("similarity") is not None else '<div class="note">1 generated reference · used directly</div>')
        + '</div>'
        f'<div class="stage-card"><div class="label">03 · Chosen reference</div><div class="thumbs single-thumb">{ref_html}</div>'
        + (f'<div class="note">{_e(ref_note)}</div><a class="download" href="{_e(reference["download_url"])}" download>Download reference PNG ↓</a>' if reference else "")
        + '</div>'
        f'<div class="stage-card"><div class="label">04 · Take it with you</div><div class="dl-list">{take_html}</div>'
        '<div class="note">Complete bundle + documentation</div></div>'
        '</div></section>'
    )
    variants = concept.get("variants") or []
    variant_html = ""
    if variants:
        variant_html = (
            '<section class="variants"><div class="variants-head"><h2>Re-rolls</h2>'
            '<span>ALTERNATIVE SEEDS · SAME SAVED BRIEF</span></div>'
            + "".join(_variant_html(variant) for variant in variants) + "</section>"
        )
    subtitle = detail.get("theme") or detail.get("subject") or ""
    title_attr = f' id="{_e(concept.get("concept_id"))}"' if total > 1 else ""
    return (
        f'<section class="detail-section"{title_attr}>'
        '<div class="hero">' + frame +
        '<div class="info"><div class="eyebrow">Nocturne · from the shared board</div>'
        f'<h1>{_e(title)}</h1><p class="subtitle">“{_e(subtitle)}”</p>'
        '<div class="meta-grid">'
        f'<div class="meta"><label>Style</label><b><span class="dot">◆</span>{_e(style)}</b></div>'
        f'<div class="meta"><label>Seed</label><b>{_e(seed)}</b></div>'
        f'<div class="meta"><label>Concept</label><b>{_e(concept.get("concept_id"))} · {index} of {total}</b></div>'
        f'<div class="meta"><label>Originality</label><b>{_e(originality_text)}</b></div>'
        f'<div class="meta"><label>Completed</label><b>{_e(_pretty_time(detail.get("completed_at") or detail.get("updated_at")))}</b></div>'
        + (
            f'<div class="meta"><label>Painting time</label><b>{_e(_duration(concept.get("paint_duration_s")))} · Hydrogen Brush</b></div>'
            if oil else '<div class="meta"><label>Output</label><b>Generated image only</b></div>'
        )
        + '</div>' + quote +
        f'<div class="actions">{final_btn}{reroll}{gallery_btn}</div>' + idea_line +
        '</div></div>' + passage + variant_html + '</section>'
    )


def render_run_detail_page(detail: dict[str, Any]) -> str:
    concepts = detail.get("concepts") or []
    run_id = str(detail.get("run_id") or "")
    subject = detail.get("subject") or run_id
    tabs = ""
    if len(concepts) > 1:
        tabs = '<div class="concept-tabs">' + "".join(
            f'<a class="concept-tab" href="#{_e(concept.get("concept_id"))}">{_e(concept.get("title") or concept.get("concept_id"))}</a>'
            for concept in concepts
        ) + "</div>"
    sections = "".join(_detail_concept_section(concept, detail, i, len(concepts)) for i, concept in enumerate(concepts, start=1))
    if not sections:
        sections = '<div class="empty-state">This run has no concept artifacts recorded. Use the link below to return to the archive.</div>'
    error = detail.get("error") or ""
    if isinstance(error, dict):
        error = json.dumps(error, ensure_ascii=False)
    error_html = f'<div class="form-error">Run error: {_e(error)}</div>' if error else ""
    status = detail.get("status")
    header = (
        '<header class="top"><a class="brand" href="/"><img class="brand-logo" src="/assets/nocturne-logo.svg" alt="Nocturne logo"><span class="brand-name">NOCTURNE</span><span class="brand-sub">Painter Studio</span></a>'
        '<nav><a href="/">Studio</a><a class="active" href="/gallery">Gallery</a></nav></header>'
        f'<div class="crumb"><span><a href="/gallery">← The Archive</a> &nbsp;/&nbsp; {_e(subject)}</span><span>{_e(run_id)} &nbsp;·&nbsp; {_status_pill(status)}</span></div>'
        + tabs
    )
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{_e(subject)} · Nocturne</title><link rel="icon" type="image/svg+xml" href="/assets/nocturne-favicon.svg"><link rel="icon" type="image/png" href="/assets/nocturne-favicon.png"><style>{DETAIL_CSS}</style></head><body><div class="page">'
        + header + error_html + sections +
        '<div class="page-footer"><span>NOCTURNE · DETAIL — THE STAGE</span><span>LOCAL-ONLY ART PRACTICE</span></div>'
        '</div><div class="form-error" id="detailError" role="alert"></div><script>'
        "document.querySelectorAll('.reroll-btn').forEach(btn => btn.addEventListener('click', async () => {"
        "const errorBox = document.getElementById('detailError'); errorBox.textContent = '';"
        "const original = btn.textContent; btn.disabled = true; btn.textContent = 'Starting re-roll…';"
        "try { const response = await fetch('/api/reroll', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({run_id:btn.dataset.run, concept_id:btn.dataset.concept})});"
        "let data = {}; try { data = await response.json(); } catch (_) {}"
        "if (!response.ok) throw new Error(data.error || ('HTTP ' + response.status));"
        "btn.textContent = 'Re-roll started'; errorBox.textContent = 'Re-roll started. Returning to the Studio control room…'; setTimeout(() => { window.location.href = '/'; }, 900);"
        "} catch (err) { btn.disabled = false; btn.textContent = original; errorBox.textContent = err.message; }"
        "}));"
        '</script></body></html>'
    )


def render_not_found_page(message: str = "That run was not found.") -> str:
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>Not found · Nocturne</title><link rel="icon" type="image/svg+xml" href="/assets/nocturne-favicon.svg"><link rel="icon" type="image/png" href="/assets/nocturne-favicon.png"><style>{DETAIL_CSS}</style></head><body><div class="page">'
        '<header class="top"><a class="brand" href="/"><img class="brand-logo" src="/assets/nocturne-logo.svg" alt="Nocturne logo"><span class="brand-name">NOCTURNE</span><span class="brand-sub">Painter Studio</span></a>'
        '<nav><a href="/">Studio</a><a href="/gallery">Gallery</a></nav></header>'
        f'<div class="empty-state" style="margin-top:40px"><h1 style="font-family:Georgia,serif;font-weight:400;font-size:42px;margin:0 0 10px">Not found</h1><p>{_e(message)}</p>'
        '<div class="actions" style="justify-content:center"><a class="btn gold" href="/">Return to the Studio</a><a class="btn outline" href="/gallery">Open the Archive</a></div></div>'
        '</div></body></html>'
    )


TYPE_V2_CSS = r"""
.top { height:86px; }
.brand { align-items:center; gap:13px; }
.brand-logo { width:44px; height:44px; display:block; }
.brand-name { font-size:25px; }
.brand-sub { font-size:11px; padding-left:14px; }
nav { font-size:13px; gap:32px; }
.nav-engine { font-size:10px; }
.footer { font-size:11px; margin-top:22px; padding-top:14px; }
.pill { font-size:10px; padding:5px 10px; }
.btn { font-size:12px; padding:11px 16px; }
"""


STUDIO_V2_CSS = TYPE_V2_CSS + r"""
.hero { height:682px; }
.hero > img.bg { opacity:.92; }
.hero-content { padding:114px 43px 0; width:720px; max-width:calc(100% - 86px); }
.eyebrow { font-size:11px; letter-spacing:.24em; }
.hero h1 { font-size:67px; line-height:1.02; margin:18px 0 12px; }
.hero h1 em { color:var(--gold2); }
.lead { color:#c2b5a1; font-size:17px; line-height:1.65; max-width:560px; margin-bottom:18px; }
.compose { width:665px; max-width:100%; padding:19px 21px 15px; }
.subject { font-size:24px; height:48px; padding-bottom:11px; }
.form-row { grid-template-columns:1.5fr .9fr .6fr .7fr .6fr; gap:9px; margin-top:13px; }
.field label { color:#a3937e; font-size:11px; letter-spacing:.14em; margin-bottom:5px; font-weight:600; }
select, input[type=number] { padding:8px 7px; font-size:13px; }
.source-row { gap:6px; margin-top:13px; }
.source-chip { padding:5px 10px; font-size:11px; letter-spacing:.05em; }
.actions { margin-top:16px; gap:13px; }
.btn.gold { color:#1d160a; background:linear-gradient(105deg,var(--gold2),#c49756); box-shadow:0 8px 23px rgba(203,161,99,.14); }
.note { color:#9a8a73; font-size:12px; }
.live-stage { position:absolute; z-index:4; right:42px; top:125px; width:630px; background:rgba(10,9,8,.77); border:1px solid var(--line); padding:17px 17px 14px; backdrop-filter:blur(17px); box-shadow:0 24px 70px rgba(0,0,0,.35); }
.live-head { display:flex; justify-content:space-between; align-items:center; gap:14px; margin-bottom:10px; }
.live-title { display:flex; align-items:center; gap:11px; }
.live-title .dot { width:9px; height:9px; border-radius:50%; background:#ffcc77; box-shadow:0 0 0 5px rgba(255,204,119,.14); flex:0 0 auto; }
.live-title h2 { margin:0; font-family:Georgia,serif; font-weight:400; font-size:22px; letter-spacing:-.01em; }
.live-title span { color:#a5957f; font-size:11px; letter-spacing:.12em; text-transform:uppercase; }
.live-pill { color:#ffe0a6; border:1px solid rgba(240,190,110,.43); border-radius:100px; padding:5px 10px; font-size:10px; letter-spacing:.1em; text-transform:uppercase; white-space:nowrap; background:rgba(10,9,7,.6); }
.live-canvas { position:relative; overflow:hidden; border:1px solid rgba(227,190,131,.26); background:#12100d; height:354px; }
.live-canvas img { width:100%; height:100%; object-fit:cover; display:block; filter:saturate(.92); }
.live-canvas::after { content:""; position:absolute; inset:0; background:linear-gradient(to top,rgba(6,5,4,.86),transparent 43%); pointer-events:none; }
.live-badge { position:absolute; left:13px; top:12px; z-index:2; color:#ffdf9d; border:1px solid rgba(240,190,110,.38); border-radius:100px; padding:5px 9px; background:rgba(8,7,5,.56); font-size:10px; letter-spacing:.11em; text-transform:uppercase; backdrop-filter:blur(8px); }
.canvas-caption { position:absolute; left:16px; right:16px; bottom:13px; z-index:2; display:flex; justify-content:space-between; align-items:flex-end; gap:15px; }
.canvas-caption strong { display:block; font-family:Georgia,serif; font-size:23px; font-weight:400; margin-bottom:3px; }
.canvas-caption span { color:#d0c1aa; font-size:11px; letter-spacing:.04em; }
.stage-text { white-space:pre-line; }
.stages { display:grid; grid-template-columns:repeat(4,1fr); gap:0; margin-top:12px; }
.stage { color:#8f806b; font-size:11px; letter-spacing:.1em; text-transform:uppercase; padding-top:7px; border-top:3px solid rgba(220,190,140,.18); }
.stage.done { color:#bea881; border-color:#a78651; } .stage.now { color:var(--gold2); border-color:var(--gold2); font-weight:650; }
.live-foot { display:flex; justify-content:space-between; align-items:center; gap:12px; margin-top:11px; color:#a99a85; font-size:12px; }
.live-foot .actions { margin:0; gap:7px; } .live-foot .btn { padding:7px 10px; font-size:10px; }
.atelier[hidden], .hero[hidden] { display:none !important; }
.atelier { padding-bottom:2px; }
.atelier-head { display:flex; align-items:flex-end; justify-content:space-between; gap:24px; padding:22px 0 15px; }
.atelier-head .eyebrow { margin-bottom:8px; }
.atelier-head h1 { font-family:Georgia,"Times New Roman",serif; font-weight:400; font-size:44px; line-height:1.02; letter-spacing:-.035em; margin:0 0 6px; }
.atelier-head h1 em { color:var(--gold2); font-weight:400; }
.atelier-head .sub { margin:0; color:#b4a58e; font-size:14px; line-height:1.5; }
.atelier-head .sub b { color:#d8c8af; font-weight:550; }
.head-right { display:flex; align-items:center; gap:9px; flex-wrap:wrap; justify-content:flex-end; padding-bottom:4px; }
.atelier-pills { display:flex; gap:8px; flex-wrap:wrap; align-items:center; }
.atelier-overall { display:flex; align-items:center; gap:22px; border:1px solid var(--line); background:rgba(13,11,9,.8); padding:10px 15px; margin-bottom:14px; }
.atelier-overall .label { color:#9f8e75; font-size:10px; letter-spacing:.13em; text-transform:uppercase; white-space:nowrap; }
.overall-stages { display:flex; gap:18px; align-items:center; flex:1; }
.overall-meta { color:#a6977f; font-size:12px; white-space:nowrap; } .overall-meta b { color:var(--gold2); font-weight:550; }
.atelier-grid { display:grid; grid-template-columns:1fr 1fr; gap:14px 17px; }
.atelier-card { border:1px solid var(--line); background:rgba(15,13,10,.86); box-shadow:0 16px 45px rgba(0,0,0,.21); display:flex; flex-direction:column; min-width:0; }
.atelier-card-head { display:flex; align-items:flex-start; justify-content:space-between; gap:13px; padding:12px 14px 8px; }
.concept-no { color:var(--gold); font-size:9px; letter-spacing:.17em; text-transform:uppercase; margin-bottom:4px; }
.atelier-card h2 { margin:0; font-family:Georgia,serif; font-weight:400; font-size:23px; line-height:1.1; letter-spacing:-.02em; }
.atelier-meta { color:#a3937c; font-size:11px; margin-top:4px; }
.atelier-canvas { position:relative; height:246px; margin:0 10px; overflow:hidden; border:1px solid rgba(227,190,131,.22); background:#0f0d0b; }
.atelier-canvas img { width:100%; height:100%; object-fit:cover; display:block; filter:saturate(.92); }
.atelier-canvas::after { content:""; position:absolute; inset:0; background:linear-gradient(to top,rgba(6,5,4,.86),transparent 38%); pointer-events:none; }
.live-chip { position:absolute; left:11px; top:11px; z-index:2; background:rgba(8,7,5,.62); border:1px solid rgba(240,190,110,.36); color:#ffdf9d; border-radius:100px; padding:4px 8px; font-size:9px; letter-spacing:.1em; text-transform:uppercase; backdrop-filter:blur(7px); }
.atelier-card .canvas-caption { left:13px; bottom:11px; right:13px; gap:14px; }
.atelier-card .canvas-caption .stage-text { color:#d3c3ab; font-size:11px; line-height:1.35; }
.atelier-card .pct { font-family:Georgia,serif; font-size:30px; color:var(--gold2); line-height:1; }
.progress { height:3px; margin:11px 10px 0; background:rgba(220,190,140,.16); } .progress span { display:block; height:100%; background:linear-gradient(90deg,#b98d53,var(--gold2)); }
.atelier-card-foot { display:flex; justify-content:space-between; align-items:center; padding:8px 14px 11px; gap:12px; color:#a3937c; font-size:10px; }
.atelier-card-foot a { color:var(--gold2); text-transform:uppercase; letter-spacing:.09em; font-size:9px; }
.also { display:flex; justify-content:space-between; align-items:center; margin-top:13px; border-top:1px solid rgba(227,190,131,.13); padding-top:11px; color:#8f8069; font-size:10px; letter-spacing:.09em; text-transform:uppercase; }
.also b { color:#c5b397; font-weight:550; } .also a { color:var(--gold2); }
.archive { padding:25px 42px 20px; }
.archive-head h2 { font-size:31px; }
.archive-head .side { font-size:12px; }
.work .style { font-size:10px; }
.work h3 { font-size:24px; }
.work .meta { font-size:12px; }
.work .link { font-size:11px; }
.now-idle h3 { font-size:21px; } .now-idle p { font-size:11px; } .now-idle a { font-size:10px; }
@media (max-width:1100px) { .atelier-grid { grid-template-columns:1fr; } .head-right { justify-content:flex-start; } .atelier-head { align-items:flex-start; flex-direction:column; } .live-stage { position:relative; right:auto; top:auto; width:auto; margin:0 42px 22px; } }
@media (max-width:760px) { .hero { height:auto; min-height:780px; padding-bottom:440px; } .hero-content { padding:98px 18px 0; max-width:none; width:100%; } .hero h1 { font-size:45px; } .hero .top { padding:0 18px; } .form-row { grid-template-columns:1fr 1fr; } .live-stage { margin:0 18px 18px; } .archive { padding:22px 18px; } .works { grid-template-columns:1fr; } .work.big { grid-template-columns:196px 1fr; } }
"""


GALLERY_V2_CSS = TYPE_V2_CSS + r"""
.intro { padding:28px 0 21px; }
.intro .eyebrow { font-size:11px; letter-spacing:.22em; }
.intro h1 { font-size:61px; margin-bottom:12px; }
.intro .lead { font-size:16px; line-height:1.6; max-width:680px; }
.controls { gap:8px; }
.search { width:265px; font-size:14px; padding:11px 13px; }
.filter { font-size:11px; padding:9px 12px; }
.gallery-grid { gap:21px 18px; }
.gallery-card .image-wrap img { height:202px; }
.gallery-card .status { font-size:10px; padding:5px 9px; top:11px; right:11px; }
.gallery-card .body { padding-top:12px; }
.gallery-card h2 { font-size:25px; line-height:1.12; margin-bottom:7px; }
.gallery-card .meta { font-size:13px; line-height:1.5; margin-bottom:9px; }
.gallery-card .foot { font-size:11px; padding-top:9px; }
.gallery-card .foot a { font-size:11px; }
"""


DETAIL_V2_CSS = TYPE_V2_CSS + r"""
.crumb { font-size:12px; padding:15px 0 12px; }
.hero { gap:28px; }
.painting-frame img { height:574px; }
.frame-foot { font-size:11px; padding-top:11px; }
.info .eyebrow { font-size:11px; margin-bottom:11px; }
.info h1 { font-size:54px; margin-bottom:10px; }
.subtitle { font-size:19px; margin-bottom:17px; }
.meta-grid { margin-bottom:16px; }
.meta { padding:11px 0 10px; }
.meta label { font-size:11px; margin-bottom:5px; }
.meta b { font-size:14px; }
.quote { font-size:17px; line-height:1.55; padding-left:16px; margin-bottom:14px; }
.quote small { font-size:10px; margin-top:7px; }
.actions .btn { font-size:12px; padding:12px 16px; }
.idea-line { font-size:12px; margin-top:6px; gap:9px; }
.idea-line img { width:36px; height:29px; }
.passage { margin-top:17px; padding-top:15px; }
.passage-head { margin-bottom:11px; }
.passage-head h2 { font-size:27px; }
.passage-head .hint { font-size:11px; }
.passage-grid { gap:12px; }
.stage-card { padding:11px; min-height:144px; }
.stage-card .label { font-size:11px; margin-bottom:8px; }
.thumb-wrap > a > img { height:67px; }
.thumb-wrap .thumb-cap { font-size:10px; margin-top:4px; }
.thumb-wrap .thumb-dl { width:21px; height:21px; font-size:12px; right:4px; bottom:4px; }
.stage-card .note { font-size:11px; margin-top:8px; }
.stage-card .download { font-size:10px; margin-top:7px; }
.dl-list a { font-size:12px; padding-bottom:6px; gap:8px; }
.variants-head h2 { font-size:24px; } .variants-head span { font-size:11px; }
.variant-head h3 { font-size:22px; } .variant-meta { font-size:11px; }
.variant-error { font-size:13px; }
.page-footer { font-size:11px; margin-top:22px; padding-top:14px; }
@media (max-width:1050px) { .hero { grid-template-columns:1fr; } }
"""


STUDIO_CSS = STUDIO_CSS + STUDIO_V2_CSS
GALLERY_CSS = GALLERY_CSS + GALLERY_V2_CSS
DETAIL_CSS = DETAIL_CSS + DETAIL_V2_CSS


STUDIO_PAGE_TEMPLATE_V2 = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Nocturne · Painter Studio</title><link rel="icon" type="image/svg+xml" href="/assets/nocturne-favicon.svg"><link rel="icon" type="image/png" href="/assets/nocturne-favicon.png"><style>__STUDIO_CSS__</style></head>
<body><div class="page">
  <section class="hero" id="studioHero">
    __HERO_IMG__
    <header class="top"><a class="brand" href="/"><img class="brand-logo" src="/assets/nocturne-logo.svg" alt="Nocturne logo"><span class="brand-name">NOCTURNE</span><span class="brand-sub">Painter Studio</span></a><nav><a class="active" href="/">Studio</a><a href="/gallery">Gallery</a><span class="nav-engine engine-line">LOCAL ENGINE</span></nav></header>
    <div class="hero-content">
      <div class="eyebrow">A studio for slow looking</div>
      <h1>Quiet harbors.<br><em>Uncommon light.</em></h1>
      <p class="lead">Describe a place, a mood, a moment. Nocturne gathers the references, writes the scene anew, and paints it in oil.</p>
      <div class="compose">
        <textarea class="subject" id="subject" placeholder="a quiet harbor with sailboats at blue hour"></textarea>
        <div class="form-row">
          <div class="field"><label for="style">Visual style</label><select id="style"></select></div>
          <div class="field"><label for="aspect">Aspect</label><select id="aspect"><option value="auto">Auto</option><option value="landscape">Landscape</option><option value="portrait">Portrait</option><option value="square">Square</option></select></div>
          <div class="field"><label for="concepts">Concept</label><input id="concepts" type="number" min="1" value="1"></div>
          <div class="field"><label for="resolution">Canvas</label><input id="resolution" type="number" min="256" step="32" value="1600"></div>
          <div class="field"><label for="parallel">Parallel</label><input id="parallel" type="number" min="1" value="4"></div>
        </div>
        <div class="source-row" id="sourceChecks"></div>
        <div class="actions"><button id="startBtn" class="btn gold" type="button">Begin painting →</button><span class="note">Local only · your eyes only</span></div>
        <div class="form-error" id="formError" role="alert"></div>
      </div>
    </div>
    <aside class="now-playing" id="activeBox">
      <div class="now-idle"><div class="now-orb">✦</div><div><div class="now-label">● The studio is quiet</div><h3>A fresh canvas awaits.</h3><p>Your next painting begins with a subject.</p><a href="/gallery">Browse the archive →</a></div></div>
    </aside>
  </section>
  <section class="atelier" id="liveAtelier" hidden>
    <header class="top"><a class="brand" href="/"><img class="brand-logo" src="/assets/nocturne-logo.svg" alt="Nocturne logo"><span class="brand-name">NOCTURNE</span><span class="brand-sub">Painter Studio</span></a><nav><a class="active" href="/">Studio</a><a href="/gallery">Gallery</a><span class="nav-engine engine-line">LOCAL ENGINE</span></nav></header>
    <div id="atelierDynamic"></div>
  </section>
  <section class="archive">
    <div class="archive-head"><h2>The archive</h2><div class="side">Recent works <a href="/gallery">View all works →</a></div></div>
    <div class="works">__ARCHIVE_CARDS__</div>
    <div class="footer"><span>NOCTURNE · PAINTER STUDIO</span><span>LOCAL-ONLY ART PRACTICE</span></div>
  </section>
</div>
<script>
const $ = id => document.getElementById(id);
const sourceChecks = $('sourceChecks'), styleSelect = $('style'), aspect = $('aspect');
const conceptsInput = $('concepts'), parallel = $('parallel'), resolution = $('resolution'), subject = $('subject');
const startBtn = $('startBtn'), formError = $('formError'), activeBox = $('activeBox');
let activeJob = null, activeConcepts = {}, activeRenderKey = '';
function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function statusLabel(s) { const m = {running:'Running',stopping:'Stopping',completed:'Completed',failed:'Failed',stopped:'Stopped'}; return m[s] || (s ? String(s).replace(/_/g,' ') : 'ready'); }
function conceptLabel(s) { const m = {painting:'Painting',completed:'Completed',ready:'Reference ready',generating:'Generating',preparing:'Preparing'}; return m[s] || statusLabel(s); }
function fillForm(state) {
  if (sourceChecks.children.length === 0) {
    state.sources.forEach(src => {
      const label = document.createElement('label'); label.className = 'source-chip on';
      const box = document.createElement('input'); box.type = 'checkbox'; box.value = src.id; box.checked = true;
      const text = document.createElement('span'); text.textContent = src.label;
      box.addEventListener('change', () => label.classList.toggle('on', box.checked));
      label.appendChild(box); label.appendChild(text); sourceChecks.appendChild(label);
    });
  }
  if (styleSelect.children.length === 0) {
    const styles = state.styles && state.styles.length ? state.styles : ['expressive painterly oil study'];
    styles.forEach(value => { const option = document.createElement('option'); option.value = value; option.textContent = value.replace(/\b\w/g, c => c.toUpperCase()); styleSelect.appendChild(option); });
    if (state.defaults) {
      styleSelect.value = state.defaults.style || styles[0];
      if (!styleSelect.value) { const option = document.createElement('option'); option.value = state.defaults.style || styles[0]; option.textContent = state.defaults.style || styles[0]; styleSelect.appendChild(option); styleSelect.value = option.value; }
      aspect.value = state.defaults.aspect || 'auto'; conceptsInput.value = Math.max(1, Number(state.defaults.concepts) || 1);
      parallel.value = Number(state.defaults.parallel || 4); resolution.value = Number(state.defaults.resolution || 1600);
    }
  }
}
async function postJson(url, body) {
  const r = await fetch(url, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body || {})});
  let data = null; try { data = await r.json(); } catch (_) {}
  if (!r.ok) throw new Error((data && data.error) || ('HTTP ' + r.status));
  return data;
}
function latestEvent(log) {
  const lines = String(log || '').split('\n').map(x => x.trim()).filter(Boolean);
  for (let i = lines.length - 1; i >= 0; i--) {
    const m = lines[i].match(/^\[([^\]]+)\]\s*(.*)$/); if (!m) continue;
    if (['status:','imagegen_llm_unloaded','imagegen_llm_restored','hydrogen_repo'].includes(m[1])) continue;
    return m[2] || m[1];
  }
  return lines.length ? lines[lines.length - 1] : 'Waiting for the first event…';
}
function deriveStage(job, log) {
  if (!log) return 0;
  if (/\[run_(completed|failed)\]|\[reroll_(completed|failed)\]/.test(log)) return 4;
  let stage = job.kind === 'reroll' ? 2 : 0;
  const checks = [['[board_ready]',1],['[concept_brief_started]',1],['[concept_brief_created]',2],['[imagegen_batch_requested]',2],['[imagegen_worker_started]',2],['[generated_reference_ready]',3],['[paint_started]',3],['[paint_job_started]',3],['[parallel_paint_started]',3]];
  checks.forEach(([needle, value]) => { if (log.includes(needle)) stage = Math.max(stage, value); });
  return stage;
}
function elapsed(job) {
  const start = Date.parse(job.started_at || ''); if (Number.isNaN(start)) return '';
  const end = job.ended_at ? Date.parse(job.ended_at) : Date.now();
  const s = Math.max(0, Math.floor((end - start) / 1000)); return Math.floor(s / 60) + 'm ' + String(s % 60).padStart(2, '0') + 's';
}
function stagePills(stage) {
  return ['Search','Brief','Generate','Paint'].map((label, i) => '<div class="stage ' + (stage > i ? 'done' : (stage === i ? 'now' : '')) + '">' + label + (i === 3 && stage >= 3 ? ' · in progress' : '') + '</div>').join('');
}
function bindStop(id) { const b = $(id); if (b) b.addEventListener('click', stopJob); }
async function stopJob() {
  formError.textContent = '';
  try { await postJson('/api/stop', {}); await loadState(); }
  catch (err) { if (!document.getElementById('studioHero').hidden) formError.textContent = err.message; else { const box = $('atelierDynamic'); if (box) box.insertAdjacentHTML('beforeend', '<div class="form-error">' + esc(err.message) + '</div>'); } }
}
function buildSingleShell(job, concept) {
  const preview = concept.preview_url || job.preview_url || '';
  const meta = [job.style, job.aspect, job.resolution ? job.resolution + ' px' : ''].filter(Boolean).join(' · ');
  return '<div class="live-head"><div class="live-title"><span class="dot"></span><div><h2>Live drawing</h2><span>Embedded painting feed</span></div></div><span class="live-pill" id="singlePill">● Preparing</span></div>'
    + '<div class="live-canvas"><span class="live-badge" id="singleBadge">● Preparing</span>'
    + '<img class="live-frame-img" data-concept-id="' + esc(concept.concept_id || '') + '" id="singleLiveImg" ' + (preview ? 'src="' + esc(preview) + '"' : '') + ' alt="Live painting">'
    + '<div class="canvas-caption"><div><strong>' + esc(concept.title || job.subject || 'Untitled painting') + '</strong><span>' + esc(meta) + '</span></div></div></div>'
    + '<div class="stages" id="singleStages"></div><div class="live-foot"><span id="singlePhase"></span><div class="actions"><a class="btn outline" id="singleGallery" href="#" target="_blank" rel="noopener">Open gallery ↗</a><button class="btn outline" type="button" id="singleStop">Stop</button></div></div>';
}
function updateSingle(job, concept) {
  const log = job.log_tail || ''; const stage = deriveStage(job, log);
  $('singleStages').innerHTML = stagePills(stage);
  const pct = concept.progress_pct;
  $('singlePill').textContent = '● ' + (concept.status === 'painting' && pct != null ? 'Painting · ' + Math.round(pct) + '%' : conceptLabel(concept.status));
  $('singleBadge').textContent = (job.gallery_url && concept.has_live_frame) ? '● Live canvas' : '● ' + conceptLabel(concept.status);
  $('singlePhase').textContent = (concept.phase_text || latestEvent(log)) + (elapsed(job) ? ' · ' + elapsed(job) : '');
  const gal = $('singleGallery');
  if (gal) { if (job.gallery_url) { gal.href = job.gallery_url; gal.style.display = ''; } else { gal.style.display = 'none'; } }
}
function buildAtelierShell(job, list) {
  const count = list.length;
  const titleLine = count === 2 ? 'Two paintings, <em>side by side.</em>' : count + ' canvases, <em>all in motion.</em>';
  const cards = list.map((c, i) => {
    const meta = [job.style, job.resolution ? job.resolution + ' px' : '', 'one shared board'].filter(Boolean).join(' · ');
    const preview = c.preview_url ? 'src="' + esc(c.preview_url) + '"' : '';
    return '<article class="atelier-card" data-concept-id="' + esc(c.concept_id) + '"><div class="atelier-card-head"><div><div class="concept-no">Concept ' + String(i + 1).padStart(2, '0') + ' · ' + esc(c.concept_id) + '</div><h2>' + esc(c.title) + '</h2><div class="atelier-meta">' + esc(meta) + '</div></div><span class="live-pill card-status">● Preparing</span></div><div class="atelier-canvas"><span class="live-chip">● Preparing</span><img class="live-frame-img" data-concept-id="' + esc(c.concept_id) + '" ' + preview + ' alt="Live painting — ' + esc(c.title) + '"><div class="canvas-caption"><span class="stage-text"></span><span class="pct">…</span></div></div><div class="progress"><span></span></div><div class="atelier-card-foot"><span></span><a href="/run/' + encodeURIComponent(job.run_id || '') + '#' + encodeURIComponent(c.concept_id) + '">Open concept detail ↗</a></div></article>';
  }).join('');
  return '<div class="atelier-head"><div><div class="eyebrow">Live atelier · ' + count + ' concept' + (count === 1 ? '' : 's') + (job.parallel ? ' · ' + job.parallel + ' painters' : '') + '</div><h1>' + titleLine + '</h1><p class="sub"><b>' + esc(job.subject || 'Untitled painting') + '</b>' + (job.style ? ' · ' + esc(job.style) : '') + ' · one shared board, distinct interpretations</p></div><div class="head-right"><span class="atelier-pills" id="atelierPills"></span><a class="btn gold" id="atelierGallery" href="#" target="_blank" rel="noopener">Open live gallery ↗</a><button class="btn danger" type="button" id="atelierStop">■ Stop job</button></div></div>'
    + '<div class="atelier-overall"><span class="label">Run progress</span><div class="overall-stages" id="atelierStages"></div><span class="overall-meta" id="atelierMeta"></span></div>'
    + '<section class="atelier-grid">' + cards + '</section>'
    + '<div class="also"><span>One run header controls all canvases · each card links to its own artifacts · <b>Stop job</b> ends the run</span><a href="/gallery">View the archive →</a></div>';
}
function updateAtelier(job, list) {
  const log = job.log_tail || ''; const stage = deriveStage(job, log);
  $('atelierStages').innerHTML = stagePills(stage);
  const painting = list.filter(c => c.status === 'painting').length;
  const completed = list.filter(c => c.status === 'completed').length;
  const activePainters = Math.min(Number(job.parallel || list.length) || list.length, Math.max(0, list.length - completed));
  $('atelierPills').innerHTML = '<span class="live-pill">● ' + painting + ' painting</span><span class="live-pill">' + activePainters + ' painters active</span>';
  $('atelierMeta').textContent = 'elapsed ' + elapsed(job) + ' · ' + activePainters + ' of ' + (job.parallel || list.length) + ' painters';
  const gal = $('atelierGallery');
  if (gal) { if (job.gallery_url) { gal.href = job.gallery_url; gal.style.display = ''; } else { gal.style.display = 'none'; } }
  document.querySelectorAll('.atelier-card').forEach(card => {
    const c = activeConcepts[card.dataset.conceptId]; if (!c) return;
    const pct = c.progress_pct;
    const pctText = pct != null ? Math.round(pct) + '%' : (c.status === 'completed' ? '100%' : '—');
    const pctEl = card.querySelector('.pct'); if (pctEl) pctEl.textContent = pctText;
    const bar = card.querySelector('.progress span'); if (bar) bar.style.width = (pct != null ? pct : (c.status === 'completed' ? 100 : 3)) + '%';
    const status = card.querySelector('.card-status'); if (status) status.textContent = '● ' + conceptLabel(c.status) + (pct != null ? ' · ' + Math.round(pct) + '%' : '');
    const phase = card.querySelector('.stage-text'); if (phase) phase.textContent = c.phase_text || conceptLabel(c.status);
    const chip = card.querySelector('.live-chip'); if (chip) chip.textContent = (job.gallery_url && c.has_live_frame) ? '● Live canvas' : '● ' + conceptLabel(c.status);
    const foot = card.querySelector('.atelier-card-foot span'); if (foot) foot.textContent = c.status === 'painting' ? 'Stage 3 of 4 · painting' : conceptLabel(c.status);
  });
}
function updateActive(job) {
  activeJob = job || null; activeConcepts = {};
  const list = job ? (job.live_concepts || []) : [];
  list.forEach(c => { activeConcepts[c.concept_id] = c; });
  if (!job) {
    startBtn.disabled = false; activeRenderKey = '';
    $('studioHero').hidden = false; $('liveAtelier').hidden = true;
    activeBox.className = 'now-playing';
    activeBox.innerHTML = '<div class="now-idle"><div class="now-orb">✦</div><div><div class="now-label">● The studio is quiet</div><h3>A fresh canvas awaits.</h3><p>Your next painting begins with a subject.</p><a href="/gallery">Browse the archive →</a></div></div>';
    return;
  }
  startBtn.disabled = true;
  const multi = list.length > 1;
  if (multi) {
    $('studioHero').hidden = true; $('liveAtelier').hidden = false;
    const key = job.id + '|multi|' + list.map(c => c.concept_id).join(',');
    if (activeRenderKey !== key) {
      activeRenderKey = key; $('atelierDynamic').innerHTML = buildAtelierShell(job, list);
      const stop = $('atelierStop'); if (stop) stop.addEventListener('click', stopJob);
    }
    updateAtelier(job, list);
  } else {
    $('studioHero').hidden = false; $('liveAtelier').hidden = true;
    activeBox.className = 'live-stage';
    const c = list[0] || {concept_id:'', title: job.subject || 'Preparing…', preview_url: job.preview_url || null, has_live_frame:false, progress_pct:null, phase_text:'', status:'preparing'};
    const key = job.id + '|single|' + (c.concept_id || '');
    if (activeRenderKey !== key) {
      activeRenderKey = key; activeBox.innerHTML = buildSingleShell(job, c);
      const stop = $('singleStop'); if (stop) stop.addEventListener('click', stopJob);
    }
    updateSingle(job, c);
  }
}
function refreshLiveFrames() {
  if (!activeJob || !activeJob.gallery_url) return;
  const base = String(activeJob.gallery_url).replace(/\/$/, '');
  document.querySelectorAll('img.live-frame-img').forEach(img => {
    const c = activeConcepts[img.dataset.conceptId]; if (!c || !c.has_live_frame) return;
    if (img.dataset.loading === '1') return; img.dataset.loading = '1';
    const loader = new Image();
    loader.onload = () => { img.src = loader.src; img.dataset.loading = '0'; };
    loader.onerror = () => { img.dataset.loading = '0'; };
    loader.src = base + '/frame/' + encodeURIComponent(c.concept_id) + '?t=' + Date.now();
  });
}
async function loadState() {
  try {
    const r = await fetch('/api/state', {cache:'no-store'}); const state = await r.json();
    fillForm(state);
    if (state.generator) document.querySelectorAll('.engine-line').forEach(el => { el.textContent = (state.generator.backend || 'local') + ' · ' + (state.generator.model || 'generator') + (state.generator.hires ? ' · hi-res ' + state.generator.hires_max_side + ' px' : ''); });
    updateActive(state.active);
  } catch (err) { formError.textContent = 'Studio connection failed: ' + err.message; }
}
startBtn.addEventListener('click', async () => {
  formError.textContent = '';
  const sources = Array.from(sourceChecks.querySelectorAll('input:checked')).map(x => x.value);
  if (!subject.value.trim()) { formError.textContent = 'Enter something to paint.'; return; }
  if (!sources.length) { formError.textContent = 'Choose at least one inspiration source.'; return; }
  if (!styleSelect.value) { formError.textContent = 'Choose a style.'; return; }
  try { await postJson('/api/run', {subject: subject.value.trim(), sources, style: styleSelect.value, aspect: aspect.value, concepts: conceptsInput.value, resolution: resolution.value, parallel: parallel.value}); await loadState(); }
  catch (err) { formError.textContent = err.message; }
});
loadState(); setInterval(loadState, 1200); setInterval(refreshLiveFrames, 450);
</script></body></html>
"""


def render_studio_page(artworks: list[dict[str, Any]], hero_url: str | None = None) -> str:
    hero_img = f'<img class="bg" src="{_e(hero_url)}" alt="Latest Nocturne painting">' if hero_url else ""
    cards = "".join(_studio_archive_card(artwork, i) for i, artwork in enumerate(artworks[:3]))
    if not cards:
        cards = '<div class="empty-state" style="grid-column:1/-1">The archive is still empty. Your first painting will appear here.</div>'
    return (
        STUDIO_PAGE_TEMPLATE_V2.replace("__STUDIO_CSS__", STUDIO_CSS)
        .replace("__HERO_IMG__", hero_img)
        .replace("__ARCHIVE_CARDS__", cards)
    )


# v3 is the final Studio renderer and must sit after the v2 definitions above.
STUDIO_CSS = STUDIO_CSS + STUDIO_V3_CSS


def render_studio_page(artworks: list[dict[str, Any]], hero_url: str | None = None) -> str:
    hero_img = f'<img class="bg" src="{_e(hero_url)}" alt="Latest Nocturne painting">' if hero_url else ""
    cards = "".join(_studio_archive_card(artwork, i) for i, artwork in enumerate(artworks[:3]))
    if not cards:
        cards = '<div class="empty-state" style="grid-column:1/-1">The archive is still empty. Your first painting will appear here.</div>'
    return (
        STUDIO_PAGE_TEMPLATE_V3.replace("__STUDIO_CSS__", STUDIO_CSS)
        .replace("__HERO_IMG__", hero_img)
        .replace("__ARCHIVE_CARDS__", cards)
    )
