# Painter Loop — implementation and verification report

## Result

The current branch (`version-nocturne-v4`) makes image generation deliberately
simple and faster:

- SDXL generates **one reference per concept** instead of multiple candidates;
- that single image is used **directly** — no similarity comparison and no VLM
  candidate chooser;
- the local VLM still writes the original concept brief; only its “pick the best
  candidate” job is removed;
- re-roll follows the same single-reference rule;
- default `PAINTER_IMAGEGEN_CANDIDATES` is now **1**, and the pipeline forces one
  even if the legacy environment value is set higher;
- with 4 concepts, exactly **4 reference images** are now generated (one per
  concept) instead of 8 with the old default of 2 each.

All Nocturne v3 work (optional oil painting, animated progress card, glowing active
step, friendly wording and unified live gallery) remains in place. The current
branch has **80 passing unit tests**. The previous v3 commit is the parent.

The previous [interactive sample](../runs/interactive-sample) and original
[theme-mode sample](../runs/sample) remain as history. Sample directories are
byte-for-byte copies of their completed runs; their `result.json` files retain the
original absolute artifact paths while links here use the preserved copies.

## Nocturne v4 — single generated reference per concept (current)

### Candidate policy

- Removed the multi-candidate loop in `inspiration_pipeline.py`: each concept now
  creates exactly one generation job and one `generated/candidate_1.png`.
- The single generated image is immediately recorded as
  `chosen_generated`, with a synthetic
  `generated_selection = {mode: "single_candidate", chosen_id: "generated_1", ...}`.
- Removed `compare_generated_to_references(...)` from the pipeline and re-roll.
  Generated images are not rejected by a dHash near-copy threshold.
- Removed `choose_generated_candidate(...)` from the pipeline and re-roll. The VLM
  still runs for `create_inspiration_brief`; it no longer compares candidate
  references or rejects all of them.
- The reference sidecar records `candidate_policy: "single_generated_reference"`
  and `originality_check: null`; result metadata records
  `candidates_per_concept: 1`, `similarity_threshold: null`.
- `PAINTER_IMAGEGEN_CANDIDATES` default changed from 2 to 1 and `.env.example`
  documents the single-reference policy. The pipeline hard-codes one generation
  job per concept so an old environment value cannot reintroduce multiple
  candidates.
- Re-roll now needs only the saved brief, generates one image with a new seed, and
  uses it directly. The requirement for saved reference thumbnails is gone.
- The imagegen worker writes its final stage to
  `generated/stages/candidate_1-hires.png` and copies that file to
  `generated/candidate_1.png`. `StudioManager.get_run_detail()` now hashes stage
  files and hides any stage that is byte-identical to a candidate, so the Stage
  displays the single reference only once.
- Studio wording changed from “Choosing the strongest” to “Using the generated
  reference”. The Stage shows “1 generated reference · used directly”.

### Speed impact

- Reference generation image work is halved by default: one SDXL pass per concept
  instead of two. With 4 concepts this is 4 generated images instead of 8.
- The dHash similarity comparison and one VLM chooser call per concept are removed.
  The VLM brief/idea analysis still runs.
- The oil-painting stage is unchanged: if Oil painting is on, Hydrogen Brush time
  remains the dominant cost. If it is off (default), the faster generation path is
  the whole run.

### Verification

- **80 tests pass** after updating pipeline/reroll assertions and adding the
  byte-identical stage dedupe test.
- Pipeline test asserts 2 generation jobs for 2 concepts (one each), 1 candidate
  per concept, zero VLM chooser calls, no similarity field, candidate policy in
  the sidecar, and single-candidate metadata for both painted and generated-only
  paths.
- Re-roll test asserts 1 generated candidate, zero VLM chooser calls and
  `similarity = None`.

## Nocturne v3 — optional painting, friendly progress and unified live gallery (history)

### Optional oil painting

- New `Settings.oil_painting` (`PAINTER_OIL_PAINTING`, default **false**), CLI
  `--oil-painting` / `--no-oil-painting`, and Studio toggle `#oilPainting`.
- `Settings.oil_painting` is returned in `/api/state` defaults; the Studio payload
  sends `oil_painting`; `StudioManager.start_run()` passes the matching CLI flag
  and records it on the job (`_public_job` exposes it).
- `run_inspiration_pipeline(..., oil_painting=False)` skips the gallery viewer and
  Hydrogen Brush entirely. The VLM-selected generated reference is copied to
  `concepts/<concept>/final.png`, given a `final_export` record, and recorded with
  `paint.mode = generated_image_only`. No ORA is created.
- The generated-only path makes a contact sheet and `paintings.zip` with the
  generated final PNGs; its README correctly says oil painting was skipped.
- Re-roll checks the run's `oil_painting` flag. Generated-only re-rolls skip
  `paint_with_hydrogen`; painted runs still repaint. Variant summaries expose
  `oil_painting`, `painted_ora`, and `paint_duration_s = None` for generated-only.
- Stage labels switch to “AI-generated original · no oil pass”, “Download final
  image”, and an `Output: Generated image only` metadata line. The re-roll button
  reads “Re-roll image”.

### Studio form and stage behaviour

- Removed the Parallel field. Studio computes `parallel = max(1, concepts)` for a
  chosen concept count, or the configured default for auto concepts.
- Added the **Oil painting — optional** switch with explanatory copy, off by
  default. The form clearly says generated images are final unless the user opts in.
- The active run replaces the hero with the full-width animated progress card and
  live canvas cards.
- The glowing current step is driven by the job log: Explore Ideas, Analyze Visuals,
  Compose Scene, Paint Details (only when oil is on), Finalize. Generated-only runs
  have four stages and never show Paint Details.
- Live card status and detail text uses friendly copy: “Thinking about the scene”,
  “Creating references”, “Choosing the strongest image”, “Laying in the first
  strokes”, “Building the scene”, “Adding detail”, “Finishing touches”, “Ready to
  view”. Raw phase strings and logs are not rendered.
- The ribbon canvas is optimized for real-time use: 1× resolution, fewer particles,
  no per-particle shadow blur, and it pauses while idle; `prefers-reduced-motion`
  is respected.

### Unified live gallery

- Replaced the old dark-teal live gallery HTML/CSS with `_NOCTURNE_GALLERY_PAGE`
  and `_NOCTURNE_GALLERY_CSS` in `gallery_viewer.py`: Nocturne logo, embedded
  favicon assets, gold palette, serif titles, stage bar and live cards.
- Live cards show title, friendly stage/detail, percentage and progress bar only.
  Technical reference/seed/prompt/log/output sections were removed from the live
  view; `/idea/`, `/reference/`, `/final/`, `/events`, `/frame/` routes remain for
  the model/frames and final output.
- The viewer serves `/assets/` through `nocturne_ui.asset()` and accepts a
  `studio_url` for the Back to Studio link.
- The finished static `live.html` snapshot is also Nocturne-styled, with relative
  final-image paths and no EventSource script.

### Verification

- **79 tests pass**: new tests cover Studio defaults/toggle/parallel, generated-only
  pipeline finals and ZIP contents, generated-only re-roll, and the updated live
  gallery markup/friendly progress fields.
- Real Chrome via CDP verified:
  - idle Studio form fits with the Concept-only field and Oil painting switch:
    `.cache/ui-previews/nocturne-v3/actual-idle.png`;
  - single live job: 5 steps, 1 glowing Paint Details step, live frame loaded:
    `actual-active-single.png`;
  - four concurrent live jobs: 5 steps, all four live frames loaded:
    `actual-active-multi.png`;
  - generated-only job: 4 steps, 1 glowing Compose Scene step:
    `actual-active-generated-only.png`;
  - unified live gallery: `actual-live-gallery.png`.

## Nocturne v2 — logo, readability and live drawing (history)

### Logo and typography

- Package assets: `src/painter_pipeline/assets/nocturne-logo.svg`,
  `nocturne-favicon.svg`, and `nocturne-favicon.png`.
- Served through the local Studio `/assets/` route; every Studio, Gallery, Stage
  and not-found page includes header logo and favicon links.
- Typography scale increased across the site: Studio lead 17px, form labels 11px,
  inputs 13px, subject 24px; Archive title 61px, cards 25px with 13px metadata;
  Stage title 54px, metadata values 14px, quote 17px, artifact labels 11px,
  captions 10px, downloads 12px.

### Live drawing mechanism

- `StudioManager._job_live_concepts()` scans the active run's concept folders and
  returns per-concept title, preview image URL, phase text, pass/round progress
  percentage, elapsed paint time, sequence number and `has_live_frame`.
- `_public_job()` now includes `live_concepts`; the front-end polls `/api/state`
  every 1.2 s and refreshes live frames every 450 ms.
- When a job reaches painting, `job.gallery_url` is present from the existing
  `GalleryPaintingView` SSE process. Each Nocturne canvas loads
  `${gallery_url}/frame/<concept_id>?t=<timestamp>` — the same real live frame
  route the original gallery uses — and loads asynchronously via an `Image`
  preloader before swapping the visible canvas.
- Before live frames exist, the canvas uses the generated candidate/reference
  preview. With no active job the page returns to the normal Studio hero.

### Parallel interface

- **1 concept:** hero layout with the large `Live drawing` panel on the right
  (actual frame, stage pills, phase text, elapsed time, gallery link, Stop).
- **2 concepts:** full-width Live atelier with two side-by-side live painting cards.
- **3–4+ concepts:** 2×2 Live atelier grid. Each card shows concept number/title,
  live canvas, phase text, real percentage/progress bar, status and a Stage link.
- Run-level header: concept/painter counts, overall stage bar, elapsed time, Open
  live gallery and one Stop/whole run button.
- Archive stays server-rendered; after a run completes the next page load shows new
  works.

### Verification

- **77 tests pass** (added gallery artwork enumeration, live concept progress
  extraction, favicon/logo asset routes and Nocturne page assertions).
- `/assets/nocturne-logo.svg`, `nocturne-favicon.svg`, and `nocturne-favicon.png`
  returned 200 with correct content types.
- Real idle Studio screenshot confirms logo, enlarged typography and header/tab
  icon links: `.cache/ui-previews/nocturne-v2/verify-idle.png`.
- Simulated active single-concept run with a real frame server: actual harbor
  `live.jpg` loaded into the embedded Nocturne Live drawing panel at 44% with phase
  text `Pass 3/6…`, stage bar and Stop: `verify-active-single.png`.
- Simulated active four-concept run with real beach live frames: 2×2 Live atelier
  loaded all four frames with per-concept percentages (78/39/94/56%), phase text,
  progress bars and Stage links: `verify-active-multi.png`.
- `node --check` passed for the new Studio JavaScript.
- Previews before implementation: `.cache/ui-previews/nocturne-v2/index.html`.

## Nocturne UI branch (history)

### Implemented views

- **Studio (`/`)**: full-bleed hero using the latest existing painting, Nocturne
  brand/nav, subject + style select + aspect + concept + canvas + parallel form,
  source chip toggles, Begin painting, and a dynamic **Now playing** card. While a
  job runs, the card shows a live candidate preview, status, current stage,
  elapsed time, latest event, Live gallery, Run details, and Stop.
- **Gallery — The Archive (`/gallery`)**: `StudioManager.gallery_artworks()`
  enumerates every concept with a `final.png` across all runs (8 real works on
  this workspace). The page has a working client-side search box and
  All/Completed/Partial filters; cards show final image, status, style, dimensions,
  seed, concept count, board-idea/candidate counts, and a Details link to the exact
  concept anchor.
- **Detail — The Stage (`/run/<run-id>`)**: museum-framed final painting, metadata
  grid (style, seed, concept position, originality, completed, painting time), VLM
  rationale, inspiration thumbnails, and a **From board to canvas** strip with
  individual downloadable idea/candidate/stage/reference thumbnails. Root artifacts
  (ZIP, contact sheet, result JSON, run log, board, live gallery) are linked.
  Re-roll & repaint is restored; re-roll variants render their final/reference/
  candidates/stages. Multi-concept runs get concept tabs and a Stage section per
  concept.
- **Nocturne UI code**: `nocturne_ui.py` contains the three page templates/CSS and
  renderers. The obsolete `studio_ui.py` was removed. `studio.py` now routes `/`,
  `/gallery`, `/run/<id>`, `/files/`, and `/download/` through Nocturne.
- Detail data gained image width/height and paint duration; active jobs gained a
  `preview_url` pointing to the newest generated candidate/final image.

### Verification

- **76 tests pass**, including updated Nocturne main/detail assertions and new
  coverage for `/gallery`, gallery artwork enumeration, and concept anchors.
- Real ephemeral-server HTTP smoke: `/`, `/gallery`, and `/run/<real-id>` returned
  `200`; homepage JS and detail-page re-roll script passed `node --check`.
- Headless-Chrome screenshots of the actual server pages reviewed:
  `.cache/ui-previews/nocturne-live-home.png`,
  `nocturne-live-gallery.png`, `nocturne-live-detail.png`, and
  `nocturne-live-active.png` (simulated running job).
- Archive screenshot shows 8 real existing paintings with search/filter controls.
- Stage screenshot shows the real 1600 × 1216 final, reference/candidates/stages,
  individual ↓ download buttons, re-roll, and root artifact links.
- No new pipeline run was needed; existing completed/partial runs are used.

## Studio polish branch (history)

### UI changes

- **Style input is now a select** with the default plus moody cinematic, cinematic,
  impressionist, vibrant, minimalist, dramatic chiaroscuro, soft pastel, film noir,
  storybook illustration, watercolour wash, and old master. A custom configured
  default is still inserted as an option.
- **Homepage redesign** (`studio_ui.py`): branded header with generator/backend
  pill, composed form panel, source chips, three-column settings row, improved
  buttons, dark glass panels, gradients, focus states, responsive layout.
- **Live control room:** active job title/status, metadata chips, a four-stage
  progress bar derived from the log, latest event, ticking elapsed timer, live
  gallery iframe when the viewer URL appears, live output links, console log, and
  stop button. The form also exposes Stop while active. The idle state has a
  designed orb/placeholder instead of an empty panel.
- **Run-history cards:** preview image/status badge, subject, run id, style,
  updated time, chips for completed concepts, board ideas, generated references,
  long side, workers, device, and backend, plus concept thumbnails, gallery/board
  links, contact-sheet and ZIP downloads, and the **Open detailed page** primary
  button.
- **Detailed run page** (`GET /run/<run-id>`): run result header, status, run id,
  style, generator/model/device/steps/guidance/high-res target, summary stat cards,
  links/downloads for gallery, board, result JSON, run log, full ZIP, and contact
  sheet. Per concept it shows the final oil painting, chosen generated reference,
  full scene/negative prompt, VLM rationale and similarity, all generated
  candidates (selected one marked), high-res intermediate stages, and inspiration
  board thumbnails used. Re-roll variants show their final, reference, candidates,
  and stages too.
- **Individual downloads:** every media card/figure has a Download link through
  `/download/<run-id>/<relative-path>`, which serves the file with
  `Content-Disposition: attachment`. Gallery/board/result/log remain viewable via
  path-checked `/files/` links. PNG, JPG thumbnails, contact sheet, ZIP, and JSON
  use the same safe run-relative path resolver.
- **Re-roll & repaint** was restored on each completed concept in the detail page;
  it POSTs to the existing `/api/reroll` and returns to the home live control room.
- Old inline CSS/JS was removed from `studio.py`; `studio_ui.py` is now the single
  source for the homepage/detail rendering.

### Verification

- **76 unit tests pass** (2 new Studio tests: artifact collection and HTTP
  homepage/detail/attachment download).
- Ephemeral real-server smoke: homepage `200` with `<select id="style">` and
  detailed-page controls; detail page `200` included final/reference/candidates/
  stages/ideas/variants and 12 download links for the real 1600 px run; PNG
  download returned `200`, `image/png`, `Content-Disposition: attachment`, and
  exact file bytes; missing run returned a designed 404 page.
- `node --check` passed for the new homepage JavaScript and the detail-page
  re-roll script.
- Headless Chrome screenshots reviewed: homepage with style select and run cards,
  active-job control room with stage bar/console/links, detail page full height,
  and lower artifact sections (generated candidates, high-res stages, inspiration
  ideas, variants).
- No new pipeline run was needed for the UI branch; the existing completed
  1600 px quality run and prior 640 px runs were used as real data.

## Quality SDXL GGUF branch (history)

### Runtime findings

- Bionic/LM Studio indexed the two downloaded GGUFs as models, but its model API
  lists them as `type: llm`; LM Studio/Bionic has no built-in diffusion endpoint.
  The downloads are complete diffusion checkpoints, not chat models.
- Direct diffusers `StableDiffusionXLPipeline.from_single_file(...)` loading of the
  Base GGUF failed on quantized text-encoder shapes (`768` expected vs `432`).
  These all-in-one GGUFs quantize components that diffusers does not load through
  its GGUF path.
- **stable-diffusion.cpp** accepted the Base GGUF fully. Pinned runtime release
  `master-1278-f5917dd` uses `sd-cli.exe` plus the CUDA/cuBLAS DLLs and exposes
  `--hires`, `--hires-upscaler`, `--hires-width/height`,
  `--hires-denoising-strength`, and `--hires-steps`.
- The GPUStack refiner GGUF failed with SDXL UNet channel-shape errors
  (`1536` vs `768`, `768` vs `384`, etc.). Its model card says the GPUStack
  quantization is experimental and tied to their patched `llama-box` runtime.
  It is not usable with this sd.cpp build, so refiner remains an optional setting.
  The working gain comes from Base + Lanczos high-res.

### Implementation

- `scripts/setup-sdcpp.ps1` downloads the pinned CUDA runtime archive and
  `sd-cli.exe` package, verifies SHA-256, and extracts them under ignored
  `.tools/stable-diffusion.cpp/`.
- `config.py` auto-selects `imagegen_backend=sd_cpp` when both the runtime and the
  standard LM Studio Base GGUF path exist; otherwise it falls back to `diffusers`.
  For `sd_cpp`, defaults are Base steps 24, guidance 6.5, base long side 1024,
  Lanczos high-res at 0.45 denoise / 12 steps, max reference side 1600,
  sampler `dpm++2m`.
- `scripts/imagegen_worker.py` has a dedicated sd.cpp branch. Each job runs
  SDXL Base at `setup_generation_size()` (1024×768 for landscape), then a hires
  pass to a grid-aligned target (`1600×1216` for a 1600 px landscape), writes the
  final PNG, and records stage logs plus base/hires dimensions in its results.
  An optional compatible refiner can run as a separate img2img stage; if that
  stage fails, the worker keeps the successful high-res base and records the error.
- `image_generation.py` passes backend/runtime/high-res/refiner arguments to the
  worker. `inspiration_pipeline.py` and `reroll.py` compute the effective reference
  target from painting resolution:
  `max(imagegen_max_side, min(paint_max_side, hires_max_side))`.
  Thus 1600 px painting => 1600 px generated reference; a smaller 640 px painting
  still uses the 1024 px base without an unnecessary high-res pass.
- `.env.example` documents the new settings; diffusers/Turbo remains selectable.

### Verification

- **Unit tests:** **74 passed**, including 6 new tests for SDXL defaults, Base/
  high-res/refiner command construction, 1600 px target sizing, refiner-failure
  fallback, and host worker arguments.
- **Base generation:** real `sd-cli.exe` run at 1024×768, 24 steps, CFG 6.5,
  dpm++2m, seed 1595728525, on CUDA: exit 0, 25.15 s end-to-end including load,
  output `.cache/sdtest/base-1024.png`.
- **High-res tuning:** default Latent upscaler at 0.35 denoise produced a clearly
  smeared image. Lanczos at 0.45 denoise (12 steps) produced a crisp, detailed
  1600×1216 image in 40.1 s total.
- **Refiner test:** GPUStack refiner attempt exited 1 with the shape mismatch above;
  no refiner was used in the successful pipeline.
- **Real pipeline at 1600 px:** run
  `20261221-010906-a-quiet-harbor-with-sailboats-at-blue-hour` (local, untracked),
  source Art Institute, 5 board references, 1 concept, style `moody cinematic`,
  aspect landscape. Two SDXL Base Q4_K candidates at **1600×1216** completed in
  80.406 s total (about 40.1 s each). Both passed similarity; the VLM selected
  `generated_2` (seed 320143641, similarity 25/64). Hydrogen Brush painted the
  final **1600×1216** PNG in **314.094 s**; status completed. Result metadata
  records `backend=sd_cpp`, steps 24, guidance 6.5, hires settings, and
  `refiner_model=null`.
- **First live attempt:** a worker startup log accidentally referenced `args.steps`
  and exited before generation; fixed and re-verified by the 74-test suite and the
  successful run above.
- The failed preflight run folder remains untracked history under
  `runs/20261221-010828-...`; it contains no generated images.

## Studio branch (history)

### New controls and shared-board flow

- **Style:** `--style "moody cinematic"` (or free text) is sent to the VLM brief
  prompt, written to the brief JSON, and appended to the positive SDXL prompt. The
  QA prompt asks the VLM to favour candidates that express the requested style.
- **Aspect and concepts:** `--aspect auto|landscape|portrait|square` and
  `--concepts N` (0 = automatic, at most four when enough sources contribute).
  Environment equivalents are `PAINTER_STYLE`, `PAINTER_IMAGEGEN_ASPECT`, and
  `PAINTER_CONCEPT_COUNT`.
- **Shared inspiration board:** source search now only fills `sources/<source>/...`
  with candidate metadata and reference thumbnails. All thumbnails are ranked into
  one board (`inspiration_board.json` plus `inspiration_board.html`). The board is
  assigned to cross-source concept bundles (normally 1–3 references each) by
  `_plan_concept_bundles()`. Briefs, generated candidates, references, and painted
  results now live under `concepts/<concept_id>/`.
- Each concept gets its own VLM scene brief, style/aspect instructions, variation
  hint, two SDXL candidates, dHash/originality gate, VLM quality pass, generated
  reference, and Hydrogen Brush painting. Up to four concepts paint in parallel.

### Gallery and output tools

- Gallery concept cards now include the source idea thumbnails that inspired the
  concept, style, seed, complete scene prompt, generated reference, progress/frames,
  and final links. The live page also exposes output links as they become available.
- `output_tools.py` builds a labeled `contact-sheet.jpg`, a browsable
  `inspiration_board.html`, and `paintings.zip` containing finals, generated
  references, briefs, ORAs, board files, result/log, and a README.
- Both the live SSE gallery and the static final `live.html` include links to these
  outputs. The static gallery keeps the per-concept idea thumbnails and metadata.

### Interactive Studio

- `uv run painter-loop --ui` starts `studio.py` at `http://127.0.0.1:8765/`.
- The local page offers subject, source checkboxes, free-form style with examples,
  aspect, concept count, resolution, and parallel controls.
- It starts the normal pipeline as a separate process, reads its run id/gallery URL
  from the log, shows the active job's log tail, and lists completed runs/concepts.
- **Stop** kills the active pipeline process tree and the corresponding active
  `painter-loop-*` Docker containers.
- **Re-roll & repaint** starts `reroll.py` for one saved completed concept. It
  reuses the saved `brief_record` and reference thumbnails, generates new seeds,
  reruns the similarity/VLM quality gates, paints a variant under
  `concepts/<concept>/variants/vN/`, and appends the variant summary to the run's
  `result.json`. Searches and brief creation are not repeated.
- Only one Studio job runs at a time. It binds localhost; `/files/` resolves paths
  under the selected run directory and rejects traversal.

### Studio-branch verification

- `compileall` and **68 unit tests pass**. New tests cover style/aspect propagation,
  cross-source board planning, contact sheet/board/ZIP creation, Studio command
  construction/job tracking/stop, re-roll generation and repaint with mocked
  painters, gallery idea/prompt/output rendering, and variant listing.
- **Real two-source shared-board run:**
  `runs/20261221-001205-a-quiet-harbor-with-sailboats-at-blue-hour` (local,
  untracked). `--sources met,artic --style "moody cinematic" --aspect landscape
  --concepts 2 --resolution 640 --parallel 2` produced a 6-reference board from
  The Met and Art Institute. Concept 1 mixed both sources; concept 2 used Art
  Institute references when Met's queue was exhausted. Two VLM briefs produced
  4 SDXL candidates on CUDA in 29.938 s. Winners passed dHash at 35/64 and 30/64.
  Both paintings completed in parallel in 66.313 s and 67.609 s; status completed.
  The run produced a contact sheet, a 20-entry `paintings.zip`, a board HTML page,
  and a completed `live.html` with idea strips/prompts/links.
- **Real re-roll:** `concept_1_v2` regenerated two candidates (26.438 s CUDA),
  VLM-selected `generated_2`, passed similarity at 34/64, and painted a new
  640 × 480 variant in 68.359 s. The original concept_1 remained intact; the run's
  result.json and Studio `list_runs()` included the completed variant.
- **Studio HTTP/JS smoke:** the local page returned 200 with all controls, state JSON
  listed 6 sources and the completed run variants, and the embedded JavaScript
  passed `node --check`.
- Newest live run was at 640 px; no 1600 px batch was run on this branch.

## Parent inspiration-generator branch (history)

### Policy change

- `PAINTER_LICENSE_GATE` defaults to `false`. License IDs, share-alike flags, and
  attribution requirements are descriptive metadata only and no longer reject a
  candidate. `license_id="not-evaluated"` identifies the inspiration placeholder.
- Openverse queries omit the license allowlist. The Met, Art Institute, and
  Cleveland adapters no longer require public-domain/CC0 flags, and NASA is enabled
  as a sixth source. Library of Congress remains omitted because automated access
  hit a Cloudflare challenge.
- Technical filtering is retained: readable MIME type, minimum dimensions/pixels,
  aspect ratio, and rejection of logos/maps/other text-heavy material. Museum
  records retain `allow_artwork=true`.
- `PAINTER_LICENSE_GATE=true` re-enables the old provider metadata allowlist where
  it exists. Legacy `--single-source` still enforces its original license check.

### Original-image synthesis pipeline

1. Search providers return raw candidates; `inspiration_pipeline.py` filters,
   deduplicates by URL/SHA-1, keeps at most five per source, and saves only their
   thumbnails. No source original is saved as a generation/painting input. The Met
   adapter transiently fetches originals in memory to read dimensions.
2. `inspiration.create_inspiration_brief()` sends thumbnails and metadata to the
   local VLM. The prompt forbids recreating any single image and requests a new
   arrangement, setting, viewpoint, lighting, palette, mood, details, image prompt,
   and negative prompt. The validated result is saved as `sources/<source>/brief.json`.
3. Jobs passed to `scripts/imagegen_worker.py` contain only prompt, negative prompt,
   seed, size, steps, guidance, and output path. There is no image input, img2img,
   reference tensor, or source pixels in the diffusion call path.
4. The isolated `.tools/imagegen-venv` uses PyTorch 2.10 CUDA and diffusers 0.43.
   SDXL-Turbo is cached in `.cache/huggingface` (~6.9 GB). `scripts/setup-imagegen.ps1`
   installs the runtime and downloads the ungated model; `setup.ps1` invokes it.
5. On Windows, `image_generation.LMStudioLease` queries `lms ps --json`, unloads the
   loaded LLM to free VRAM, runs the worker (`device=auto`), and reloads the LLM in
   a `finally` block. Without sufficient VRAM the worker falls back to CPU.
6. Each generated PNG is compared to the source thumbnails using 64-bit dHash;
   Hamming distance <= 10 is rejected as a near-copy. The VLM quality pass sees the
   remaining generated candidates, can reject anatomy/perspective defects, text,
   signatures, logos, or poor composition, and picks the best candidate (or null).
7. The chosen generated image becomes `sources/<source>/download/reference.png`.
   Its sidecar records `origin=ai_generated_from_text_brief`,
   `source_pixels_used_by_generator=false`, and `source_pixels_used_by_painter=false`.
   The existing parallel painter/gallery path then paints and displays it.

### Live verification

- **GPU model worker:** a text-only smoke job produced an 896 × 672 PNG on CUDA in
  17.6 seconds after model load (SDXL-Turbo, 2 steps). The LLM was unloaded and
  restored successfully.
- **End-to-end inspiration run:** run
  `20261220-224829-a-weathered-lighthouse-on-a-rocky-coast-at` (local, untracked)
  searched The Met; 5 candidates were discovered, 3 passed technical filters and
  became inspiration references. The VLM wrote the brief *The Sentinel of Cobalt
  Tides*. Two 896 × 672 candidates generated on CUDA in a 26.078-second worker batch
  (pipeline load 5.6 s; 16.016 s first image; 0.688 s second image). Both passed the
  similarity gate. The VLM selected `generated_1`; its nearest-reference dHash
  distance was **29/64** against a threshold of 10. Hydrogen Brush then painted a
  **640 × 480** `final.png` in **77.109 seconds**, SHA-256
  `9bf26141ffe4e9daeb291d67c81286eb4c48d79935c5a3dcc954ce5b1a8df8fb`.
  The total run was 21:48:29Z–21:53:49Z. Afterward `lms ps --json` showed the LLM
  loaded again.
- **Not yet live-tested:** a multi-source batch with two or more simultaneous real
  paintings. Parallelism and gallery behavior are covered by mocked orchestration and
  HTTP/SSE tests; the one-source run exercised the real VLM, diffusion, quality gate,
  Docker painting, export, and LLM restore.


## Parent-branch multi-source flow (license-gated history)

### Source adapters

| Source | API / discovery | Access | License gate |
|---|---|---|---|
| Wikimedia Commons | MediaWiki API; SearXNG and Openverse Wikimedia-index fallback | No key | Existing explicit Commons extmetadata allowlist |
| Openverse | `api.openverse.org/v1/images` | No key; anonymous rate-limited | Only CC0, PDM, and CC BY with matching Creative Commons URL; CC BY requires creator |
| The Met | `/public/collection/v1.1/search` then `/objects/<id>` | No key | `isPublicDomain=true`; Open Access CC0 |
| Art Institute of Chicago | `/api/v1/artworks/search` + IIIF | No key; sends requested `AIC-User-Agent` header | `is_public_domain=true`; Open Access CC0 |
| Cleveland Museum of Art | Open Access `/api/artworks/` | No key | `share_license_status=CC0` |

NASA was not enabled: its image API returns no per-image open-license field, so
accepting it would weaken the explicit-license rule. Library of Congress returned
a Cloudflare challenge in testing. Wikimedia's Cirrus search intermittently
returned `cirrussearch-too-busy-error`; the Commons adapter falls back to SearXNG
Commons queries, then to Openverse's Wikimedia index, then reads license facts from
the official Commons API. Openverse's Wikimedia mirrors are excluded from the
Openverse pool so they do not crowd out five genuinely new references. When the
anonymous Openverse quota was exhausted during probing, its adapter failed fast
with the retry-after hint; other sources continue and the batch can still complete.

### Selection, deduplication, and parallel painting

- `providers.py` maps API records to `Candidate`, preserving provider item ID,
  reference page, image URL, thumbnail, high-resolution inspection URL, license
  evidence, and dimensions. The Met adapter reads original dimensions from the
  public image. The Art Institute adapter uses a capped 2400 px IIIF image so a
  canvas over 6000 px is not needlessly downloaded.
- `filtering.py` keeps the existing photo-suitability rules. Museum records carry
  `allow_artwork=true`, allowing painting/drawing categories from museum APIs while
  still rejecting maps, logos, text-heavy material, unclear licenses, bad MIME,
  low resolution, and extreme aspect ratios.
- `multi_pipeline.py` filters each source, then removes cross-source duplicates by
  normalized source/image URL and provider SHA-1. It takes at most five approved
  unique candidates per source and sends that source's thumbnails to
  `choose_candidate()`. The existing per-source high-resolution watermark gate
  remains active.
- Winners are downloaded into `sources/<source>/download/` and submitted to a
  `ThreadPoolExecutor`. Each worker calls the existing
  `paint_with_hydrogen()` and `finalize_png_export()` with its own run directory,
  Docker container name, log, preview state, ORA, and final PNG. Default pool size
  is four; extra winners wait.
- `gallery_viewer.py` serves one localhost page with one card per source. SSE
  updates only card state, image frames, brush marker, progress, status, and final
  links. At the end it writes a static combined `live.html`.

### Verification status

- **55 unit tests passed**, including nine provider API/mapping tests, a full
  two-source orchestration test with a thread barrier proving both painters run
  concurrently, a source-failure continuation test, and an actual gallery HTTP/SSE
  test.
- **Live provider-only smoke:** for `lighthouse`, the raw candidate counts were
  Commons 30, Openverse 30, The Met 6, Art Institute 29, Cleveland 9. After the
  provider license/suitability checks, before deduplication, Commons had 28
  approved, Openverse 28, The Met 6, Art Institute 25, and Cleveland 8. This
  preceded the final Openverse Wikimedia-mirror exclusion and the anonymous quota
  exhaustion.
- The CLI was exercised through `--help`; no live LLM selection, Docker paint, or
  multi-painting batch was run for this branch. The previous run and screenshot
  remain labeled as earlier single-source evidence.


## Hydrogen Brush findings

**Checkout:** `COVID-19godie/hydrogen-brush-public`, commit
`df505643b4f69a1bb475aa829e673706a04aea34`.

**Documented upstream painting CLI (baseline, still unchanged and runnable):**

```text
python -m examples.oil_from_blank <reference> <new-output-directory> [--push 0.28] [--elasticity 0.75] [--regions <regions.json>]
```

- `reference`: path to a Pillow-readable image; Hydrogen Brush converts it to RGB
  and thumbnails it to fit within 900 x 900.
- `out`: mandatory fresh output directory (`mkdir(exist_ok=False)`).
- `--push`: float, default `0.0`; the README example uses `0.28`.
- `--elasticity`: float, default `0.0`; the README example uses `0.75`.
- `--regions`: optional FastSAM/vision extra; not needed for the basic loop.
- Outputs: `oil.png`, `flat.png`, `reverse.png`, `pass_*.png`, `stats.json`, and
  layered `oil.ora`.
- A basic run uses **no model weights or API key**.

There is also an agent-facing `brush_cli.py` and a reviewed-region command:

```text
python -m examples.oil_techniques <reference> <reviewed-run> <new-output> [--region <name> --goal balanced|contours|texture]
```

**Art-director configuration:** none exists in the current public checkout. The
README/paper describe a JSON Art Director experiment, but the shipped Python code
has no LLM client, model endpoint, API-key variable, or art-director CLI option.
`oil_from_blank` is deterministic. The local LLM is therefore used by the added
orchestrator for **photo-idea generation and image selection**, and the unmodified
deterministic executor does the painting.

**Windows dependency note:** upstream targets macOS. `engine/mypaint_bridge.py`
hard-codes `/opt/homebrew/.../libmypaint.dylib` and `engine/_mypaint_bridge.so`;
`engine/ink_brush.py` loads `engine/_ink_brush.so`. The orchestrator runs the
checkout in a local Docker image with Debian's `libmypaint-dev` 1.6.0 and
`mypaint-brushes` 2.0.2, compatibility symlinks for the Homebrew paths, and `.so`
files compiled from the untouched upstream `_mypaint_bridge.c` and `_ink_brush.cpp`.
No tracked Hydrogen Brush file was changed (`git status` is clean).

## Search and fetch MCP

- **Search MCP:** `ihor-sokoliuk/mcp-searxng` 2.14.0 over stdio, launched locally
  from `.tools/mcp-searxng/node_modules/mcp-searxng/dist/cli.js` (Bionic's saved
  entry uses the equivalent `npx -y mcp-searxng`).
- **Search tool used:** `searxng_web_search`.
- **Search backend:** existing SearXNG at `http://localhost:8080`.
- **Fetch MCP:** Bionic's Fetch entry is `uvx mcp-server-fetch`; probed server
  `mcp-fetch` 2026.12.18, tool `fetch`. The pipeline uses this for source-page
  evidence. `mcp-searxng`'s `web_url_read` remains a fallback.
- **Bionic endpoint:** `http://localhost:1235/v1`, model
  `gemma4-12b-qat-uncensored-hauhaucs-balanced`. A direct chat-completion probe
  returned `tool_calls: []` with no attached tools, so the standalone orchestrator
  calls the MCP servers itself and uses `/v1` for inference.

## Selection method

- Idea generation is text-only. Reference selection in both samples used **VLM**
  (`selection_mode=vlm`).
- Model: `gemma4-12b-qat-uncensored-hauhaucs-balanced` at the local `/v1` endpoint.
- Six license-safe thumbnails were attached as data URLs for the sample run.
- The exact prompt is in
  [selection_system.txt](../src/painter_pipeline/prompts/selection_system.txt)
  and reproduced in [the README](../README.md) and
  [SELECTION_PROMPT.md](SELECTION_PROMPT.md).
- Text-only mode is available with `--mode text` or
  `PAINTER_SELECTION_MODE=text`; it sends metadata only.
- The returned JSON is validated against the supplied candidate ID, URL, license ID
  and name, score bounds, watermark flag, and attribution requirement. The model
  cannot expand the license allowlist.
- The exact idea prompt is in
  [idea_system.txt](../src/painter_pipeline/prompts/idea_system.txt) and
  [idea_user.txt](../src/painter_pipeline/prompts/idea_user.txt). It asks for five
  varied, concrete, photographable subjects with a plain visual `search_query`;
  the model does not generate images or claim that a license-safe photo exists.

## Sample end-to-end run

Run ID: `20261220-191656-a-lighthouse-on-a-rocky-coast-at-sunset`

Theme: `a lighthouse on a rocky coast at sunset`

MCP query used:

```text
site:commons.wikimedia.org "File:" lighthouse rocky coast sunset photograph
```

One query returned 10 Commons File pages. Seven passed the conservative license
and suitability filters; three were rejected as CC BY-SA when share-alike was
disabled. The VLM saw six thumbnails and selected on its first attempt:

| Item | Value |
|---|---|
| Candidate | `c003` |
| Title | `File:USCG Tillamook Rock Lighthouse.jpg` |
| Source page | https://commons.wikimedia.org/wiki/File:USCG_Tillamook_Rock_Lighthouse.jpg |
| Image | 2304 x 1728 JPEG, 1,007,116 bytes |
| License metadata | `pd` / `Public domain`; `Copyrighted=false`; attribution required: false |
| Artist / credit | `United States Coast Guard, photographer not specified` / U.S. Coast Guard |
| Scores | clarity 5, composition 5, contrast 4, painting feasibility 5 |
| Watermark/overlay risk | false |
| Source SHA-1 check | `66174f08dd7bf6a2b8ead3a80d54f39f5bd178af` — matched Commons |

Selection rationale (verbatim from the local model):

> This candidate is the quintessential 'lighthouse on a rocky coast' study. It
> features a clear, iconic silhouette of the Tillamook Rock Lighthouse perched on
> a dramatic rock formation. The contrast between the dark, textured rocks and
> the white, frothy waves provides excellent tonal variety, making it highly
> manageable and rewarding for an oil painting study.

The configured Fetch MCP read the source page successfully:
`mcp-fetch 2026.12.18`, tool `fetch`, 6,223 characters, with the expected license
name visible. The original image was downloaded, its SHA-1 matched Commons, and an
RGB lossless PNG reference was prepared. Hydrogen Brush then ran:

```text
python -m examples.oil_from_blank /workspace/runs/20261220-191656-a-lighthouse-on-a-rocky-coast-at-sunset/download/reference.png /workspace/runs/20261220-191656-a-lighthouse-on-a-rocky-coast-at-sunset/hydrogen --push 0.28 --elasticity 0.75
```

inside `painter-hydrogen-brush:local`. Exit code was 0. The run took 119 seconds
overall (18:16:56Z to 18:18:55Z); the paint process itself took 86.859 seconds.

### Verified sample artifacts

| Artifact | Result |
|---|---|
| [run.log](../runs/sample/run.log) | 50 structured events mirrored to the human log; contains `SELECTED` with URL, license and rationale, `FETCH_MCP_EVIDENCE`, `PAINT_OUTPUT_VERIFIED`, and `RUN_COMPLETED` |
| [result.json](../runs/sample/result.json) | `status: completed`; chosen image, license, rationale, filter counts, fetch evidence, paint details, hashes, artifact paths |
| [selection_prompt.txt](../runs/sample/selection_prompt.txt) | Exact VLM prompt; image bytes intentionally omitted |
| [selection_response_attempt1.json](../runs/sample/selection_response_attempt1.json) | Raw local-model response behind the validated choice |
| [download/reference.json](../runs/sample/download/reference.json) | Sidecar with source URL, license, attribution, rationale, preparation, and file hashes |
| [download/reference.png](../runs/sample/download/reference.png) | Lossless RGB PNG, 2304 x 1728, 5,630,346 bytes, SHA-256 `dc296633cff603d5140d21c16b958260ed31ed054daae55365e857e721793fcd` |
| [hydrogen/oil.png](../runs/sample/hydrogen/oil.png) | Painted PNG, 900 x 675, 811,597 bytes, SHA-256 `08744af51fa4b6fa6bd56ee0e6239c4cac2ff2b21dd6ed20ac3c3b704ad7794b` |
| [hydrogen/oil.ora](../runs/sample/hydrogen/oil.ora) | Layered OpenRaster output, 11,212,493 bytes |
| [hydrogen/stats.json](../runs/sample/hydrogen/stats.json) | 17 pass records; last record RGB MAE 9.3614, edge F1 0.8431 on the 0–255 RGB scale |
| [fetch_evidence.json](../runs/sample/fetch_evidence.json) | Configured Fetch MCP call record and returned page text |

The source download is also preserved as
[download/source.jpg](../runs/sample/download/source.jpg), SHA-256
`2ee9059843a6b3e2311a6ce040dd83a652ae31a19662f3536c402b4169abe9e1`.

## Previous single-source run — 1600 px, SSE viewer, stroke preview

Run ID: `20261220-211057-photo-ideas` (copied to
[runs/hd-live-sample](../runs/hd-live-sample)). The run started at 20:10:57Z and
finished at 20:18:12Z.

- **Idea generation:** the local text model returned five ideas in 22.2 seconds at
  temperature 0.8. A stdin harness saw the numbered prompt and typed `1`:
  *Stormy Lighthouse on a Jagged Cliff*. Its search query was
  `lone lighthouse stormy cliff ocean foam`.
- **Search and filtering:** the MCP query returned 10 Commons candidates. Three
  passed; seven were rejected (share-alike licenses disabled by policy and/or
  dimensions below the limits).
- **VLM selection:** the first attempt exhausted its 4,096-token reasoning budget
  and was rejected. The retry selected `c001`, `File:Loon Lighthouse Sunapee.jpg`,
  with scores clarity 5, composition 4, contrast 4, painting feasibility 5.
  License: **Public domain** (`pd`), artist **Josephbrophy**, attribution not
  required.

Model rationale:

> c001 is the best fit for the 'lone lighthouse' theme. It features a clear,
> white lighthouse as a distinct focal point with a strong silhouette. The rocky
> base and surrounding water provide excellent opportunities for exploring
> texture and tonal contrast in an oil study, while the composition remains
> uncluttered and manageable for a painter.

- **Watermark gate:** the selected image passed a dedicated 1280 px VLM inspection
  with the verdict `watermark_present=false` and evidence: "The image is a clean
  landscape shot of a lighthouse with no visible watermarks, signatures, or
  logos." During validation, a different candidate with a bright green cursive
  corner signature was missed at the 448 px selection thumbnail. The new 1280 px
  check flagged it. The unit test verifies that a flagged ID is removed from the
  next prompt and the VLM selects again from the remaining approved candidates.
- **Fetch and download:** Fetch MCP returned 6,006 characters. The original JPEG
  was 1,694,032 bytes; its SHA-1 matched Commons. The prepared RGB reference PNG
  was 1,734 × 1,966.
- **Live painting:** the localhost SSE server ran at `127.0.0.1:57675`; the test
  used `--no-browser` so it did not open one. The runner wrote 2,025 preview
  frames over 318.13 seconds: **6.37 fps average**, scaled to 635 × 720. Each
  frame carried a current stroke path when a stroke was active (three normalized
  points for planned strokes). At completion the client received the final PNG,
  `live.html` became a static completed-page snapshot, and `live.png` equaled
  `final.png`. The server closed after the final event.
- **Final export:** the instrumented runner exited 0 after 326.079 seconds and
  produced **1411 × 1600** RGB output. The canonical export is
  [final.png](../runs/hd-live-sample/final.png), 2,270,175 bytes, SHA-256
  `a3c1a3f7a9b2c4f85f00974402cc3f7786d14a84e72f441de253ade9a0a5b687`. The export
  copied the engine PNG (`method=copied_png`, `converted=false`) and recorded a
  32,319,497-byte `oil.ora` [project](../runs/hd-live-sample/hydrogen/oil.ora).
- **Artifacts:** [run.log](../runs/hd-live-sample/run.log) has 61 events;
  [result.json](../runs/hd-live-sample/result.json) is `completed`;
  [live.jpg](../runs/hd-live-sample/live.jpg) is the completed high-quality live
  image; [ideas.json](../runs/hd-live-sample/ideas.json) and
  [idea_selection.json](../runs/hd-live-sample/idea_selection.json) retain the
  generated/selected idea; the
  [watermark check](../runs/hd-live-sample/watermark_check_c001.json) and
  [inspection JPEG](../runs/hd-live-sample/watermark_checks/c001_inspection.jpg)
  are preserved. The [completed viewer screenshot](live-viewer-final.png) shows
  the final page. The instrumented runner is in
  [oil_live_runner.py](../src/painter_pipeline/oil_live_runner.py); it follows the
  same six-stage algorithm as upstream `examples/oil_from_blank.py`, which remains
  untouched and runnable.

## Earlier interactive run (historical viewer)

The previous interactive verification used the earlier 900 px stage-snapshot
viewer. It is retained for history; the current default uses the SSE/stroke
preview and 1600 px described above.

Run ID: `20261220-201245-photo-ideas` (copied to
[runs/interactive-sample](../runs/interactive-sample)).

- **Idea generation:** the local text model returned five distinct ideas in 25.7
  seconds at temperature 0.8. The complete set is in
  [ideas.json](../runs/interactive-sample/ideas.json). A real stdin harness saw the
  numbered prompt and typed `1`: *Weathered Rowboat on Still Water* (difficulty 2).
  The idea and its search query are recorded in
  [idea_selection.json](../runs/interactive-sample/idea_selection.json).
- **Automatic search and filtering:** the idea's query became
  `site:commons.wikimedia.org "File:" rustic wooden rowboat misty lake sunrise photograph`.
  It returned 10 Commons file candidates. Three passed; seven were rejected,
  primarily for CC BY-SA licenses with share-alike disabled.
- **VLM selection:** the local VLM inspected three license-safe thumbnails. Its
  first attempt spent the full 4,096-token budget on hidden reasoning and returned
  no final content. The bounded retry with twice the budget selected `c007`:
  `File:Mystic sunrise at Lake Šobec.jpg`, source
  https://commons.wikimedia.org/wiki/File:Mystic_sunrise_at_Lake_%C5%A0obec.jpg.
  License: **CC BY 4.0**, artist **Dreamy Pixel**, attribution required. Scores
  were clarity 4, composition 4, contrast 4, painting feasibility 4.

Model rationale:

> c007 perfectly captures the 'misty' and 'sunrise' aspects of the theme. The
> silhouettes of the trees provide strong vertical elements, and the reflection in
> the water creates a clear focal point. Its atmospheric quality makes it an ideal
> subject for an oil painting study, balancing manageable shapes with evocative
> lighting.

- **Fetch and download:** the configured Fetch MCP (`mcp-fetch 2026.12.18`, tool
  `fetch`) returned 6,409 characters of page evidence. The original image was
  6,013,563 bytes; its SHA-1 matched Commons. The prepared RGB reference PNG was
  7,360 × 4,912. Attribution and source details are in
  [download/reference.json](../runs/interactive-sample/download/reference.json).
- **Live painting:** the viewer started before Hydrogen Brush at 19:15:03Z. It
  wrote `live.html` with a one-second refresh and updated `live.png` whenever a
  new stage image appeared. At completion the refresh tag was removed, the page
  showed **Completed**, and `live.png` equaled `final.png`.
- **Final export:** Hydrogen Brush exited 0 after 87.4 seconds and produced a
  900 × 601 PNG. The canonical export is
  [final.png](../runs/interactive-sample/final.png), 739,944 bytes, SHA-256
  `d2c3deb8bccd3fed2fa268de8e8806317a9e3d392eab4d440b4074ba3ef1d0ad`. The export
  step copied that PNG (`source_format=PNG`, `method=copied_png`,
  `converted=false`) and also recorded the ORA project path. Unit tests separately
  cover converting a non-PNG image and extracting `mergedimage.png` when only an
  ORA exists.
- **Artifacts:** [run.log](../runs/interactive-sample/run.log) has 58 events;
  [result.json](../runs/interactive-sample/result.json) is `completed`;
  [live.html](../runs/interactive-sample/live.html) and
  [live.png](../runs/interactive-sample/live.png) remain available for inspection.
  The current completed-viewer screenshot is referenced in the latest run
  section above.
  The E2E run used `--no-browser`; the default auto-open call is covered by a
  mocked-browser unit test.

## Regression checks

- Orchestrator unit tests: **80 passed** (`uv run pytest -q`).
- Studio-branch additions: style/aspect propagation, shared-board concept bundles,
  contact sheet/board/ZIP tools, Studio run tracking/stop/reroll command launch,
  mocked reroll/repaint, gallery idea/prompt/output rendering, and variant listing.
- Quality-backend additions: SDXL GGUF defaults, Base/high-res/refiner command
  construction, 1600 px target sizing, refiner-failure fallback, and worker
  argument passing.
- Studio-polish additions: run-detail artifact aggregation (candidates, stages,
  ideas, variants), HTTP homepage/detail rendering, attachment download bytes and
  headers, missing-run 404, style select data, and re-roll button markup.
- Nocturne additions: gallery-wide artwork enumeration, `/gallery` Archive page
  (search/filter data and concept anchors), Nocturne Stage rendering, live-preview
  URL from active-job generated files, and updated main/detail HTTP assertions.
- Nocturne v2 additions: logo/SVG/PNG favicon asset routes and page tags, live
  concept data from `preview/state.json` (title, phase, percentage, seq, paint
  elapsed), and main-page assertions for embedded live markup.
- Nocturne v3 additions: `PAINTER_OIL_PAINTING` default/toggle, Concept-driven
  parallel count, generated-only pipeline final/ZIP behavior, generated-only
  re-roll without paint, friendly live gallery fields and unified live-page markup.
- Nocturne v4 additions: single generated reference per concept, direct reference
  use, no similarity gate, zero VLM candidate-chooser calls, and generated-only
  re-roll still using one new reference.
- Inspiration tests: brief-schema validation, deterministic seeds/dimensions,
  perceptual hashing, and a mocked two-source flow proving generator jobs are
  text-only and generated references reach the painters.
- Real image generator: SDXL-Turbo on RTX 5070 CUDA; one 896 × 672 candidate in
  17.6 seconds (2 steps), and a two-candidate batch in 26.078 seconds including
  5.6 seconds pipeline load. The LLM GPU lease unloaded and restored
  `gemma4-12b-qat-uncensored-hauhaucs-balanced`.
- Real quality generator: SDXL Base Q4_K GGUF on RTX 5070 CUDA via
  stable-diffusion.cpp; 1024×768 / 24 steps in 25.15 s; Lanczos high-res to
  1600×1216 at 0.45 denoise in 40.1 s; two-candidate real pipeline batch in
  80.406 s.
- Real 1600 px pipeline smoke: Art Institute source, 5 board references, one
  concept, two 1600×1216 candidates, VLM winner similarity 25/64, final
  1600×1216 painted in 314.094 s, status completed, refiner not used.
- Refiner compatibility check: GPUStack Q4_0 refiner failed sd.cpp shape
  validation; documented as optional/incompatible; Base + Lanczos path verified.
- Real inspiration run: one Met source, three inspiration references, two
  generated candidates, VLM winner distance 29/64, final 640 × 480 PNG, paint
  duration 77.109 s, status completed.
- Real shared-board/style run: two sources, six board references, two concepts
  with three references each, style `moody cinematic`, four candidates, two
  parallel 640 × 480 paintings (66.313 s and 67.609 s), completed contact sheet
  and 20-file ZIP.
- Real reroll: `concept_1_v2` generated and painted a new 640 × 480 variant
  (26.438 s generation, similarity 34/64, 68.359 s paint) and appeared in the
  Studio's run list.
- Studio HTTP/JS smoke: page `200`, state listed 6 sources and run history, and
  the embedded JS syntax passed `node --check`.
- Windows sharing regression: the preview/state writer now retries transient
  rename denials from host-side reads. Unit tests cover successful retry, exhausted
  retries, and non-retryable I/O errors.
- High-resolution run: the final default-flow sample produced 2,025 preview frames
  in 318 seconds (6.37 fps) and painted a 1411×1600 image in 326 seconds. A direct
  1600×1068 benchmark took 291.7 seconds end to end.
- Hydrogen Brush's README-recommended tests, run in the runtime container:
  `tests/test_sequences.py tests/test_oil_planners.py tests/test_oil_quality.py`
  -> **22 passed**.
- Upstream own example, `demo/monet.jpg`, run unchanged through the documented
  `examples.oil_from_blank` command inside Docker -> exit 0 in 85.8 seconds,
  producing [oil.png](../runs/upstream-demo-check/hydrogen/oil.png) (964,065 bytes,
  SHA-256 `01fddee4b7230e73555f0b2dc0b2e860d521d786e6a39b66680ad43fb19b9e81`) and
  [oil.ora](../runs/upstream-demo-check/hydrogen/oil.ora).
- `git -C hydrogen-brush-public status --short --branch` -> clean `main`.
- `git -C hydrogen-brush-public diff --stat` -> empty.

## Limitations and manual steps

- Bionic's `/v1` endpoint is raw model inference. The orchestrator runs the MCP
  clients itself. To have Bionic's agent start the loop autonomously, expose
  `uv run painter-loop` through a Bionic terminal/code tool or register a
  thin MCP wrapper. This was not added to Bionic's configuration.
- The no-subject idea picker needs one typed number. A quoted subject skips it.
  The requested subject is never silently replaced; individual sources that yield
  no valid candidate are skipped, and the run stops only if no source produces a
  painting.
- Stroke animation is sampled: compressed 720 px preview frames are emitted at a
  target 10 fps (6.37 fps average measured), not one frame per dab. The brush
  marker follows the newest planned stroke's approximate path/width. Temporary
  trial strokes can appear and then revert after an engine keep/undo check.
  `live.jpg` needs a manual reload in an external viewer; the browser page updates
  by itself through SSE without reloading the whole document.
- Preview frame and state files are replaced via temp+rename. On Windows bind
  mounts, a reader can briefly make the rename fail with `PermissionError`; the
  writer now retries for a short bounded period. This addresses a sharing race
  observed during live viewing without changing the painter or browser logic.
- Source APIs and search engines can be rate-limited or unavailable. Openverse's
  anonymous quota can stop that source until reset; Wikimedia's search can be busy
  (with fallbacks); SEarXNG engines returned CAPTCHA/degraded responses during
  testing. These failures are logged and the other sources continue.
- Source coverage is limited to APIs that provide explicit per-image licenses.
  NASA lacks per-image license metadata; Library of Congress blocked automated
  access in testing. The Met/AIC/Cleveland sources mostly return artworks (often
  old drawings or paintings) rather than contemporary stock photos. That is useful
  for painting references but gives a different character from the photo-heavy
  sources.
- The local model sometimes uses its whole completion budget for hidden reasoning
  or emits a duplicated quote before a JSON key. The orchestrator has bounded
  retries (default 3 attempts, starting at 4,096 tokens), doubles the token budget,
  and repairs only the observed duplicated-quote/trailing-comma syntax issues.
  All semantic fields are still strictly validated. The original theme-mode
  sample needed one selection attempt; both interactive samples needed two because
  the first VLM attempt exhausted its reasoning budget.
- VLM selection sees downscaled thumbnails and can miss small watermarks. The
  dedicated 1280 px watermark gate caught a green signature that the selection
  thumbnail missed, and flagged candidates are excluded before re-selection.
  This is still a model-based guard, not a guarantee. Text-only mode cannot
  visually inspect watermarks at all, though the separate watermark gate still
  runs when enabled. Keep attribution when redistributing CC-BY images. Source
  metadata and this filter are not a legal guarantee.
- Windows setup uses Docker Desktop because upstream's engine paths target macOS;
  painting is CPU-only in that container. The workspace venv may inherit a Low
  Windows integrity label; setup raises `.venv` and `.tools/python` to Medium so
  their Python process can open Docker Desktop's named pipe.

## Reproduce

```powershell
cd C:\Users\mehdi\Desktop\Painter
.\scripts\setup.ps1
uv run painter-loop "a lighthouse on a rocky coast at sunset"
# or let the local model propose numbered ideas first:
uv run painter-loop
# earlier Commons-only single-painting flow:
uv run painter-loop "a lighthouse on a rocky coast at sunset" --single-source
```

Use `uv run painter-loop --mode text` or
`uv run painter-loop "<theme>" --mode text` for text-only reference selection. The
full operator guide, environment variables, output layout, and exact prompts are
in the [README](../README.md).
