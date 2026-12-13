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
    # LP2 (2026-12-12): image set from docs/design/LANDING_SPEC_LP1.md section 2 (each picture used once)
    "hero-keyart":    ("marketing/steam_assets/_plates/plate_tight_3840x2160.png", [640, 960, 1440, 1920]),
    "feature-team":   ("marketing/screenshots/v2/02_party_combat.png", [480, 800, 1200, 1920]),
    "feature-team-ar": ("marketing/screenshots/v2/16_arabic_combat.png", [480, 800, 1200, 1920]),
    "feature-fight":  ("marketing/screenshots/v2/03_boss_vane_cleave.png", [480, 800, 1200, 1920]),
    "feature-fight-ar": ("marketing/screenshots/v2/15_arabic_boss_hud.png", [480, 800, 1200, 1920]),
    "feature-loot":   ("marketing/screenshots/v2/05_loot_rare_upgrade.png", [480, 800, 1200, 1920]),
    "feature-night":  ("marketing/screenshots/v2/09_wickhaven_night.png", [480, 800, 1200, 1920]),
    "feature-arabic": ("marketing/screenshots/v2/13_character_creator_ar.png", [480, 800, 1200, 1920]),
    "gallery-gate":   ("marketing/screenshots/v2/01_hero_party_gate.png", [480, 800, 1200, 1920]),
    "gallery-street": ("marketing/screenshots/v2/08_wickhaven_street.png", [480, 800, 1200, 1920]),
    "gallery-square": ("marketing/screenshots/v2/18_wickhaven_life_square.png", [480, 800, 1200, 1920]),
    "gallery-vane":   ("marketing/screenshots/v2/04_boss_vane_last_muster.png", [480, 800, 1200, 1920]),
    "gallery-creator": ("marketing/screenshots/v2/13_character_creator.png", [480, 800, 1200, 1920]),
    "gallery-torch":  ("marketing/screenshots/v2/10_dungeon_torchlight.png", [480, 800, 1200, 1920]),
    "gallery-cliff":  ("marketing/screenshots/v2/11_cliffhanger_valley.png", [480, 800, 1200, 1920]),
    # LAND2 (2026-12-13): paths + Zone 2 (crops: l, t, r, b in source pixels; see CROPS)
    "feature-paths":    ("build/shots/sp10b/choice_en_1.png", [480, 800, 1040]),
    "feature-paths-ar": ("build/shots/sp10b/choice_ar_1.png", [480, 800, 1040]),
    "feature-zone2":    ("docs/captures/da2/keeper_flow.png", [480, 800, 1200, 1920]),
    "feature-zone3":    ("docs/captures/look2/fight_calm.png", [480, 800, 1200, 1920]),
    "closing-bg":     ("marketing/steam_assets/page_background_1438x810.png", [720, 1438]),
}
CROPS = {"feature-paths": (48, 100, 1088, 980), "feature-paths-ar": (832, 68, 1872, 1012)}
OG_SOURCE = "marketing/screenshots/v2/01_hero_party_gate.png"

manifest = {}
for iid, (src, widths) in SOURCES.items():
    im = Image.open(os.path.join(ROOT, src)).convert("RGB")
    if iid in CROPS:
        im = im.crop(CROPS[iid])
    w0, h0 = im.size
    files = []
    for w in widths:
        h = round(h0 * w / w0)
        r = im.resize((w, h), Image.LANCZOS)
        name = f"{iid}-{w}.webp"
        r.save(os.path.join(OUT, name), "WEBP", quality=78, method=6)
        # AVIF: PIL here has no encoder; add <source type=image/avif> in build.py img() if files appear.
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

# --- OG card 1200x630: menu capture + dark gradient + logo text -------------
with open(os.path.join(LANDING, "content", "en.json"), encoding="utf-8") as fh:
    en = json.load(fh)
with open(os.path.join(LANDING, "config.json"), encoding="utf-8") as fh:
    _tok = json.load(fh)["text"]
def tok(t):  # expand {token} from config.json text like build.py does
    return re.sub(r"\{([a-z_0-9]+)\}", lambda m: _tok[m.group(1)], t)
base = Image.open(os.path.join(ROOT, OG_SOURCE)).convert("RGB")
# crop 1.905:1 region from the 16:9 capture (keep characters on the right)
bg = base.resize((1200, 675), Image.LANCZOS).crop((0, 22, 1200, 652)).filter(ImageFilter.GaussianBlur(14))
fg = base.resize((960, 540), Image.LANCZOS)
fg = fg.crop((60, 0, 890, 540))
blur = fg.filter(ImageFilter.GaussianBlur(24))
bg.paste(fg, (370, 90))
base = bg
grad = Image.new("RGBA", (1200, 630))
px = grad.load()
for x in range(1200):
    a = 252 if x < 480 else int(252 * max(0.0, 1 - (x - 480) / 170) ** 1.2)
    for y in range(630):
        px[x, y] = (10, 11, 15, min(245, a))
base = Image.alpha_composite(base.convert("RGBA"), grad)
d = ImageDraw.Draw(base)
logo = font("Cinzel-VF.ttf", 72, 700)
d.text((64, 190), "VOWKEEPERS", font=logo, fill="#E8B84B")
d.line((64, 282, 470, 282), fill="#E8B84B", width=3)
tag = font("Inter-VF.ttf", 32, 600)
d.text((64, 312), tok(en["hero"]["tagline"]), font=tag, fill="#F4EFE4")
sub = font("Inter-VF.ttf", 26, 500)
d.text((64, 376), tok(en["pricing"]["trial"]["name"] + "  |  " + en["pricing"]["early_access"]["name"] + " " + en["pricing"]["early_access"]["price"]), font=sub, fill="#C2BCAE")
base.convert("RGB").save(os.path.join(OUT, "og-share.jpg"), quality=86, optimize=True)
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
