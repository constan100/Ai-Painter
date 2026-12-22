# Nocturne at www.mehdihrairi.com/nocturne

Anyone can open the site and browse example paintings. Painting needs the password, and needs your PC to be on.

```
visitor -> www.mehdihrairi.com/nocturne/*  -> Cloudflare Worker
             |- website and example paintings: served by Cloudflare itself (always available)
             '- API and full-size images: -> nocturne-origin.mehdihrairi.com -> tunnel -> your PC :8765
```

## What visitors can and cannot do

- **Without the password:** browse the Studio page and the gallery, open any painting, read its prompt, download it.
  They only ever see the paintings you marked as favourites. Everything else stays private.
- **With the password:** the full studio, exactly as on your PC: paint, re-roll, retry, stop, favourite.
- **When your PC is off:** the site and the examples still load (from Cloudflare). The Studio page says the painter is
  away and nobody can paint.
- Requests from your own PC (`http://127.0.0.1:8765`) never ask for a password.

## Choose the examples

Star paintings in your gallery (the heart button). Only starred paintings are public. Unstar one to hide it again.
After changing the starred paintings, run the deploy script (below) to update the static copy on Cloudflare. While your
PC is on, visitors see the live favourites; the static copy is what they see when it is off.

## One-time setup

1. **Password.** In `.env` in the project folder:

   ```
   PAINTER_STUDIO_PASSWORD=pick-a-long-password
   ```

   Restart `painter-dev` or `painter-studio` after changing it. Failed logins are limited to 8 per 10 minutes per visitor.

2. **Tunnel to your PC.**

   ```powershell
   winget install --id Cloudflare.cloudflared
   cloudflared tunnel login
   cloudflared tunnel create nocturne
   cloudflared tunnel route dns nocturne nocturne-origin.mehdihrairi.com
   ```

   `%USERPROFILE%\.cloudflared\config.yml`:

   ```yaml
   tunnel: nocturne
   credentials-file: C:\Users\<you>\.cloudflared\<tunnel-id>.json
   ingress:
     - hostname: nocturne-origin.mehdihrairi.com
       service: http://127.0.0.1:8765
     - service: http_status:404
   ```

   Start it with `cloudflared tunnel run nocturne` (or install it as a service: `cloudflared service install`).

3. **Deploy.** This builds the website for `/nocturne`, exports the favourite paintings, and publishes everything:

   ```powershell
   powershell -File deploy\cloudflare\deploy.ps1
   ```

   The first time, `wrangler` asks you to sign in to Cloudflare in the browser. Add `-SkipDeploy` to only build, or
   `-Max 24` to export at most 24 paintings. [`wrangler.toml`](../deploy/cloudflare/wrangler.toml) holds the routes
   (`www.mehdihrairi.com/nocturne*` and `mehdihrairi.com/nocturne*`) and the tunnel address.

## Automatic deploys from GitHub

[`.github/workflows/deploy-nocturne.yml`](../.github/workflows/deploy-nocturne.yml) builds the website and deploys it to
Cloudflare whenever you push changes to `main` under `frontend/` or `deploy/cloudflare/`. You can also run it by hand
from the repository's Actions tab ("Run workflow").

One-time setup:

1. In Cloudflare, open My Profile, API Tokens, Create Token, and use the **Edit Cloudflare Workers** template.
   Copy the token. Your account id is on the right side of the Workers and Pages overview page.
2. In the GitHub repository, open Settings, Secrets and variables, Actions, and add two repository secrets:
   `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID`.

GitHub cannot see your paintings, so the example paintings are exported on your PC and committed:

```powershell
uv run painter-export-showcase      # reads your starred paintings, writes deploy\cloudflare\showcase
git add deploy/cloudflare/showcase
git commit -m "Update example paintings"
git push
```

`deploy.ps1` also refreshes that folder, so you can still deploy straight from your PC without GitHub.

## Day to day

- Keep the PC awake with `painter-dev` and the tunnel running whenever you want people to be able to paint.
- To change which examples are shown, star or unstar paintings, then run `deploy.ps1` again.
- To export the examples without deploying: `uv run painter-export-showcase` (writes `deploy/cloudflare/showcase`).

## Good to know

- The exported examples are web-sized JPEGs (1600 px, plus 720 and 240 px for thumbnails), about 150 to 250 KB each.
- Visitors see a painting's prompt and settings, but not its working files, inspiration images or re-rolls.
- Everyone who has the password shares your GPU and your gallery. There are no separate accounts.
- The login cookie is limited to the `/nocturne` path, so it is never sent to the rest of your portfolio.
- Taking Nocturne offline for good: remove the two routes from `wrangler.toml` and run `npx wrangler deploy`.
