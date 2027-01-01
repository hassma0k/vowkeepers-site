# Vowkeepers landing page

Static site, no framework, no build tooling beyond two small Python scripts. Fonts are self-hosted (OFL), there are no CDNs and no third-party scripts. Output: `index.html` (EN) and `ar/index.html` (AR, RTL).

## Fill in config
Edit `config.json` (one file for every placeholder), then rebuild:

    python -I -X utf8 landing/build.py

The build prints any `{{PLACEHOLDER}}` still unfilled. Keys: `site_url` (absolute, e.g. https://vowkeepers.example/, used by canonical, OpenGraph and share links), `links.*` (download, Steam, Discord, Polar checkout for the game and for the Supporter Pack, email form action, press kit, privacy, terms, refunds, credits) and `text.*` (download size, activation limit, refund terms, system requirements) which fill the `{tokens}` in the copy.
Polar: create the checkout links as in docs/design/POLAR_INTEGRATION.md and paste the URLs. Email form: any provider that accepts a POST of `email`, `consent`, `lang` and returns 2xx JSON (or redirects when JS is off); the `website` field is a honeypot.

## Change copy
Edit `content/en.json` / `content/ar.json` (marketing copy) or `content/ui_en.json` / `ui_ar.json` (skip link, alt text for the screenshots, share row, privacy note). Never edit the HTML. Rebuild. The hero headline is chosen by `hero.headline_pick`.

## Change images
Image IDs live in `config.json` under `images` and in `SOURCES` in `tools/make_images.py` (hero-menu, hero-menu-ar, feature-party, feature-combat, feature-combat-ar, og-share). To swap one: change its source path in `SOURCES` (or overwrite the capture), then run

    python -I -X utf8 landing/tools/make_images.py
    python -I -X utf8 landing/build.py

This regenerates the responsive WebP sizes, the 1200x630 `assets/img/og-share.jpg` (from the menu capture plus logo text) and the favicons. Update the matching alt text in `content/ui_*.json`. `tools/make_fonts.py` re-subsets the fonts from `game/assets/fonts`.

## Local preview
    cd landing && python -I -m http.server 8765    (then open http://127.0.0.1:8765/ and /ar/)

## Deploy (do this yourself when ready)
- GitHub Pages: publish the `landing/` folder (Settings > Pages > a branch/folder, or a workflow that uploads `landing/`). Keep `site_url` equal to the final URL, including any `/repo-name/` path.
- Netlify / Cloudflare Pages: new site from the repo, build command empty, publish directory `landing`.
Only `index.html`, `ar/`, `assets/`, `favicon.ico` are needed in production; `tools/`, `content/`, `build.py`, `config.json` may stay in the repo.

## Notes
- Screenshots show the early build (the English UI appears in the EN hero, the Arabic UI in the AR hero).
- Pricing, refund and requirement figures come from the copy files; verify them before publishing (see `_meta.notes`).
- Colours and fonts follow the art bible UI tokens; the focus ring is `info/focus` #7CC4FF.

## W1 additions (landing polish)
- New sections: trailer slot (`config.json` `trailer`: set `video_mp4`/`video_webm`/captions to replace the poster; empty = "coming soon"), screenshot gallery + lightbox (`images.gallery.<lang>`, alt keys in `images.gallery_alt_keys`), sticky mobile CTA, trial-to-buy flow arrows, `sitemap.xml` + `robots.txt` (built).
- New ui keys (both `ui_*.json`): `nav_gallery, gallery_*, lightbox_*, trailer_*, flow_aria, sticky_aria`. Copy slots read: `hero.trial_line`, `trial.intro`; the FAQ renders every `qN`.
- Tokens: every copy string (not `_meta`) is expanded; `{token}` and `${token}` (the `$` stays as the currency sign). Unknown token = build fails.
- `config.json` `buy_primary` {en, ar}: "polar" or "steam" decides the gold buy button in the price card (AR starts on Steam).
- Images are WebP only (the local Pillow has no AVIF encoder).

## LAND2 additions (2026-12-13)
- Steam is the only launch store. `links.direct_buy_url` is an optional empty slot for later Steam-key sales (not rendered). A link left as `{{...}}` hides its button.
- `content/*.json`: `compare` (rows `r1..rN`; cell prefix `+:` tick, `-:` cross), FAQ `sort` field. `make_images.py` `CROPS` crops a source before resizing.

## 2026-12-24
- Game pictures come from `marketing/launch_kit/screenshots/` and show only what the free trial has. When one of those files changes, run `make_images.py`, then `build.py --release`.
- `hero.phone_note` shows on phones only (`.phone-note` in `site.css`).
- Trailer: `ui_*.json` `trailer_link` + `trailer_heading`; set `trailer.upload_date` in `config.json` to the real date.

## 0.3.0
- Before `--release`, fill `trial_sha256`, `text.trial_size` and `links.download`. See `docs/v3/website.md`.
