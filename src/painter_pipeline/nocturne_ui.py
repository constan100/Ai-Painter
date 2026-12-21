from __future__ import annotations

import html
import json
from typing import Any


def _e(value: object) -> str:
    return html.escape(str(value), quote=True)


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
    <header class="top"><a class="brand" href="/"><span class="brand-name">NOCTURNE</span><span class="brand-sub">Painter Studio</span></a><nav><a class="active" href="/">Studio</a><a href="/gallery">Gallery</a><span class="nav-engine" id="engineLine">LOCAL ENGINE</span></nav></header>
    <div class="hero-content">
      <div class="eyebrow">A studio for slow looking</div>
      <h1>Quiet harbors.<br><em>Uncommon light.</em></h1>
      <p class="lead">Describe a place, a mood, a moment. Nocturne gathers the references, writes the scene anew, and paints it in oil.</p>
      <div class="compose">
        <textarea class="subject" id="subject" placeholder="a quiet harbor with sailboats at blue hour"></textarea>
        <div class="form-row">
          <div class="field"><label for="style">Visual style</label><select id="style"></select></div>
          <div class="field"><label for="aspect">Aspect</label><select id="aspect"><option value="auto">Auto</option><option value="landscape">Landscape</option><option value="portrait">Portrait</option><option value="square">Square</option></select></div>
          <div class="field"><label for="concepts">Concept</label><input id="concepts" type="number" min="0" value="0"></div>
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
function statusLabel(s) { const m = {running:'Running',stopping:'Stopping',completed:'Completed',failed:'Failed',stopped:'Stopped'}; return m[s] || (s ? String(s).replace(/_/g,' ') : 'ready'); }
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
      aspect.value = state.defaults.aspect || 'auto'; concepts.value = Number(state.defaults.concepts || 0);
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
function updateActive(job) {
  if (!job) {
    startBtn.disabled = false;
    activeBox.innerHTML = '<div class="now-idle"><div class="now-orb">✦</div><div><div class="now-label">● The studio is quiet</div><h3>A fresh canvas awaits.</h3><p>Your next painting begins with a subject.</p><a href="/gallery">Browse the archive →</a></div></div>';
    return;
  }
  startBtn.disabled = true;
  const log = job.log_tail || ''; const stage = deriveStage(job, log);
  const title = job.kind === 'reroll' ? 'Re-rolling ' + (job.concept_id || 'concept') : (job.subject || 'Untitled painting');
  const labels = ['Search', 'Brief', 'Generate', 'Paint']; const stageName = job.kind === 'reroll' ? (stage >= 3 ? 'Paint' : 'Generate') : labels[Math.min(stage, 3)];
  const stageHtml = [0,1,2,3].map(i => '<span class="' + (stage > i ? 'done' : (stage === i && job.status === 'running' ? 'now' : '')) + '"></span>').join('');
  const preview = job.preview_url ? '<img src="' + esc(job.preview_url) + '" alt="Current generation preview">' : '<div class="now-placeholder">✦</div>';
  const meta = [job.style, job.aspect, job.resolution ? job.resolution + ' px' : ''].filter(Boolean).join(' · ');
  const links = [];
  if (job.gallery_url) links.push('<a class="btn gold" href="' + esc(job.gallery_url) + '" target="_blank" rel="noopener">Live gallery ↗</a>');
  if (job.run_id) links.push('<a class="btn outline" href="/run/' + encodeURIComponent(job.run_id) + '">Run details</a>');
  links.push('<button class="btn plain" type="button" id="nowStop">Stop</button>');
  activeBox.innerHTML = '<div class="now-media">' + preview + '</div><div class="now-copy"><div class="now-label">● ' + esc(statusLabel(job.status)) + ' · ' + esc(stageName) + '</div><h3>' + esc(title) + '</h3><p>' + esc(meta) + '</p><div class="mini-stages">' + stageHtml + '</div><div class="now-event">' + esc(latestEvent(log)) + '</div><div class="now-actions">' + links.join('') + '</div></div>';
  const stop = $('nowStop'); if (stop) stop.addEventListener('click', stopJob);
}
async function loadState() {
  try {
    const r = await fetch('/api/state', {cache:'no-store'}); const state = await r.json();
    fillForm(state);
    if (state.generator) $('engineLine').textContent = (state.generator.backend || 'local') + ' · ' + (state.generator.model || 'generator') + (state.generator.hires ? ' · hi-res ' + state.generator.hires_max_side + ' px' : '');
    updateActive(state.active);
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
<title>The Archive · Nocturne</title><style>__GALLERY_CSS__</style></head>
<body><div class="page">
  <header class="top"><a class="brand" href="/"><span class="brand-name">NOCTURNE</span><span class="brand-sub">Painter Studio</span></a><nav><a href="/">Studio</a><a class="active" href="/gallery">Gallery</a></nav></header>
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
        frame = f'<div class="painting-frame"><img src="{_e(final["url"])}" alt="{_e(title)} final oil painting"><div class="frame-foot"><span>{_e(size)} · oil on hydrogen canvas</span><div class="links"><a href="{_e(final["url"])}" target="_blank" rel="noopener">Open full size ↗</a><a href="{_e(final["download_url"])}" download>Download PNG ↓</a></div></div></div>'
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
        reroll = f'<button class="btn outline reroll-btn" type="button" data-run="{_e(run_id)}" data-concept="{_e(concept.get("concept_id"))}">Re-roll &amp; repaint</button>'
    final_btn = f'<a class="btn gold" href="{_e(final["download_url"])}" download>Download final painting ↓</a>' if final else ""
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
        ref_note += " · used only for the oil pass"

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
        '<section class="passage"><div class="passage-head"><h2>From board to canvas</h2>'
        '<span class="hint">THE OTHER IMAGES BEHIND THIS PAINTING · CLICK ANY ONE TO OPEN · ↓ DOWNLOAD</span></div>'
        '<div class="passage-grid">'
        f'<div class="stage-card"><div class="label">01 · Inspiration board</div><div class="thumbs">{idea_thumbs}</div>'
        f'<div class="note">{len(ideas)} board ideas used · {_e(providers)}</div>'
        + (f'<a class="download" href="{_e(links.get("board"))}" target="_blank" rel="noopener">Open inspiration board ↗</a>' if links.get("board") else "")
        + '</div>'
        f'<div class="stage-card"><div class="label">02 · Generated candidates</div><div class="thumbs grid2">{generation_html}</div>'
        + (f'<div class="note">{len(candidates)} candidates · candidate {selected_candidate} is the VLM choice · similarity {chosen.get("similarity")}/64</div>' if chosen and chosen.get("similarity") is not None else f'<div class="note">{len(candidates)} generated candidate(s)</div>')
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
        f'<div class="meta"><label>Painting time</label><b>{_e(_duration(concept.get("paint_duration_s")))} · Hydrogen Brush</b></div>'
        '</div>' + quote +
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
        '<header class="top"><a class="brand" href="/"><span class="brand-name">NOCTURNE</span><span class="brand-sub">Painter Studio</span></a>'
        '<nav><a href="/">Studio</a><a class="active" href="/gallery">Gallery</a></nav></header>'
        f'<div class="crumb"><span><a href="/gallery">← The Archive</a> &nbsp;/&nbsp; {_e(subject)}</span><span>{_e(run_id)} &nbsp;·&nbsp; {_status_pill(status)}</span></div>'
        + tabs
    )
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{_e(subject)} · Nocturne</title><style>{DETAIL_CSS}</style></head><body><div class="page">'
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
        f'<title>Not found · Nocturne</title><style>{DETAIL_CSS}</style></head><body><div class="page">'
        '<header class="top"><a class="brand" href="/"><span class="brand-name">NOCTURNE</span><span class="brand-sub">Painter Studio</span></a>'
        '<nav><a href="/">Studio</a><a href="/gallery">Gallery</a></nav></header>'
        f'<div class="empty-state" style="margin-top:40px"><h1 style="font-family:Georgia,serif;font-weight:400;font-size:42px;margin:0 0 10px">Not found</h1><p>{_e(message)}</p>'
        '<div class="actions" style="justify-content:center"><a class="btn gold" href="/">Return to the Studio</a><a class="btn outline" href="/gallery">Open the Archive</a></div></div>'
        '</div></body></html>'
    )
