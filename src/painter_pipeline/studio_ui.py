from __future__ import annotations

import html
import json
from typing import Any


def _e(value: object) -> str:
    return html.escape(str(value), quote=True)


STUDIO_CSS = r"""
:root {
  color-scheme: dark;
  --bg: #090f15;
  --bg2: #0d1720;
  --panel: rgba(20, 31, 41, .86);
  --panel-solid: #141f29;
  --panel2: #0e1820;
  --panel3: #192632;
  --text: #edf4f8;
  --muted: #93a6b7;
  --faint: #65798b;
  --accent: #70e0cf;
  --accent-2: #7bb4ff;
  --accent-3: #c7a6ff;
  --line: rgba(147, 176, 198, .18);
  --line-strong: rgba(147, 176, 198, .34);
  --danger: #ffb09b;
  --danger-bg: rgba(150, 64, 48, .28);
  --ok-bg: rgba(45, 130, 108, .20);
  --warn-bg: rgba(157, 117, 45, .22);
  --shadow: 0 22px 60px rgba(0, 0, 0, .27);
  --radius: 20px;
}
* { box-sizing: border-box; }
html { scroll-behavior: smooth; }
body {
  margin: 0;
  min-height: 100vh;
  color: var(--text);
  background:
    radial-gradient(1100px 620px at 12% -12%, rgba(40, 131, 121, .22), transparent 62%),
    radial-gradient(1000px 600px at 100% 0%, rgba(68, 103, 195, .18), transparent 58%),
    radial-gradient(800px 620px at 55% 105%, rgba(115, 72, 156, .13), transparent 60%),
    var(--bg);
  font-family: "Segoe UI", "Inter", Arial, sans-serif;
  -webkit-font-smoothing: antialiased;
}
a { color: var(--accent); text-decoration: none; }
a:hover { color: #b2fff4; }
button, input, select, textarea { font: inherit; }
button, a.btn { transition: transform .15s ease, border-color .15s ease, background .15s ease, box-shadow .15s ease, opacity .15s ease; }
button:hover:not(:disabled), a.btn:hover { transform: translateY(-1px); }
button:focus-visible, a:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
button:disabled { opacity: .43; cursor: not-allowed; }

.shell { max-width: 1560px; margin: 0 auto; padding: 26px 26px 52px; }
.topbar { display: flex; align-items: center; justify-content: space-between; gap: 20px; flex-wrap: wrap; margin-bottom: 22px; }
.brand { display: flex; align-items: center; gap: 14px; }
.brand-mark {
  width: 48px; height: 48px; border-radius: 15px; display: grid; place-items: center;
  background: linear-gradient(135deg, #70e0cf 0%, #6aa9ff 56%, #b38bff 100%);
  color: #07161a; font-size: 25px; font-weight: 900; box-shadow: 0 10px 30px rgba(86, 187, 210, .28);
}
.brand h1 { margin: 0; font-size: 24px; letter-spacing: -.02em; }
.brand-sub { margin-top: 3px; color: var(--muted); font-size: 13px; }
.topbar-right { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; justify-content: flex-end; }
.engine-pill {
  display: inline-flex; align-items: center; gap: 9px; padding: 9px 13px; border: 1px solid var(--line);
  border-radius: 999px; background: rgba(12, 22, 30, .74); color: #c7d9e5; font-size: 12px; max-width: 100%;
}
.engine-pill .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--accent); box-shadow: 0 0 0 4px rgba(112, 224, 207, .10); flex: 0 0 auto; }
.workspace-chip { color: var(--faint); font-size: 11px; text-overflow: ellipsis; overflow: hidden; max-width: 360px; white-space: nowrap; }

.layout { display: grid; grid-template-columns: minmax(330px, .82fr) minmax(440px, 1.18fr); gap: 18px; align-items: start; }
.panel {
  position: relative; background: linear-gradient(160deg, rgba(26, 40, 52, .90), rgba(15, 25, 34, .90));
  border: 1px solid var(--line); border-radius: var(--radius); padding: 22px; box-shadow: var(--shadow);
  backdrop-filter: blur(10px); overflow: hidden;
}
.panel::before { content: ""; position: absolute; inset: 0 0 auto 0; height: 1px; background: linear-gradient(90deg, transparent, rgba(134, 225, 214, .44), transparent); opacity: .7; pointer-events: none; }
.eyebrow { color: var(--accent); text-transform: uppercase; letter-spacing: .15em; font-size: 10px; font-weight: 800; margin-bottom: 7px; }
.panel h2 { margin: 0 0 5px; font-size: 20px; letter-spacing: -.015em; }
.panel-lead { margin: 0 0 16px; color: var(--muted); font-size: 13px; line-height: 1.5; }
.field { margin-top: 13px; }
.field label, .field-label { display: block; color: #b4c6d4; font-size: 12px; font-weight: 600; margin-bottom: 6px; }
.field .hint { color: var(--faint); font-weight: 400; }
input[type=text], input[type=number], textarea, select {
  width: 100%; color: var(--text); background: rgba(10, 19, 27, .84); border: 1px solid var(--line-strong);
  border-radius: 11px; padding: 11px 12px; font-size: 14px; outline: none;
}
input[type=text]:hover, input[type=number]:hover, textarea:hover, select:hover { border-color: rgba(112, 224, 207, .36); }
textarea { min-height: 86px; resize: vertical; line-height: 1.45; }
select { cursor: pointer; padding-right: 34px; appearance: none; background-image: linear-gradient(45deg, transparent 50%, var(--muted) 50%), linear-gradient(135deg, var(--muted) 50%, transparent 50%); background-position: calc(100% - 18px) 50%, calc(100% - 13px) 50%; background-size: 5px 5px, 5px 5px; background-repeat: no-repeat; }
select option { background: #111e28; color: var(--text); }
.sources { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin-top: 3px; }
.source-chip {
  display: flex; align-items: center; gap: 8px; padding: 9px 10px; border: 1px solid var(--line); border-radius: 10px;
  background: rgba(10, 18, 25, .5); color: #c6d7e2; font-size: 12px; cursor: pointer; user-select: none;
}
.source-chip:hover { border-color: rgba(112, 224, 207, .35); background: rgba(22, 43, 48, .55); }
.source-chip input { accent-color: var(--accent); width: 15px; height: 15px; margin: 0; }
.source-chip span { line-height: 1.25; }
.row { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 11px; }
.actions { display: flex; align-items: center; gap: 9px; flex-wrap: wrap; margin-top: 18px; }
button, a.btn {
  display: inline-flex; align-items: center; justify-content: center; gap: 7px; border-radius: 10px; border: 1px solid transparent;
  padding: 10px 15px; font-size: 13px; font-weight: 700; cursor: pointer; line-height: 1.2; white-space: nowrap;
}
button.primary, a.btn.primary { color: #06201c; background: linear-gradient(135deg, #98f6e8, #64cdd8 55%, #7ba8ff); box-shadow: 0 10px 24px rgba(94, 205, 205, .18); }
button.primary:hover:not(:disabled), a.btn.primary:hover { box-shadow: 0 13px 30px rgba(94, 205, 205, .30); }
button.secondary, a.btn.secondary { color: #d4e2ed; background: #1a2a37; border-color: var(--line-strong); }
button.secondary:hover:not(:disabled), a.btn.secondary:hover { border-color: rgba(112, 224, 207, .48); background: #203543; }
button.danger, a.btn.danger { color: #ffe2d9; background: #56332e; border-color: #905044; }
button.danger:hover:not(:disabled), a.btn.danger:hover { background: #734038; }
button.ghost, a.btn.ghost { color: #b9cada; background: transparent; border-color: var(--line); }
.form-note { margin-top: 12px; color: var(--faint); font-size: 11px; line-height: 1.55; }
.form-error { min-height: 18px; margin-top: 10px; color: var(--danger); font-size: 12px; }

.idle-state { padding: 28px 16px 24px; text-align: center; border: 1px dashed rgba(126, 160, 185, .22); border-radius: 14px; background: rgba(6, 14, 20, .26); }
.idle-orb { width: 48px; height: 48px; margin: 0 auto 12px; border-radius: 50%; display: grid; place-items: center; background: radial-gradient(circle at 35% 30%, rgba(147, 246, 236, .5), rgba(60, 105, 140, .25) 54%, transparent 70%); box-shadow: 0 0 0 12px rgba(112, 224, 207, .04), 0 0 40px rgba(112, 224, 207, .14); color: var(--accent); font-size: 20px; }
.idle-state h3 { margin: 0 0 5px; font-size: 16px; }
.idle-state p { margin: 0; color: var(--muted); font-size: 12px; line-height: 1.55; }
.active-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; margin-bottom: 8px; }
.active-title { font-size: 19px; font-weight: 750; letter-spacing: -.015em; overflow-wrap: anywhere; }
.active-sub { margin-top: 4px; color: var(--muted); font-size: 11px; }
.pill { display: inline-flex; align-items: center; gap: 6px; border: 1px solid var(--line); border-radius: 999px; padding: 5px 9px; font-size: 10px; line-height: 1.1; color: #b9ccda; background: rgba(10, 19, 27, .5); text-transform: uppercase; letter-spacing: .055em; font-weight: 750; white-space: nowrap; }
.pill.completed, .pill.done { color: #9af2df; border-color: rgba(112, 224, 207, .35); background: var(--ok-bg); }
.pill.running, .pill.brief_ready, .pill.ready, .pill.generating, .pill.inspiration_ready, .pill.board_used { color: #ffe4a0; border-color: rgba(228, 180, 90, .34); background: var(--warn-bg); }
.pill.failed, .pill.stopped, .pill.partial { color: #ffc4b1; border-color: rgba(213, 107, 82, .37); background: var(--danger-bg); }
.pill.running::before { content: ""; width: 6px; height: 6px; border-radius: 50%; background: #ffd66c; animation: pulse 1.2s ease-in-out infinite; }
@keyframes pulse { 0%,100% { opacity: .35; transform: scale(.85); } 50% { opacity: 1; transform: scale(1.2); } }
.active-meta { display: flex; flex-wrap: wrap; gap: 6px; margin: 9px 0 12px; }
.chip { display: inline-flex; gap: 5px; align-items: center; padding: 5px 8px; border-radius: 7px; border: 1px solid rgba(147, 176, 198, .14); background: rgba(9, 17, 24, .48); color: #aebfcc; font-size: 11px; }
.chip b { color: #e1edf5; font-weight: 650; }
.stage-row { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px; margin: 14px 0 11px; }
.stage-pill { padding: 8px 6px; border-radius: 8px; border: 1px solid var(--line); background: rgba(7, 14, 20, .48); color: var(--faint); font-size: 10px; text-transform: uppercase; letter-spacing: .06em; text-align: center; font-weight: 700; }
.stage-pill.done { color: #9bd8ce; border-color: rgba(112, 224, 207, .24); background: rgba(37, 104, 91, .15); }
.stage-pill.current { color: #09251f; border-color: transparent; background: linear-gradient(135deg, #9bf5e9, #6bced8); box-shadow: 0 0 22px rgba(112, 224, 207, .18); }
.active-event { display: flex; align-items: center; gap: 8px; color: #d5e9ee; font-size: 12px; min-height: 20px; line-height: 1.4; margin-bottom: 5px; overflow-wrap: anywhere; }
.active-event::before { content: "›"; color: var(--accent); font-size: 18px; line-height: 1; }
.active-elapsed { color: var(--faint); font: 11px Consolas, monospace; margin-bottom: 10px; }
.active-links { display: flex; flex-wrap: wrap; gap: 7px; margin: 7px 0 10px; }
.active-links:empty { display: none; }
.console { margin: 0; padding: 12px; max-height: 220px; overflow: auto; border: 1px solid rgba(147, 176, 198, .12); border-radius: 10px; background: #081015; color: #b7cad7; font: 11px/1.55 Consolas, "Cascadia Mono", monospace; white-space: pre-wrap; overflow-wrap: anywhere; }
.live-frame { width: 100%; height: 460px; border: 1px solid var(--line); border-radius: 12px; background: #071016; margin-top: 10px; display: block; }
.gallery-wrap { margin-top: 4px; }
.gallery-wrap-title { margin: 13px 0 0; color: var(--muted); font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: .1em; }

.runs-panel { margin-top: 18px; }
.section-head { display: flex; flex-wrap: wrap; align-items: flex-end; justify-content: space-between; gap: 10px; margin-bottom: 14px; }
.section-head h2 { margin: 0; }
.runs-count { color: var(--muted); font-size: 12px; }
.runs-list { display: grid; gap: 15px; }
.run-card {
  display: grid; grid-template-columns: minmax(170px, 235px) minmax(0, 1fr); gap: 18px; padding: 15px;
  background: linear-gradient(150deg, rgba(24, 39, 51, .86), rgba(12, 23, 32, .88)); border: 1px solid var(--line);
  border-radius: 16px; overflow: hidden; position: relative;
}
.run-card:hover { border-color: rgba(112, 224, 207, .25); }
.run-preview { position: relative; min-height: 176px; border-radius: 11px; overflow: hidden; background: #071015; display: block; }
.run-preview img { width: 100%; height: 100%; min-height: 176px; object-fit: cover; display: block; opacity: .96; }
.run-preview.no-image { display: grid; place-items: center; color: var(--faint); font-size: 12px; border: 1px dashed var(--line); }
.run-preview .preview-badge { position: absolute; left: 9px; top: 9px; }
.run-content { min-width: 0; display: flex; flex-direction: column; }
.run-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 10px; }
.run-head h3 { margin: 0; font-size: 17px; line-height: 1.3; overflow-wrap: anywhere; letter-spacing: -.01em; }
.run-id { color: var(--faint); font-size: 11px; margin-top: 4px; overflow-wrap: anywhere; }
.run-chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 11px 0 10px; }
.run-chips .chip { color: #a7bdcd; }
.run-actions { display: flex; flex-wrap: wrap; gap: 7px; margin-top: auto; padding-top: 5px; }
.run-actions .btn { padding: 8px 11px; font-size: 12px; }
.run-concepts { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 11px; }
.mini-concept { width: 118px; color: var(--muted); font-size: 10px; }
.mini-concept img { width: 118px; height: 82px; object-fit: cover; border-radius: 7px; border: 1px solid var(--line); display: block; margin-bottom: 4px; background: #071015; }
.mini-concept span { display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; line-height: 1.35; }
.run-error { margin-top: 9px; padding: 8px 10px; border-radius: 8px; background: rgba(113, 48, 40, .28); border: 1px solid rgba(190, 95, 78, .28); color: #ffc6b8; font-size: 11px; overflow-wrap: anywhere; }
.empty-state { padding: 34px 18px; text-align: center; color: var(--muted); border: 1px dashed var(--line); border-radius: 14px; background: rgba(6, 14, 20, .24); font-size: 13px; line-height: 1.6; }

.detail-shell { max-width: 1480px; margin: 0 auto; padding: 24px 26px 54px; }
.detail-top { display: flex; justify-content: space-between; align-items: center; gap: 14px; flex-wrap: wrap; margin-bottom: 16px; }
.breadcrumb { display: inline-flex; align-items: center; gap: 7px; color: var(--muted); font-size: 12px; }
.breadcrumb:hover { color: var(--accent); }
.detail-hero { padding: 25px; margin-bottom: 18px; }
.detail-hero h1 { margin: 7px 0 5px; font-size: 28px; letter-spacing: -.025em; overflow-wrap: anywhere; }
.detail-sub { color: var(--muted); font-size: 12px; overflow-wrap: anywhere; }
.detail-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 15px; }
.detail-actions .btn { padding: 9px 12px; font-size: 12px; }
.detail-stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(135px, 1fr)); gap: 8px; margin-top: 17px; }
.stat-card { background: rgba(8, 16, 23, .46); border: 1px solid var(--line); border-radius: 11px; padding: 10px 11px; min-width: 0; }
.stat-card .stat-label { color: var(--faint); text-transform: uppercase; letter-spacing: .08em; font-size: 9px; font-weight: 750; margin-bottom: 4px; }
.stat-card .stat-value { color: #e0eff5; font-size: 14px; font-weight: 650; overflow-wrap: anywhere; }
.detail-section-title { display: flex; align-items: center; gap: 10px; margin: 25px 0 11px; }
.detail-section-title .num { width: 25px; height: 25px; border-radius: 8px; display: grid; place-items: center; background: rgba(112, 224, 207, .12); border: 1px solid rgba(112, 224, 207, .26); color: var(--accent); font-size: 11px; font-weight: 800; }
.detail-section-title h2 { margin: 0; font-size: 17px; }
.detail-concept { padding: 20px; margin-bottom: 17px; }
.concept-head { display: flex; align-items: flex-start; justify-content: space-between; gap: 12px; flex-wrap: wrap; margin-bottom: 12px; }
.concept-head-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.concept-head h2 { margin: 0 0 4px; font-size: 22px; letter-spacing: -.02em; overflow-wrap: anywhere; }
.concept-meta { color: var(--muted); font-size: 11px; overflow-wrap: anywhere; }
.concept-chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 10px 0 15px; }
.hero-media { display: grid; grid-template-columns: minmax(0, 1.35fr) minmax(240px, .65fr); gap: 14px; align-items: start; }
.media-figure { margin: 0; min-width: 0; background: rgba(7, 15, 21, .53); border: 1px solid var(--line); border-radius: 12px; overflow: hidden; }
.media-figure a.image-link { display: block; background: #071015; }
.media-figure img { width: 100%; height: auto; max-height: 760px; object-fit: contain; display: block; }
.media-figure.small img { max-height: 520px; }
.media-caption { display: flex; align-items: center; justify-content: space-between; gap: 9px; padding: 10px 11px; flex-wrap: wrap; }
.media-caption .title { color: #dceaf3; font-size: 12px; font-weight: 650; }
.media-caption .sub { color: var(--faint); font-size: 10px; margin-top: 2px; }
.media-caption .btn { padding: 7px 10px; font-size: 11px; }
.text-panel { background: rgba(7, 15, 21, .54); border: 1px solid var(--line); border-radius: 12px; padding: 13px; }
.text-panel h4 { margin: 0 0 6px; color: #b8d5e0; font-size: 11px; text-transform: uppercase; letter-spacing: .1em; }
.prompt-text { margin: 0; color: #cbdde8; font-size: 12px; line-height: 1.62; white-space: pre-wrap; overflow-wrap: anywhere; }
.rationale { margin: 12px 0 0; padding-top: 11px; border-top: 1px solid var(--line); color: #aebfcc; font-size: 12px; line-height: 1.55; }
.rationale b { color: #deedf4; }
.detail-group { margin-top: 19px; }
.detail-group h3 { margin: 0 0 4px; color: #dbe9f2; font-size: 14px; }
.detail-group .group-lead { margin: 0 0 9px; color: var(--muted); font-size: 11px; }
.media-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(185px, 1fr)); gap: 10px; }
.media-card { background: rgba(7, 15, 21, .55); border: 1px solid var(--line); border-radius: 10px; overflow: hidden; min-width: 0; }
.media-card.chosen { border-color: rgba(112, 224, 207, .55); box-shadow: 0 0 0 1px rgba(112, 224, 207, .15), 0 8px 24px rgba(0,0,0,.15); }
.media-card a.image-link { display: block; background: #071015; }
.media-card img { display: block; width: 100%; height: 160px; object-fit: cover; }
.media-card.portrait img { object-fit: contain; height: 220px; }
.media-card .card-body { padding: 9px 10px 10px; }
.card-title { color: #dceaf3; font-size: 11px; font-weight: 650; overflow-wrap: anywhere; }
.card-sub { color: var(--faint); font-size: 10px; line-height: 1.45; margin-top: 3px; overflow-wrap: anywhere; }
.card-badges { display: flex; flex-wrap: wrap; gap: 4px; margin-bottom: 5px; }
.badge { display: inline-block; border-radius: 5px; padding: 3px 5px; font-size: 9px; font-weight: 750; text-transform: uppercase; letter-spacing: .045em; }
.badge.chosen { color: #06221c; background: var(--accent); }
.badge.muted { color: #a7b9c7; background: rgba(126, 152, 172, .15); border: 1px solid var(--line); }
.card-actions { margin-top: 8px; display: flex; gap: 5px; flex-wrap: wrap; }
.card-actions .btn { padding: 6px 8px; font-size: 10px; border-radius: 7px; }
.variant-block { margin-top: 15px; padding: 15px; border: 1px solid var(--line); border-radius: 13px; background: rgba(7, 15, 21, .32); }
.variant-head { display: flex; align-items: center; justify-content: space-between; gap: 9px; flex-wrap: wrap; margin-bottom: 10px; }
.variant-head h4 { margin: 0; font-size: 14px; color: #d4e7f0; }
.variant-meta { color: var(--faint); font-size: 10px; margin-top: 3px; overflow-wrap: anywhere; }
.empty-concepts { color: var(--muted); font-size: 13px; line-height: 1.6; padding: 16px; border: 1px dashed var(--line); border-radius: 11px; }
.detail-footer { margin-top: 22px; color: var(--faint); font-size: 11px; text-align: center; }

@media (max-width: 1080px) {
  .layout { grid-template-columns: 1fr; }
  .hero-media { grid-template-columns: 1fr; }
}
@media (max-width: 760px) {
  .shell, .detail-shell { padding: 16px 13px 36px; }
  .panel { padding: 17px; border-radius: 16px; }
  .row { grid-template-columns: 1fr; }
  .sources { grid-template-columns: 1fr; }
  .run-card { grid-template-columns: 1fr; }
  .run-preview, .run-preview img { min-height: 190px; max-height: 230px; }
  .stage-row { grid-template-columns: repeat(2, 1fr); }
  .detail-hero { padding: 18px; }
  .detail-hero h1 { font-size: 23px; }
  .live-frame { height: 360px; }
  .workspace-chip { display: none; }
}
"""


STUDIO_PAGE = r"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Painter Studio</title>
  <style>__CSS__</style>
</head>
<body>
  <main class="shell">
    <header class="topbar">
      <div class="brand">
        <div class="brand-mark">P</div>
        <div>
          <h1>Painter Studio</h1>
          <div class="brand-sub">Shared inspiration board · original references · parallel oil painting</div>
        </div>
      </div>
      <div class="topbar-right">
        <div class="engine-pill" id="enginePill"><span class="dot"></span><span id="engineLine">Loading generator…</span></div>
        <div class="workspace-chip" id="workspaceLine"></div>
      </div>
    </header>

    <div class="layout">
      <section class="panel" aria-labelledby="composeTitle">
        <div class="eyebrow">New creation</div>
        <h2 id="composeTitle">Compose a painting run</h2>
        <p class="panel-lead">Describe the subject, pick a visual style, and let the studio build a shared board, original references, and finished oil paintings.</p>
        <div class="field">
          <label for="subject">What do you want to paint?</label>
          <textarea id="subject" placeholder="A weathered lighthouse on a rocky coast at blue hour"></textarea>
        </div>
        <div class="field">
          <span class="field-label">Inspiration sources</span>
          <div class="sources" id="sourceChecks"></div>
        </div>
        <div class="field">
          <label for="style">Visual style</label>
          <select id="style"></select>
        </div>
        <div class="row">
          <div class="field">
            <label for="aspect">Aspect</label>
            <select id="aspect">
              <option value="auto">Auto by VLM</option>
              <option value="landscape">Landscape</option>
              <option value="portrait">Portrait</option>
              <option value="square">Square</option>
            </select>
          </div>
          <div class="field">
            <label for="concepts">Concepts <span class="hint">0 = auto</span></label>
            <input id="concepts" type="number" min="0" value="0">
          </div>
          <div class="field">
            <label for="parallel">Parallel paints</label>
            <input id="parallel" type="number" min="1" value="4">
          </div>
        </div>
        <div class="field">
          <label for="resolution">Painting long side <span class="hint">px — generated reference follows this up to 1600</span></label>
          <input id="resolution" type="number" min="256" step="32" value="1600">
        </div>
        <div class="actions">
          <button id="startBtn" class="primary" type="button">Start painting run</button>
          <button id="stopBtn" class="danger" type="button" style="display:none">Stop current job</button>
        </div>
        <div class="form-error" id="formError" role="alert"></div>
        <div class="form-note">Local only · SDXL Base GGUF + high-res reference generation · the LLM is temporarily unloaded for GPU generation and restored afterwards.</div>
      </section>

      <section class="panel" aria-labelledby="liveTitle">
        <div class="eyebrow">Live control room</div>
        <h2 id="liveTitle">Current job</h2>
        <p class="panel-lead">Watch every stage, the live console, and the painting gallery while the studio works.</p>
        <div id="activeBox">
          <div class="idle-state">
            <div class="idle-orb">◌</div>
            <h3>The easel is ready</h3>
            <p>Start a painting run and this panel will show the current stage, live log, elapsed time, gallery preview, and output links.</p>
          </div>
        </div>
      </section>
    </div>

    <section class="panel runs-panel" aria-labelledby="runsTitle">
      <div class="section-head">
        <div>
          <div class="eyebrow">Archive</div>
          <h2 id="runsTitle">Run history</h2>
        </div>
        <div class="runs-count" id="runsCount"></div>
      </div>
      <div class="runs-list" id="runsBox"><div class="empty-state">Loading run history…</div></div>
    </section>
  </main>

<script>
const $ = id => document.getElementById(id);
const sourceChecks = $('sourceChecks');
const styleSelect = $('style');
const aspect = $('aspect');
const concepts = $('concepts');
const parallel = $('parallel');
const resolution = $('resolution');
const subject = $('subject');
const startBtn = $('startBtn');
const stopBtn = $('stopBtn');
const formError = $('formError');
const activeBox = $('activeBox');
const runsBox = $('runsBox');
const runsCount = $('runsCount');
const workspaceLine = $('workspaceLine');
const engineLine = $('engineLine');
let lastRunsKey = '';
let activeJobId = '';
let activeStartedAt = null;
let lastGalleryUrl = '';

function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}
function statusLabel(s) {
  const labels = {running:'Running', stopping:'Stopping', completed:'Completed', stopped:'Stopped', partial:'Partial', failed:'Failed', queued:'Queued'};
  return labels[s] || (s ? s.toString().replace(/_/g, ' ') : 'Unknown');
}
function timeText(value) {
  if (!value) return '';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return date.toLocaleString([], {month:'short', day:'numeric', hour:'2-digit', minute:'2-digit'});
}
function num(value, fallback) {
  return (value === undefined || value === null || value === '') ? (fallback || 0) : value;
}
function downloadUrl(url) {
  return url ? String(url).replace('/files/', '/download/') : '';
}
function fillForm(state) {
  if (sourceChecks.children.length === 0) {
    state.sources.forEach(src => {
      const label = document.createElement('label');
      label.className = 'source-chip';
      const box = document.createElement('input');
      box.type = 'checkbox'; box.value = src.id; box.checked = true;
      const text = document.createElement('span'); text.textContent = src.label;
      label.appendChild(box); label.appendChild(text); sourceChecks.appendChild(label);
    });
  }
  if (styleSelect.children.length === 0) {
    const styles = state.styles && state.styles.length ? state.styles : ['expressive painterly oil study'];
    styles.forEach(value => {
      const option = document.createElement('option');
      option.value = value; option.textContent = value.replace(/\b\w/g, c => c.toUpperCase());
      styleSelect.appendChild(option);
    });
    if (state.defaults && state.defaults.style && !Array.from(styleSelect.options).some(o => o.value === state.defaults.style)) {
      const option = document.createElement('option'); option.value = state.defaults.style; option.textContent = 'Default · ' + state.defaults.style; styleSelect.appendChild(option);
    }
    if (state.defaults) {
      styleSelect.value = state.defaults.style || styles[0];
      aspect.value = state.defaults.aspect || 'auto';
      concepts.value = num(state.defaults.concepts, 0);
      parallel.value = num(state.defaults.parallel, 4);
      resolution.value = num(state.defaults.resolution, 1600);
    }
  }
}
async function postJson(url, body) {
  const response = await fetch(url, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body || {})});
  let data = null; try { data = await response.json(); } catch (_) {}
  if (!response.ok) throw new Error((data && data.error) || ('HTTP ' + response.status));
  return data;
}
function stageLabels(job) { return ['Search', 'Brief', 'Generate', 'Paint']; }
function deriveStage(job, log) {
  if (!log) return 0;
  if (log.includes('[run_failed]') || log.includes('[run_completed]') || log.includes('[reroll_failed]') || log.includes('[reroll_completed]')) return 4;
  let stage = 0;
  if (job.kind === 'reroll') {
    stage = 2;
    if (log.includes('[paint_started]') || log.includes('[paint_job_started]') || log.includes('[paint_output_')) stage = 3;
    return stage;
  }
  const checks = [
    ['[source_search_started]', 0], ['[inspiration_references_ready]', 0], ['[board_ready]', 1],
    ['[concept_brief_started]', 1], ['[concept_brief_created]', 2], ['[imagegen_batch_requested]', 2],
    ['[imagegen_worker_started]', 2], ['[generated_reference_ready]', 3], ['[gallery_viewer_started]', 3],
    ['[paint_started]', 3], ['[paint_job_started]', 3], ['[parallel_paint_started]', 3],
  ];
  checks.forEach(([needle, value]) => { if (log.includes(needle)) stage = Math.max(stage, value); });
  return stage;
}
function latestEvent(log) {
  const lines = String(log || '').split('\n').map(x => x.trim()).filter(Boolean);
  for (let i = lines.length - 1; i >= 0; i--) {
    const match = lines[i].match(/^\[([^\]]+)\]\s*(.*)$/);
    if (!match) continue;
    if (['status:', 'imagegen_llm_unloaded', 'imagegen_llm_restored', 'hydrogen_repo'].includes(match[1])) continue;
    return match[2] || match[1];
  }
  return lines.length ? lines[lines.length - 1] : 'Waiting for the first studio event…';
}
function elapsedText(job) {
  if (!job.started_at) return '';
  const start = Date.parse(job.started_at);
  const end = job.ended_at ? Date.parse(job.ended_at) : Date.now();
  if (Number.isNaN(start) || Number.isNaN(end)) return '';
  const seconds = Math.max(0, Math.floor((end - start) / 1000));
  const minutes = Math.floor(seconds / 60);
  const remainder = String(seconds % 60).padStart(2, '0');
  return job.ended_at ? ('finished in ' + minutes + 'm ' + remainder + 's') : ('elapsed ' + minutes + 'm ' + remainder + 's');
}
function buildActiveShell(job) {
  activeBox.innerHTML =
    '<div class="active-head"><div><div class="active-title" id="activeTitle"></div><div class="active-sub" id="activeSub"></div></div><span class="pill" id="activeStatus"></span></div>' +
    '<div class="active-meta" id="activeMeta"></div>' +
    '<div class="stage-row" id="activeStages"></div>' +
    '<div class="active-event" id="activeEvent"></div>' +
    '<div class="active-elapsed" id="activeElapsed"></div>' +
    '<div class="active-links" id="activeLinks"></div>' +
    '<div class="gallery-wrap" id="activeGalleryWrap"></div>' +
    '<pre class="console" id="activeLog"></pre>' +
    '<div class="actions"><button class="danger" type="button" id="activeStop">Stop current job</button></div>';
  $('activeStop').addEventListener('click', stopJob);
}
function updateActive(job) {
  if (!job) {
    activeJobId = '';
    activeStartedAt = null;
    lastGalleryUrl = '';
    activeBox.innerHTML = '<div class="idle-state"><div class="idle-orb">◌</div><h3>The easel is ready</h3><p>Start a painting run and this panel will show the current stage, live log, elapsed time, gallery preview, and output links.</p></div>';
    stopBtn.style.display = 'none'; stopBtn.disabled = true;
    return;
  }
  stopBtn.style.display = 'inline-flex'; stopBtn.disabled = job.status !== 'running';
  if (activeJobId !== job.id || !$('activeTitle')) {
    activeJobId = job.id; activeStartedAt = Date.parse(job.started_at || '');
    buildActiveShell(job);
  }
  const title = job.kind === 'reroll' ? 'Re-roll · ' + (job.concept_id || 'concept') : (job.subject || 'Painting run');
  $('activeTitle').textContent = title;
  $('activeSub').textContent = 'Job ' + job.id + (job.style ? ' · ' + job.style : '');
  const status = $('activeStatus');
  status.textContent = statusLabel(job.status);
  status.className = 'pill ' + (job.status || '');
  const meta = [];
  if (job.kind) meta.push(['Kind', job.kind === 'reroll' ? 're-roll' : 'full run']);
  if (job.aspect) meta.push(['Aspect', job.aspect]);
  if (job.concept_count !== null && job.concept_count !== undefined) meta.push(['Concepts', job.concept_count === 0 ? 'auto' : job.concept_count]);
  if (job.resolution) meta.push(['Paint long side', job.resolution + ' px']);
  if (job.parallel) meta.push(['Parallel', job.parallel]);
  if (job.run_id) meta.push(['Run', job.run_id]);
  $('activeMeta').innerHTML = meta.map(([label, value]) => '<span class="chip"><span>' + esc(label) + '</span><b>' + esc(value) + '</b></span>').join('');
  const log = job.log_tail || '';
  const stage = deriveStage(job, log);
  const labels = stageLabels(job);
  $('activeStages').innerHTML = labels.map((label, index) => {
    const cls = stage > index ? 'done' : (stage === index && job.status === 'running' ? 'current' : '');
    return '<div class="stage-pill ' + cls + '">' + esc(label) + '</div>';
  }).join('');
  $('activeEvent').textContent = job.status === 'failed' ? (job.error || latestEvent(log)) : latestEvent(log);
  $('activeElapsed').textContent = elapsedText(job);
  const links = $('activeLinks'); links.innerHTML = '';
  function addLink(href, text, kind) {
    if (!href) return;
    const a = document.createElement('a'); a.href = href; a.textContent = text; a.className = 'btn ' + (kind || 'secondary');
    if (/^https?:/.test(href)) a.target = '_blank';
    links.appendChild(a);
  }
  addLink(job.gallery_url, 'Open live gallery', 'primary');
  if (job.run_id) { addLink('/run/' + encodeURIComponent(job.run_id), 'Open run details', 'secondary'); addLink('/files/' + encodeURIComponent(job.run_id) + '/live.html', 'Gallery snapshot', 'ghost'); }
  const logEl = $('activeLog'); logEl.textContent = log || 'Waiting for output…'; logEl.scrollTop = logEl.scrollHeight;
  const wrap = $('activeGalleryWrap');
  if (job.gallery_url && lastGalleryUrl !== job.gallery_url) {
    lastGalleryUrl = job.gallery_url;
    wrap.innerHTML = '<div class="gallery-wrap-title">Live oil painting preview</div><iframe class="live-frame" id="activeFrame" loading="lazy" title="Live painting gallery"></iframe>';
    $('activeFrame').src = job.gallery_url;
  }
  if (!job.gallery_url && !wrap.textContent.trim()) wrap.innerHTML = '';
}
async function loadState() {
  try {
    const response = await fetch('/api/state', {cache:'no-store'});
    const state = await response.json();
    fillForm(state);
    workspaceLine.textContent = state.workspace || '';
    if (state.generator) {
      const hires = state.generator.hires ? ' · high-res ' + state.generator.hires_max_side + ' px' : '';
      engineLine.textContent = (state.generator.backend || 'diffusers') + ' · ' + (state.generator.model || 'generator') + hires;
    }
    startBtn.disabled = !!state.active;
    stopBtn.disabled = !state.active;
    stopBtn.style.display = state.active ? 'inline-flex' : 'none';
    updateActive(state.active);
    const runsKey = JSON.stringify(state.runs);
    if (runsKey !== lastRunsKey) { lastRunsKey = runsKey; renderRuns(state.runs, state.active); }
    runsCount.textContent = (state.runs || []).length ? state.runs.length + ' recent run' + (state.runs.length === 1 ? '' : 's') : '';
  } catch (err) {
    formError.textContent = 'Studio connection failed: ' + err.message;
  }
}
function renderRuns(runs, active) {
  if (!runs || !runs.length) { runsBox.innerHTML = '<div class="empty-state">No completed runs yet. Your first painting will appear here.</div>'; return; }
  runsBox.innerHTML = runs.map(run => {
    const summary = run.summary || {};
    const links = run.links || {};
    const concepts = run.concepts || [];
    const generator = run.generator || {};
    const preview = concepts.find(c => c.final_url)?.final_url || links.contact_sheet || links.gallery || '';
    const status = run.status || 'unknown';
    const chips = [];
    chips.push(['Concepts', concepts.length ? concepts.filter(c => c.final_url).length + '/' + num(summary.concepts_planned, concepts.length) : num(summary.completed_paintings, 0)]);
    if (summary.board_references !== undefined) chips.push(['Board ideas', summary.board_references]);
    if (summary.generated_candidates !== undefined) chips.push(['Generated refs', summary.generated_candidates]);
    if (summary.max_side) chips.push(['Long side', summary.max_side + ' px']);
    if (summary.parallel_workers) chips.push(['Workers', summary.parallel_workers]);
    if (summary.imagegen_device) chips.push(['Device', String(summary.imagegen_device).toUpperCase()]);
    if (generator.backend) chips.push(['Engine', generator.backend]);
    const actions = [];
    actions.push('<a class="btn primary" href="' + esc(run.details_url || ('/run/' + run.run_id)) + '">Open detailed page</a>');
    if (links.gallery) actions.push('<a class="btn secondary" href="' + esc(links.gallery) + '" target="_blank" rel="noopener">Painting gallery</a>');
    if (links.board) actions.push('<a class="btn secondary" href="' + esc(links.board) + '" target="_blank" rel="noopener">Inspiration board</a>');
    if (links.contact_sheet) actions.push('<a class="btn ghost" href="' + esc(downloadUrl(links.contact_sheet)) + '">Download contact sheet</a>');
    if (links.zip) actions.push('<a class="btn ghost" href="' + esc(downloadUrl(links.zip)) + '">Download ZIP</a>');
    const mini = concepts.filter(c => c.final_url).slice(0, 5).map(c => '<div class="mini-concept"><img loading="lazy" src="' + esc(c.final_url) + '" alt="' + esc(c.title || c.concept_id) + '"><span>' + esc(c.title || c.concept_id) + '</span></div>').join('');
    const error = run.error ? '<div class="run-error">' + esc(typeof run.error === 'object' ? (run.error.message || JSON.stringify(run.error)) : run.error) + '</div>' : '';
    return '<article class="run-card">' +
      (preview ? '<a class="run-preview" href="' + esc(run.details_url || '#') + '"><img loading="lazy" src="' + esc(preview) + '" alt="' + esc(run.subject || run.run_id) + '"><span class="pill ' + esc(status) + ' preview-badge">' + esc(statusLabel(status)) + '</span></a>' : '<div class="run-preview no-image">No preview</div>') +
      '<div class="run-content"><div class="run-head"><div><h3>' + esc(run.subject || run.run_id) + '</h3><div class="run-id">' + esc(run.run_id) + (run.style ? ' · ' + esc(run.style) : '') + (run.updated_at ? ' · ' + esc(timeText(run.updated_at)) : '') + '</div></div><span class="pill ' + esc(status) + '">' + esc(statusLabel(status)) + '</span></div>' +
      '<div class="run-chips">' + chips.map(([label, value]) => '<span class="chip"><span>' + esc(label) + '</span><b>' + esc(value) + '</b></span>').join('') + '</div>' +
      (mini ? '<div class="run-concepts">' + mini + '</div>' : '') + error +
      '<div class="run-actions">' + actions.join('') + '</div></div></article>';
  }).join('');
}
async function stopJob() {
  formError.textContent = '';
  try { await postJson('/api/stop', {}); await loadState(); }
  catch (err) { formError.textContent = err.message; }
}
startBtn.addEventListener('click', async () => {
  formError.textContent = '';
  const sources = Array.from(sourceChecks.querySelectorAll('input:checked')).map(x => x.value);
  if (!subject.value.trim()) { formError.textContent = 'Enter something to paint.'; return; }
  if (!sources.length) { formError.textContent = 'Choose at least one inspiration source.'; return; }
  if (!styleSelect.value) { formError.textContent = 'Choose a style.'; return; }
  try {
    await postJson('/api/run', {subject: subject.value.trim(), sources, style: styleSelect.value, aspect: aspect.value, concepts: concepts.value, resolution: resolution.value, parallel: parallel.value});
    await loadState();
  } catch (err) { formError.textContent = err.message; }
});
stopBtn.addEventListener('click', stopJob);
setInterval(() => {
  if (!activeJobId || !$('activeElapsed')) return;
  const job = {started_at: new Date(activeStartedAt).toISOString(), ended_at: null};
  $('activeElapsed').textContent = elapsedText(job);
}, 1000);
loadState(); setInterval(loadState, 1200);
</script>
</body>
</html>
"""


def _status_pill(status: object) -> str:
    value = str(status or "unknown")
    return f'<span class="pill {_e(value)}">{_e(value.replace("_", " "))}</span>'


def _link_button(url: str | None, label: str, kind: str = "secondary", *, new_tab: bool = False, download: bool = False) -> str:
    if not url:
        return ""
    extra = ' target="_blank" rel="noopener"' if new_tab else ""
    if download:
        extra += " download"
    return f'<a class="btn {_e(kind)}" href="{_e(url)}"{extra}>{_e(label)}</a>'


def _media_figure(media: dict[str, Any] | None, *, small: bool = False, title: str | None = None) -> str:
    if not media:
        return ""
    label = title or media.get("caption") or media.get("name") or "image"
    sub = media.get("name") or ""
    if media.get("title"):
        sub = f'{media.get("provider") or ""} · {media.get("name") or ""}'
    return (
        f'<figure class="media-figure{" small" if small else ""}">'
        f'<a class="image-link" href="{_e(media["url"])}" target="_blank" rel="noopener">'
        f'<img loading="lazy" src="{_e(media["url"])}" alt="{_e(label)}"></a>'
        f'<figcaption class="media-caption"><div><div class="title">{_e(label)}</div><div class="sub">{_e(sub)}</div></div>'
        f'<a class="btn primary" href="{_e(media["download_url"])}" download>Download PNG</a></figcaption></figure>'
    )


def _media_card(media: dict[str, Any], *, title: str | None = None, subtitle: str = "", badges: list[str] | None = None, portrait: bool = False) -> str:
    label = title or media.get("caption") or media.get("title") or media.get("name") or "image"
    badge_html = "".join(f'<span class="badge {_e("chosen" if b == "VLM choice" else "muted")}">{_e(b)}</span>' for b in (badges or []))
    actions = (
        f'<div class="card-actions">'
        f'<a class="btn primary" href="{_e(media["download_url"])}" download>Download</a>'
        f'<a class="btn ghost" href="{_e(media["url"])}" target="_blank" rel="noopener">Open full size</a></div>'
    )
    return (
        f'<div class="media-card{" chosen" if badges and "VLM choice" in badges else ""}{" portrait" if portrait else ""}">'
        f'<a class="image-link" href="{_e(media["url"])}" target="_blank" rel="noopener">'
        f'<img loading="lazy" src="{_e(media["url"])}" alt="{_e(label)}"></a>'
        f'<div class="card-body">'
        f'<div class="card-badges">{badge_html}</div>'
        f'<div class="card-title">{_e(label)}</div>'
        f'<div class="card-sub">{_e(subtitle or media.get("name") or "")}</div>{actions}</div></div>'
    )


def _grid(items: list[dict[str, Any]], *, kind: str, empty_text: str = "") -> str:
    if not items:
        return f'<div class="empty-concepts">{_e(empty_text or "Nothing recorded for this section.")}</div>' if empty_text else ""
    cards: list[str] = []
    for index, item in enumerate(items, start=1):
        if kind == "candidates":
            title = f"Candidate {index}"
            subtitle = f"seed {item.get('seed')}" if item.get("seed") is not None else ""
            if item.get("similarity") is not None:
                subtitle += f" · similarity {item.get('similarity')}/64"
            badges = ["VLM choice"] if item.get("selected") else []
        elif kind == "ideas":
            title = item.get("title") or f"Board idea {index}"
            subtitle = f"{item.get('provider') or ''} · {item.get('name') or ''}"
            badges = ["Board reference"]
        elif kind == "stages":
            title = item.get("caption") or item.get("name") or f"Stage {index}"
            subtitle = "high-resolution generation stage" if "hire" in title.lower() else "generation stage"
            badges = ["Intermediate"]
        else:
            title = item.get("caption") or item.get("name") or f"Image {index}"
            subtitle = item.get("name") or ""
            badges = []
        cards.append(_media_card(item, title=title, subtitle=subtitle, badges=badges, portrait=kind == "ideas"))
    return '<div class="media-grid">' + "".join(cards) + "</div>"


def _summary_cards(detail: dict[str, Any]) -> str:
    summary = detail.get("summary") or {}
    generator = detail.get("generator") or {}
    known = [
        ("Concepts planned", summary.get("concepts_planned")),
        ("Completed paintings", summary.get("completed_paintings")),
        ("Shared-board references", summary.get("board_references")),
        ("Generated candidates", summary.get("generated_candidates")),
        ("Sources requested", summary.get("requested_sources")),
        ("Painting long side", f'{summary.get("max_side")} px' if summary.get("max_side") else None),
        ("Parallel workers", summary.get("parallel_workers")),
        ("Generation device", str(summary.get("imagegen_device") or generator.get("device") or "").upper() or None),
        ("Generator backend", generator.get("backend")),
        ("Base steps", generator.get("steps")),
        ("Guidance", generator.get("guidance")),
        ("High-res target", f'{generator.get("hires_max_side")} px' if generator.get("hires_max_side") else None),
    ]
    cards = []
    for label, value in known:
        if value is None or value == "":
            continue
        if isinstance(value, list):
            value = ", ".join(str(v) for v in value) if value else "none"
        cards.append(
            f'<div class="stat-card"><div class="stat-label">{_e(label)}</div><div class="stat-value">{_e(value)}</div></div>'
        )
    return '<div class="detail-stats">' + "".join(cards) + "</div>"


def _download_links(detail: dict[str, Any]) -> str:
    links = detail.get("links") or {}
    downloads = detail.get("download_links") or {}
    actions: list[str] = []
    for key, label, kind, new_tab in (
        ("gallery", "Open painting gallery", "primary", True),
        ("board", "Open inspiration board", "secondary", True),
        ("result", "View result.json", "ghost", True),
        ("run_log", "View run log", "ghost", True),
    ):
        if links.get(key):
            actions.append(_link_button(links[key], label, kind, new_tab=new_tab))
    for key, label in (
        ("zip", "Download complete ZIP"),
        ("contact_sheet", "Download contact sheet"),
        ("result", "Download result.json"),
    ):
        if downloads.get(key):
            actions.append(_link_button(downloads[key], label, "secondary" if key != "zip" else "primary", download=True))
    return '<div class="detail-actions">' + "".join(actions) + "</div>"


def _variant_block(variant: dict[str, Any], index: int) -> str:
    parts: list[str] = [
        '<div class="variant-block"><div class="variant-head"><div>'
        f'<h4>{_e(variant.get("variant_id") or f"Variant {index}")} · {_e(variant.get("title") or "Re-roll")}</h4>'
        f'<div class="variant-meta">seed {_e(variant.get("seed") if variant.get("seed") is not None else "—")}'
    ]
    if variant.get("similarity") is not None:
        parts.append(f' · similarity {_e(variant.get("similarity"))}/64')
    parts.append(f' · {_status_pill(variant.get("status"))}</div></div></div>')
    if variant.get("error"):
        parts.append(f'<div class="run-error">{_e(variant.get("error"))}</div>')
    if variant.get("final") or variant.get("reference"):
        parts.append(
            '<div class="hero-media">'
            + _media_figure(variant.get("final"), title="Re-roll final painting")
            + _media_figure(variant.get("reference"), small=True, title="Re-roll generated reference")
            + "</div>"
        )
    if variant.get("rationale"):
        parts.append(f'<div class="rationale"><b>VLM quality rationale:</b> {_e(variant.get("rationale"))}</div>')
    if variant.get("candidates"):
        parts.append(f'<div class="detail-group"><h3>Re-roll candidates</h3><p class="group-lead">Fresh seeds generated from the saved brief.</p>{_grid(variant["candidates"], kind="candidates")}</div>')
    if variant.get("stages"):
        parts.append(f'<div class="detail-group"><h3>Re-roll high-res stages</h3><p class="group-lead">Intermediate images before the final painting.</p>{_grid(variant["stages"], kind="stages")}</div>')
    parts.append("</div>")
    return "".join(parts)


def _concept_section(concept: dict[str, Any], index: int, run_id: str) -> str:
    title = concept.get("title") or concept.get("concept_id") or f"Concept {index}"
    providers = ", ".join(str(p) for p in (concept.get("source_providers") or [])) or "shared board"
    chips = [
        f'<span class="chip">Seed <b>{_e(concept.get("seed") if concept.get("seed") is not None else "—")}</b></span>',
        f'<span class="chip">Style <b>{_e(concept.get("style") or "—")}</b></span>',
        f'<span class="chip">Board ideas <b>{len(concept.get("ideas") or [])}</b></span>',
        f'<span class="chip">Inspiration <b>{_e(providers)}</b></span>',
    ]
    originality = concept.get("originality_check") or {}
    if originality:
        chips.append(f'<span class="chip">Similarity <b>{_e(originality.get("hamming_distance"))}/64</b> (threshold {_e(originality.get("threshold"))})</span>')
    reroll_button = ""
    if concept.get("status") == "completed":
        reroll_button = (
            f'<button class="btn secondary reroll-btn" type="button" data-run="{_e(run_id)}" '
            f'data-concept="{_e(concept.get("concept_id"))}">Re-roll &amp; repaint</button>'
        )
    parts = [
        f'<section class="panel detail-concept"><div class="concept-head"><div><h2>{_e(title)}</h2>'
        f'<div class="concept-meta">{_e(concept.get("concept_id"))} · original concept generated from the shared board</div></div>'
        f'<div class="concept-head-actions">{_status_pill(concept.get("status"))}{reroll_button}</div></div>'
        f'<div class="concept-chips">{"".join(chips)}</div>'
    ]
    if concept.get("final") or concept.get("reference"):
        parts.append(
            '<div class="hero-media">'
            + _media_figure(concept.get("final"), title="Final oil painting")
            + _media_figure(concept.get("reference"), small=True, title="Chosen generated reference")
            + "</div>"
        )
    else:
        parts.append('<div class="empty-concepts">This concept has no saved final painting. The generation and source artifacts are shown below where available.</div>')
    if concept.get("prompt") or concept.get("rationale"):
        parts.append('<div class="text-panel">')
        if concept.get("prompt"):
            parts.append(f'<h4>Scene prompt</h4><p class="prompt-text">{_e(concept.get("prompt"))}</p>')
        if concept.get("negative_prompt"):
            parts.append(f'<div class="rationale"><b>Negative prompt:</b> {_e(concept.get("negative_prompt"))}</div>')
        if concept.get("rationale"):
            parts.append(f'<div class="rationale"><b>VLM quality rationale:</b> {_e(concept.get("rationale"))}</div>')
        parts.append("</div>")
    if concept.get("candidates"):
        parts.append(
            '<div class="detail-group"><h3>Generated candidates</h3>'
            '<p class="group-lead">Original text-only diffusion candidates, including the one chosen by the VLM.</p>'
            + _grid(concept["candidates"], kind="candidates") + "</div>"
        )
    if concept.get("stages"):
        parts.append(
            '<div class="detail-group"><h3>High-resolution stages</h3>'
            '<p class="group-lead">Intermediate images written on the way to the generated reference.</p>'
            + _grid(concept["stages"], kind="stages") + "</div>"
        )
    if concept.get("ideas"):
        parts.append(
            '<div class="detail-group"><h3>Inspiration board ideas</h3>'
            '<p class="group-lead">Reference thumbnails from the shared board that informed this concept.</p>'
            + _grid(concept["ideas"], kind="ideas") + "</div>"
        )
    for variant_index, variant in enumerate(concept.get("variants") or [], start=1):
        parts.append(_variant_block(variant, variant_index))
    parts.append("</section>")
    return "".join(parts)


def render_run_detail_page(detail: dict[str, Any]) -> str:
    subject = detail.get("subject") or detail.get("run_id")
    style = detail.get("style") or "—"
    concepts = detail.get("concepts") or []
    sections = "".join(
        _concept_section(concept, i, detail.get("run_id")) for i, concept in enumerate(concepts, start=1)
    )
    if not sections:
        sections = '<div class="empty-concepts">This run has no concept artifacts recorded. Use the links above to open its gallery, board, result JSON, or log.</div>'
    error = detail.get("error") or ""
    if isinstance(error, dict):
        error = json.dumps(error, ensure_ascii=False)
    error_html = f'<div class="run-error">Run error: {_e(error)}</div>' if error else ""
    generated = detail.get("generator") or {}
    generator_note = ""
    if generated:
        generator_note = (
            f'<div class="detail-sub">Generated by {_e(generated.get("backend") or "generator")}'
            f' · {_e(generated.get("model") or "")}'
            f' · {_e(generated.get("device") or "auto")}'
            f' · {_e(generated.get("steps") or "—")} steps'
            f' · guidance {_e(generated.get("guidance") if generated.get("guidance") is not None else "—")}'
            f' · high-res max {_e(generated.get("hires_max_side") or "—")} px</div>'
        )
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{_e(subject)} · Painter Studio</title><style>{STUDIO_CSS}</style></head><body><div class="detail-shell">'
        '<div class="detail-top"><a class="breadcrumb" href="/">← Back to Studio</a>'
        '<div class="detail-sub">Run details &amp; downloadable artifacts</div></div>'
        '<section class="panel detail-hero"><div class="eyebrow">Run result</div>'
        f'<h1>{_e(subject)}</h1><div class="detail-sub">{_e(detail.get("run_id"))} · {_status_pill(detail.get("status"))}'
        f' · style: {_e(style)}</div>{generator_note}'
        f'{_summary_cards(detail)}{_download_links(detail)}{error_html}'
        '<div class="form-error" id="detailError" role="alert"></div></section>'
        '<div class="detail-section-title"><span class="num">✦</span><h2>Concepts and generation artifacts</h2></div>'
        f'{sections}'
        '<div class="detail-footer">Painter Studio · local-only run artifacts · click any image to open it full size</div>'
        '</div><script>'
        "document.querySelectorAll('.reroll-btn').forEach(btn => btn.addEventListener('click', async () => {"
        "const errorBox = document.getElementById('detailError'); errorBox.textContent = '';"
        "const original = btn.textContent; btn.disabled = true; btn.textContent = 'Starting re-roll…';"
        "try { const response = await fetch('/api/reroll', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({run_id:btn.dataset.run, concept_id:btn.dataset.concept})});"
        "let data = {}; try { data = await response.json(); } catch (_) {}"
        "if (!response.ok) throw new Error(data.error || ('HTTP ' + response.status));"
        "btn.textContent = 'Re-roll started'; errorBox.textContent = 'Re-roll started. Opening the Studio control room…'; setTimeout(() => { window.location.href = '/'; }, 900);"
        "} catch (err) { btn.disabled = false; btn.textContent = original; errorBox.textContent = err.message; }"
        "}));"
        '</script></body></html>'
    )


def render_not_found_page(message: str = "That run was not found.") -> str:
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>Not found · Painter Studio</title><style>{STUDIO_CSS}</style></head><body><div class="detail-shell">'
        f'<section class="panel detail-hero"><div class="eyebrow">Painter Studio</div><h1>Not found</h1><p class="panel-lead">{_e(message)}</p>'
        '<div class="detail-actions"><a class="btn primary" href="/">Back to Studio</a></div></section></div></body></html>'
    )
