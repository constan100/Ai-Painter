# Nocturne

Nocturne is a local painting studio. You describe a scene and pick a look. A local language model writes the brief,
a local image model paints it, and the result lands in a gallery you can browse, share and download. Everything runs
on your own PC, with no cloud image service and no API keys.

```
your scene + a style
  -> a local vision-language model writes the painting brief
  -> SDXL (stable-diffusion.cpp) paints it, then a high-resolution second pass
  -> optional: Hydrogen Brush repaints it stroke by stroke in oils
  -> gallery, detail page, contact sheet and download
```

Under the name Painter Loop, the engine behind it also has a command line, a game-asset maker and a static export for
hosting. The detailed pipeline notes are in [docs/pipeline-reference.md](docs/pipeline-reference.md).

## What is in the box

| Part | What it does |
| --- | --- |
| **Nocturne Studio** | The web app: a Studio page to paint, and a Gallery of every painting. React 19 and Vite in `frontend/`, served by a Python standard-library server. |
| **Painter pipeline** | `src/painter_pipeline/`: the brief writer, image generation, optional oil painting, run logs and the HTTP API. |
| **Styles** | Ten looks with a thumbnail each (photorealistic cinematic, 3d render, flat vector illustration, anime key visual, digital concept art, watercolour and ink, isometric low poly, retro vintage print, pixel art, surreal dreamlike), plus "cartoon game item". |
| **Game-asset maker** | `painter-assets` turns a list of objects into small transparent PNGs and a packed atlas for mobile games. |
| **Public hosting** | A Cloudflare Worker puts the studio at your own domain, with a password for painting and a public gallery. |

## Requirements

- Windows with PowerShell, and an NVIDIA GPU (built and tested on an RTX 5070 with 12 GB).
- [uv](https://docs.astral.sh/uv/) for Python 3.12, and Node.js 20 or newer for the frontend.
- [LM Studio](https://lmstudio.ai/) serving an OpenAI-compatible endpoint at `http://localhost:1235/v1` with a vision
  model. The default is `gemma4-12b-qat-uncensored-hauhaucs-balanced`.
- The SDXL Base 1.0 GGUF (`sd_xl_base_1.0_0_Q4_K.gguf`), set with `PAINTER_IMAGEGEN_MODEL` if it is not at the LM Studio default path.
- Docker Desktop, only if you want the oil-painting step.

## Set up

```powershell
cd C:\Users\mehdi\Desktop\Painter
.\scripts\setup.ps1
.\scripts\setup-sdcpp.ps1
```

`setup.ps1` creates the Python environment and builds the oil-painting image. `setup-sdcpp.ps1` installs the pinned
stable-diffusion.cpp CUDA build into `.tools/`. Both can be run again safely. If PowerShell blocks the scripts, run
them with `powershell -NoProfile -ExecutionPolicy Bypass -File`.

Copy [`.env.example`](.env.example) to `.env` to change settings. The defaults already match the development PC.

## Run the studio

```powershell
uv run painter-dev
```

This starts the API on port 8765 and the Vite dev server together. Open `http://127.0.0.1:5173/ui/`. To use the
built UI without Node running, build it once and start the server alone:

```powershell
cd frontend; npm install; npm run build; cd ..
uv run painter-studio
```

Then open `http://127.0.0.1:8765/ui/`.

**Painting.** Describe a scene, open the style menu to pick a look, a composition and how many paintings (up to four),
and press the button. Progress shows three steps: explore ideas, plan the painting, generate the image. Finished
paintings appear in the Gallery. From a painting's page you can copy the prompt, download the image, re-roll it with
a new seed, or star it.

**Oil painting.** Off by default. Turn it on in the style menu to have Hydrogen Brush repaint the image in oils. It is
slower, and it needs Docker running.

**Inspiration sources.** Off by default (`PAINTER_INSPIRATION=0`), so the model writes each brief from your scene alone.
Set `PAINTER_INSPIRATION=1` to bring back the nine image-search sources, which supply references that only guide the brief.

## Command line

```powershell
uv run painter-loop "a lighthouse on a rocky cliff at dusk"
uv run painter-loop --resume-run <run-id>
```

Without a subject, the model proposes numbered ideas to choose from. Every run is written to `runs/<run-id>/` with the
briefs, images, logs and a result file.

## Game assets

```powershell
uv run painter-assets toaster "red kettle" "pumpkin" --size 256
uv run painter-assets --list game-assets\kitchen-objects.txt --variants 3 --out game-assets\kitchen
```

Each object is drawn alone in the "cartoon game item" style and cut out from its background. The tool keeps the best
of several candidates, scales it to a phone-friendly size, and writes the items, a packed `atlas.png` with an
`atlas.json` index, and a contact sheet. The first set is in `game-assets/kitchen/`, and ten hand-drawn vector objects
are in `game-assets/kitchen-hand-drawn/`.

## Put it on your domain

Nocturne can run at an address like `www.example.com/nocturne`, with your PC doing the painting.

- **The website and example paintings** are served by Cloudflare, so they stay up when your PC is off.
- **Painting** goes through a Cloudflare tunnel to your PC and needs the password. Without it, visitors can look around but not paint.
- **The gallery shown to the public** is only the paintings you starred. Everything else stays private.
- **When your PC is off**, the form shows a "Model offline" card and the header pill turns red.

Set the password in `.env`:

```
PAINTER_STUDIO_PASSWORD=choose-a-long-password
```

Deploy from your PC with `deploy\cloudflare\deploy.ps1`, or push to `main` to let the GitHub workflow deploy it. The full
steps, including the tunnel, the Cloudflare token and updating the example paintings, are in [docs/hosting.md](docs/hosting.md).

## Settings you will probably touch

| Variable | Default | What it does |
| --- | --- | --- |
| `PAINTER_LLM_BASE_URL` | `http://localhost:1235/v1` | The local model endpoint. |
| `PAINTER_IMAGEGEN_MODEL` | LM Studio SDXL path | The SDXL GGUF file. |
| `PAINTER_INSPIRATION` | off | Use image-search inspiration when writing briefs. |
| `PAINTER_STUDIO_HOST` and `PAINTER_STUDIO_PORT` | `127.0.0.1` and `8765` | Where the studio listens. |
| `PAINTER_STUDIO_PASSWORD` | none | Turns on the password gate for requests that come through a tunnel. |
| `PAINTER_STUDIO_ORIGINS` | none | Other websites allowed to call the API. |
| `PAINTER_PAINT_MAX_SIDE` | 1600 | Longest side of a generated painting. |

The complete list, with the options for sources, selection and painting, is in the
[pipeline reference](docs/pipeline-reference.md#configuration).

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest
```

One test, `test_run_imagegen_worker_passes_sd_cpp_settings`, fails on its own: it expects a high-resolution denoise of
0.45 while the configuration uses 0.40.

## Project layout

```
frontend/          React app (Studio, Gallery, painting pages) and its public images
src/painter_pipeline/
  studio.py        HTTP server and API          access.py     password gate and visitor rules
  assets.py        game-asset maker             showcase.py   static export of starred paintings
  styles.py        painting styles              cli.py        the painter-loop command
deploy/cloudflare/ Worker, wrangler config, deploy script and the exported example paintings
docs/              hosting guide and the full pipeline reference
game-assets/       generated and hand-drawn game objects
runs/              every painting run (not committed)
```

## Limits

- The studio runs one painting job at a time.
- Anyone with the password shares your GPU and your gallery. There are no separate accounts.
- Image generation briefly unloads the language model to free GPU memory, then reloads it.
- Hydrogen Brush painting runs on the CPU inside Docker and takes minutes per image.
