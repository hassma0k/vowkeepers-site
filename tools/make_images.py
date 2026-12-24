"""Convert game captures to optimised WebP + responsive sizes, og card, favicons.
Run:  python -I -X utf8 landing/tools/make_images.py
Image IDs (keys of SOURCES) are stable; swap the source path to change a picture,
then re-run this script and landing/build.py."""
import json, os, re
from PIL import Image, ImageDraw, ImageFont, ImageFilter, features

HERE = os.path.dirname(os.path.abspath(__file__))
LANDING = os.path.dirname(HERE)
ROOT = os.path.dirname(LANDING)
OUT = os.path.join(LANDING, "assets", "img")
FONTS = os.path.join(ROOT, "game", "assets", "fonts")
os.makedirs(OUT, exist_ok=True)

# id -> (source capture relative to repo root, widths)
SOURCES = {
    # 2026-12-24: game pictures show only what the free trial has (sources in marketing/launch_kit/screenshots)
    # CAP3b key art (tools/cap3_build.sh, see its last lines). Desktop: party + boss in the right 55%, the page text covers the left.
    # Arabic text sits on the right, so the Arabic desktop picture is the same plate mirrored (FLIP). Phones get their own 16:10 picture.
    "hero-keyart":    ("marketing/steam_assets/_plates/cap3_site_2880x1310.png", [960, 1200, 1440, 1920]),
    "hero-keyart-ar": ("marketing/steam_assets/_plates/cap3_site_2880x1310.png", [960, 1200, 1440, 1920]),
    "hero-phone":     ("marketing/steam_assets/_plates/cap3_phone_1560x975.png", [480, 780, 1170]),
    "feature-team": ("marketing/launch_kit/screenshots/09_party_fight_in_the_vale.png", [480, 800, 1200, 1920]),
    "feature-team-ar": ("marketing/launch_kit/screenshots/ar_02_party_fight_in_the_vale.png", [480, 800, 1200, 1920]),
    "feature-fight": ("marketing/launch_kit/screenshots/05_boss_old_mossback.png", [480, 800, 1200, 1920]),
    "feature-fight-ar": ("marketing/launch_kit/screenshots/trial/trial_boss_ar.png", [480, 800, 1200, 1920]),
    "feature-loot": ("marketing/launch_kit/screenshots/trial/trial_loot_en.png", [480, 800, 1200, 1920]),
    "feature-night": ("marketing/launch_kit/screenshots/06_town_wickhaven_evening.png", [480, 800, 1200, 1920]),
    "gallery-gate":   ("marketing/screenshots/v2/01_hero_party_gate.png", [480, 800, 1200, 1920]),
    "gallery-street": ("marketing/launch_kit/screenshots/site/site_street.png", [480, 800, 1200, 1920]),
    "gallery-square": ("marketing/launch_kit/screenshots/site/site_square.png", [480, 800, 1200, 1920]),
    "gallery-creator": ("marketing/launch_kit/screenshots/08_character_creator.png", [480, 800, 1200, 1920]),
    "feature-loot-ar": ("marketing/launch_kit/screenshots/trial/trial_loot_ar.png", [480, 800, 1200, 1920]),
    "gallery-creator-ar": ("marketing/launch_kit/screenshots/ar_04_character_creator.png", [480, 800, 1200, 1920]),
    "gallery-bridge": ("marketing/launch_kit/screenshots/02_view_mill_bridge.png", [480, 800, 1200, 1920]),
    "closing-bg":     ("marketing/steam_assets/page_background_1438x810.png", [720, 1438]),
}
CROPS = {}   # id -> (l, t, r, b) in source pixels
FLIP = {"hero-keyart-ar"}   # mirrored left-right
MAX_KB = {"hero-keyart": {1200: 150}, "hero-keyart-ar": {1200: 150}, "hero-phone": {480: 60, 780: 60, 1170: 60}}   # first-picture weight limits
OG_SOURCE = "marketing/screenshots/v2/01_hero_party_gate.png"

manifest = {}
for iid, (src, widths) in SOURCES.items():
    im = Image.open(os.path.join(ROOT, src)).convert("RGB")
    if iid in CROPS:
        im = im.crop(CROPS[iid])
    if iid in FLIP:
        im = im.transpose(Image.FLIP_LEFT_RIGHT)
    w0, h0 = im.size
    files = []
    for w in widths:
        h = round(h0 * w / w0)
        r = im.resize((w, h), Image.LANCZOS)
        name = f"{iid}-{w}.webp"
        q = 78
        r.save(os.path.join(OUT, name), "WEBP", quality=q, method=6)
        limit = MAX_KB.get(iid, {}).get(w)
        while limit and os.path.getsize(os.path.join(OUT, name)) > limit * 1024 and q > 40:
            q -= 4
            r.save(os.path.join(OUT, name), "WEBP", quality=q, method=6)
        # AVIF: this Pillow can decode but not encode AVIF (checked WEB2), so WebP only. Add a <source> in build.py img() if encoders appear.
        files.append({"file": name, "w": w, "h": h})
    manifest[iid] = {"source": src, "files": files}
    # tiny dominant colour for placeholder background
    manifest[iid]["avg"] = "#%02x%02x%02x" % im.resize((1, 1), Image.BOX).getpixel((0, 0))

def font(name, size, wght=None):
    f = ImageFont.truetype(os.path.join(FONTS, name), size)
    if wght:
        try:
            f.set_variation_by_axes([wght])
        except Exception:
            pass
    return f

# --- OG card 1200x630: WEB2 uses the CAP2 social card as it is (logo is already on it) ----------
Image.open(os.path.join(ROOT, "marketing", "steam_assets", "social_card_1200x630.png")).convert("RGB").save(
    os.path.join(OUT, "og-share.jpg"), quality=86, optimize=True, progressive=True)
manifest["og-share"] = {"file": "og-share.jpg", "w": 1200, "h": 630}

# --- favicons ---------------------------------------------------------------
def icon(size):
    s = size * 4
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0, 0, s - 1, s - 1), radius=s // 5, fill="#15171E")
    d.rounded_rectangle((s * .04, s * .04, s * .96, s * .96), radius=s // 6, outline="#E8B84B", width=max(2, s // 28))
    f = font("Cinzel-VF.ttf", int(s * .62), 700)
    d.text((s / 2, s * .53), "V", font=f, fill="#E8B84B", anchor="mm")
    return im.resize((size, size), Image.LANCZOS)

icon(180).save(os.path.join(LANDING, "assets", "apple-touch-icon.png"))
icon(32).save(os.path.join(LANDING, "assets", "favicon-32.png"))
icon(256).save(os.path.join(LANDING, "favicon.ico"), sizes=[(16, 16), (32, 32), (48, 48)])
with open(os.path.join(LANDING, "assets", "favicon.svg"), "w", encoding="utf-8") as fh:
    fh.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><rect width="64" height="64" rx="12" fill="#15171E"/>'
             '<rect x="3" y="3" width="58" height="58" rx="10" fill="none" stroke="#E8B84B" stroke-width="2.5"/>'
             '<path d="M16 16h10l6 20 6-20h10L37 49H27z" fill="#E8B84B"/></svg>')

keep = {f["file"] for v in manifest.values() if "files" in v for f in v["files"]} | {"og-share.jpg", "manifest.json", "logo-vowkeepers.png"}
for fn in os.listdir(OUT):
    if fn not in keep:
        os.remove(os.path.join(OUT, fn))
with open(os.path.join(OUT, "manifest.json"), "w", encoding="utf-8") as fh:
    json.dump(manifest, fh, indent=1)
print("raqm:", features.check("raqm"), "images:", len(os.listdir(OUT)))
