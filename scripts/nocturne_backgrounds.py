"""Generate the ten large Nocturne hero backgrounds (one per Studio style) straight with SDXL.

    PYTHONPATH=src python scripts/nocturne_backgrounds.py all            # every style, seed 11
    PYTHONPATH=src python scripts/nocturne_backgrounds.py anime pixel    # some styles
    PYTHONPATH=src python scripts/nocturne_backgrounds.py all --seed 12  # another take

Images are rendered at 1344x768, upscaled by the hires pass to about 2560 px wide, centre-cropped to 2560x1440
and written to frontend/backgrounds-new/ (not into public/, so nothing changes until the pictures are approved).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "frontend" / "previews" / "backgrounds-new"
W, H = 2560, 1440
BASE = (1344, 768)

# Hero order = bg-1 ... bg-10 in the app. The left third stays calm because the headline sits there.
CALM = "wide cinematic landscape composition, the subject placed right of centre, the left third calm and uncluttered, no text, no people close to the camera"
SCENES: dict[str, tuple[str, str]] = {
    "photorealistic": ("photorealistic cinematic", "a lone wooden pier stretching into a mirror-calm alpine lake at blue hour, an enormous pale moon rising behind jagged snowy peaks, low drifting mist, a single glowing lantern at the end of the pier, ultra detailed, volumetric light"),
    "3d-render": ("3d render", "a magical floating island with a cosy lantern-lit cottage, tiny waterfalls spilling into the clouds, glowing mushrooms and fireflies, warm window light against a deep twilight sky, whimsical Pixar-style animated film still"),
    "flat-vector": ("flat vector illustration", "a lone sailboat on a calm sea of layered navy waves under an enormous golden crescent moon, stylised layered mountains in the distance, tiny stars, bold shapes, limited palette of navy, cream and gold, poster composition"),
    "anime": ("anime key visual", "a huge whale-shaped airship drifting over a sunlit seaside town, towering cumulus clouds, bright blue sky, terracotta roofs and green hills below, paper lanterns, hand painted Studio Ghibli style background art, wind and wonder"),
    "concept-art": ("digital concept art", "a gigantic ancient stone colossus half buried in a misty canyon, tiny explorers with lanterns on a stair at its feet, shafts of golden light through fog, overgrown ruins, epic scale, matte painting"),
    "watercolour": ("watercolour and ink", "a quiet autumn forest with an old stone footbridge over a stream, hundreds of glowing paper lanterns floating between the trees, a small fox on the bridge, loose washes, ink linework, pigment blooms, cold press paper texture, golden and teal"),
    "isometric": ("isometric low poly", "an isometric low poly floating island at dusk with a striped lighthouse, a small village with glowing windows, a waterfall falling off the edge, tiny pine trees, soft pastel gradient sky with clouds, diorama, clean geometry"),
    "retro-print": ("retro vintage print", "a 1950s travel poster of a silver rocket lifting off from a desert canyon at sunset, huge sun disc, layered red mesas, halftone dots, risograph screen print in teal, cream, orange and navy, paper grain"),
    "pixel-art": ("pixel art", "a rain soaked neon city street at night, glowing signs in pink and cyan, a lone figure with an umbrella walking away, puddle reflections, tall towers fading into fog, detailed 16-bit pixel art, crisp square pixels, limited palette"),
    "surreal": ("surreal dreamlike", "a colossal whale made of stars swimming through a violet twilight sky above an endless desert of silver dunes, a tiny figure holding a lantern below, aurora ribbons, floating glowing particles, double exposure, dreamlike and cinematic"),
    # Only used for the style picker thumbnail (the style has no hero background).
    "game-item": ("cartoon game item", "one single round glass potion bottle with a cork stopper, glowing blue liquid with tiny sparkles, centred, soft pastel teal backdrop with a gentle vignette"),
}
NEGATIVE = (
    "text, letters, watermark, signature, logo, frame, border, low quality, blurry, jpeg artifacts, deformed, "
    "extra limbs, bad anatomy, oversaturated, flat lighting, cropped, duplicate, ugly"
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("styles", nargs="+")
    parser.add_argument("--seed", type=int, default=11)
    args = parser.parse_args()
    from painter_pipeline.config import load_settings
    from painter_pipeline.image_generation import deterministic_seed, generate_with_lease
    from painter_pipeline.pipeline import new_run_dir
    from painter_pipeline.runlog import RunLogger
    from painter_pipeline.styles import compose_image_prompt

    names = list(SCENES) if args.styles == ["all"] else args.styles
    settings = load_settings()
    run_dir = new_run_dir(settings, "nocturne-backgrounds")
    logger = RunLogger(run_dir, echo=True)
    jobs = []
    for name in names:
        style, body = SCENES[name]
        jobs.append({
            "job_id": name,
            "prompt": compose_image_prompt(f"{body}, {CALM}", style),
            "negative_prompt": NEGATIVE,
            "seed": deterministic_seed("nocturne-bg", name, args.seed),
            "width": BASE[0], "height": BASE[1], "highres_max_side": W,
            "steps": settings.imagegen_steps, "guidance": settings.imagegen_guidance,
            "output": str(run_dir / "raw" / f"{name}.png"),
        })
    payload = generate_with_lease(settings, jobs, run_dir, logger)
    OUT.mkdir(parents=True, exist_ok=True)
    for item in payload.get("jobs", []):
        if not item.get("ok"):
            print("FAILED", item.get("job_id"), item.get("error"), file=sys.stderr)
            continue
        image = Image.open(item["output"]).convert("RGB")
        if image.width < W:
            image = image.resize((W, round(image.height * W / image.width)), Image.LANCZOS)
        top = max(0, (image.height - H) // 2)
        image = image.crop((0, top, W, top + H))
        image.save(OUT / f"{item['job_id']}-s{args.seed}.png", optimize=True)
        print("saved", item["job_id"], image.size, f"{item.get('elapsed_s')}s", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
