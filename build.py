"""Vowkeepers landing page generator (LP2, 2026-12-12; spec docs/design/LANDING_SPEC_LP1.md).

Reads content/en.json + content/ar.json (copy), content/ui_*.json (page chrome),
config.json (phase, links, tokens, image ids) and writes index.html (EN) and ar/index.html (AR).
No third-party dependencies.

  python -I -X utf8 landing/build.py             preview build: noindex, stand-in site URL, email form shown even if not connected
  python -I -X utf8 landing/build.py --release   fails while anything the chosen phase needs is still a {{PLACEHOLDER}}

Rules the build enforces (both modes): any "{{" left in the output fails the build; a link whose URL is still a
placeholder is not rendered (hidden, never "#"); FAQ sentences with unfilled tokens are left out.
"""
import html
import json
import os
import re
import sys
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
RELEASE = "--release" in sys.argv[1:]
PREVIEW_BASE = "https://vowkeepers.example/"   # reserved TLD: stand-in only, used in preview builds (noindex)
B1, B2 = "", ""                    # bidi-isolate markers around inserted numbers (AR)
OPTIONAL_KEYS = {"a_specs", "a_limit"}         # FAQ sentences that are dropped while a token is unfilled


def load(*parts):
    with open(os.path.join(HERE, *parts), encoding="utf-8") as fh:
        return json.load(fh)


CFG = load("config.json")
Z3 = bool(CFG.get("zone3_in_launch", False))   # Zone 3 ships in the launch full game (one flag)


def apply_launch(node):
    """keys named X_launch replace X when zone3_in_launch is true, and are dropped when false."""
    if isinstance(node, dict):
        for k in [k for k in node if k.endswith("_launch")]:
            v = node.pop(k)
            if Z3:
                node[k[:-7]] = v
        for v in node.values():
            apply_launch(v)
    return node


def apply_pricing(cfg):
    """MON3: the one price file game/content/pricing.json overrides the price tokens in config.json."""
    path = os.path.join(HERE, "..", "game", "content", "pricing.json")
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as fh:
        cur = json.load(fh)["currencies"]
    usd, sar, t = cur["USD"], cur.get("SAR", {}), cfg["text"]
    t["price_ea"], t["price_v1"] = "%.2f" % usd["ea"], "%.2f" % usd["v1"]
    t["price_supporter"] = "%.2f" % usd["supporter"]
    t["price_gap"] = str(round(usd["v1"] - usd["ea"]))
    if sar:
        t["price_ea_sar"], t["price_v1_sar"] = "%.2f" % sar["ea"], "%.2f" % sar["v1"]


apply_pricing(CFG)
PHASE = CFG["phase"]
DIRECT = bool(CFG.get("direct_store", False))   # false = Steam-only sales (default)
if PHASE not in ("prelaunch", "demo", "ea"):
    sys.exit("BUILD FAILED: config.json phase must be prelaunch, demo or ea")
HERO_SIZES = "(min-width: 900px) 58vw, 100vw"
IMGS = load("assets", "img", "manifest.json")
TOKEN_RE = re.compile(r"\{([a-z_0-9]+)\}")
PROBLEMS = []       # things a --release build must not have
MISSING = set()     # owner values still unfilled (for the report)


def filled(v):
    return bool(v) and "{{" not in v


def esc(s):
    """Escape for attributes and plain text: bidi markers are dropped."""
    return html.escape(str(s).replace(B1, "").replace(B2, ""), quote=True)


def rich(s):
    """Escape for body text: bidi markers become <bdi>."""
    out = html.escape(str(s), quote=True).replace(B1, "<bdi>").replace(B2, "</bdi>")
    # keep "(16.99 دولارًا)" on one line
    return re.sub(r"\(<bdi>([\d.]+)</bdi> دولارًا\)", r'<span class="nowrap">(<bdi>\1</bdi> دولارًا)</span>', out)


ICONS = {
    "p1": '<circle cx="16" cy="9" r="3.5"/><path d="M9.5 26v-4a6.5 6.5 0 0 1 13 0v4"/><circle cx="6" cy="12" r="2.5"/><path d="M2 24v-2.5a4 4 0 0 1 5-3.8"/><circle cx="26" cy="12" r="2.5"/><path d="M30 24v-2.5a4 4 0 0 0-5-3.8"/>',
    "p2": '<path d="M16 4v14M10 13l6 6 6-6"/><path d="M5 21v4a2 2 0 0 0 2 2h18a2 2 0 0 0 2-2v-4"/>',
    "p3": '<path d="M4 4h11.5L28 16.5 16.5 28 4 15.5z"/><circle cx="9.5" cy="9.5" r="1.6"/><path d="M15 17.5l2.2-1.4v7.4"/>',
}


class Page:
    def __init__(self, lang):
        self.lang = lang
        self.root = "../" if lang == "ar" else ""
        self.tokens = dict(CFG["text"])
        self.tokens["steam_url"] = CFG["links"]["steam"]
        self.tokens["discord_url"] = CFG["links"]["discord"]
        self.c = self.expand(apply_launch(load("content", f"{lang}.json")))
        self.ui = load("content", f"ui_{lang}.json")
        self.rtl = self.c["_meta"]["dir"] == "rtl"
        self.price = CFG["text"]["price_ea"]
        self.base = CFG["site_url"] if filled(CFG["site_url"]) else PREVIEW_BASE
        self.form_ok = filled(CFG["links"]["email_form_action"])
        # the email form: shown when connected; in preview builds also shown so the page can be reviewed
        self.form_shown = (self.form_ok or not RELEASE) and not (PHASE == "ea" and not CFG.get("email_in_ea"))
        self.primary, self.secondary = self.phase_buttons()

    # ---- copy expansion ------------------------------------------------------------
    def expand(self, node, top=True, key=""):
        """Expand {token} in every copy string except _meta. Unknown token = build fails.
        In AR every inserted value is wrapped in bidi markers (rendered as <bdi>) so numbers keep their order."""
        if isinstance(node, dict):
            return {k: (v if (top and k == "_meta") else self.expand(v, False, k)) for k, v in node.items()}
        if isinstance(node, list):
            return [self.expand(v, False, key) for v in node]
        if isinstance(node, str):
            bad = []

            def sub(m):
                k = m.group(1)
                if k not in self.tokens:
                    sys.exit(f"[{self.lang}] BUILD FAILED: unknown token {{{k}}} in copy (define it in config.json text)")
                v = self.tokens[k]
                if "{{" in v:
                    bad.append(v)
                    MISSING.add(v)
                    return v
                return f"{B1}{v}{B2}" if (self.lang == "ar" and v) else v
            out = TOKEN_RE.sub(sub, node)
            if bad and key in OPTIONAL_KEYS:
                return ""
            return out
        return node

    def link(self, key):
        v = CFG["links"][key]
        if not filled(v):
            MISSING.add(v)
            return None
        return v

    def abs_url(self, path):
        return self.base.rstrip("/") + "/" + path.lstrip("/")

    # ---- phase logic (B1) ------------------------------------------------------------
    def phase_buttons(self):
        cta = self.c["cta"]
        steam, dl = self.link("steam"), self.link("download")
        notify = {"label": cta["notify"], "href": "#notify", "kind": "notify"} if self.form_shown else None
        wish = {"label": cta["wishlist"], "href": steam, "kind": "steam", "ext": True} if steam else None
        if PHASE == "prelaunch":
            if wish:
                return wish, notify
            if notify:
                return notify, None
            PROBLEMS.append("phase prelaunch needs links.steam or links.email_form_action (no primary button possible)")
            return None, None
        if DIRECT and not dl:
            PROBLEMS.append(f"phase {PHASE} needs links.download (primary button)")
            return None, wish
        if not DIRECT:  # Steam-only: demo and buy both live on the Steam page
            if not steam:
                PROBLEMS.append(f"phase {PHASE} needs links.steam (primary button)")
                return None, None
            demo = {"label": cta["demo_steam"], "href": steam, "kind": "steam", "ext": True}
            if PHASE == "demo":
                return demo, None
            return {"label": cta["buy_steam"], "href": steam, "kind": "steam", "ext": True}, demo
        primary = {"label": cta["download"], "href": dl, "kind": "download", "ext": True}
        if PHASE == "demo":
            return primary, wish
        return primary, {"label": cta["buy"], "href": "#pricing", "kind": "buy"}

    def btn(self, b, cls, extra=""):
        if not b:
            return ""
        rel = ' rel="noopener"' if b.get("ext") else ""
        chev = '<span class="chev" aria-hidden="true"></span>' if "btn-large" in cls else ""
        return f'<a class="btn {cls}" href="{esc(b["href"])}"{rel} data-cta="{b["kind"]}"{extra}>{rich(b["label"])}{chev}</a>'

    def price_line(self):
        key = "price_line_prelaunch" if PHASE == "prelaunch" else "price_line"
        txt = rich(self.c["hero"][key])
        sar = CFG["text"].get("price_ea_sar", "")
        needle = (re.escape(f"<bdi>{sar}</bdi> ريال على ستيم") if (self.rtl and sar) else
                  re.escape(f"<bdi>{self.price}</bdi> دولارًا") if self.rtl else re.escape(f"${self.price}"))
        return re.sub(needle, lambda m: f'<strong class="price-inline">{m.group(0)}</strong>', txt, count=1)

    def img(self, iid, alt, sizes, eager=False, cls=""):
        m = IMGS[iid]
        files = m["files"]
        srcset = ", ".join(f"{self.root}assets/img/{f['file']} {f['w']}w" for f in files)
        mids = [f for f in files if f["w"] <= 1200] or files
        mid = mids[len(mids) // 2]
        attrs = 'fetchpriority="high"' if eager else 'loading="lazy" decoding="async"'
        return (f'<img class="{cls}" src="{self.root}assets/img/{mid["file"]}" srcset="{srcset}" sizes="{sizes}" '
                f'width="{mid["w"]}" height="{mid["h"]}" alt="{esc(alt)}" {attrs} style="background:{m["avg"]}">')

    # ---- sections --------------------------------------------------------------------
    def head(self):
        c, ui = self.c, self.ui
        page_path = "ar/" if self.lang == "ar" else ""
        og_img = self.abs_url(f"assets/img/{CFG['images']['og']}.jpg")
        pre = "\n".join(
            f'<link rel="preload" href="{self.root}assets/fonts/{f}.woff2" as="font" type="font/woff2" crossorigin>'
            for f in (["cinzel", "inter"] if self.lang == "en" else ["notokufiarabic"]))
        hero_id = CFG["images"]["hero"][self.lang]
        hero_srcset = ", ".join(f"{self.root}assets/img/{f['file']} {f['w']}w" for f in IMGS[hero_id]["files"])
        pre += (f'\n<link rel="preload" as="image" type="image/webp" imagesrcset="{hero_srcset}" '
                f'imagesizes="{HERO_SIZES}" fetchpriority="high">')
        ld = {
            "@context": "https://schema.org", "@type": "VideoGame", "name": "Vowkeepers",
            "url": self.abs_url(page_path), "image": og_img,
            "description": esc_plain(c["seo"]["description"]), "inLanguage": self.lang,
            "operatingSystem": "Windows 10, Windows 11", "applicationCategory": "Game",
            "genre": ["Action RPG"], "playMode": "SinglePlayer", "gamePlatform": "PC",
            "availableLanguage": ["en", "ar"],
        }
        ld["offers"] = {"@type": "Offer", "price": self.price, "priceCurrency": "USD",
                        "availability": "https://schema.org/InStock" if PHASE == "ea" else "https://schema.org/PreOrder",
                        "url": self.abs_url(page_path)}
        tv = CFG["trailer"]["video_mp4"]
        if tv:
            vurl = tv if tv.startswith("http") else self.abs_url(tv)
            ld["trailer"] = {"@type": "VideoObject", "name": esc_plain(c["seo"]["title"]), "description": esc_plain(c["seo"]["description"]),
                             "thumbnailUrl": og_img, "contentUrl": vurl, "uploadDate": CFG["trailer"].get("upload_date", "2026-01-01")}
        ld_json = json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")
        noindex = "" if filled(CFG["site_url"]) else '<meta name="robots" content="noindex, nofollow">\n'
        return f"""<!doctype html>
<html lang="{self.lang}" dir="{c['_meta']['dir']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(c['seo']['title'])}</title>
<meta name="description" content="{esc(c['seo']['description'])}">
{noindex}<meta name="theme-color" content="#0A0B0F">
<meta name="color-scheme" content="dark">
<link rel="canonical" href="{esc(self.abs_url(page_path))}">
<link rel="alternate" hreflang="en" href="{esc(self.abs_url(''))}">
<link rel="alternate" hreflang="ar" href="{esc(self.abs_url('ar/'))}">
<link rel="alternate" hreflang="x-default" href="{esc(self.abs_url(''))}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Vowkeepers">
<meta property="og:title" content="{esc(c['og']['title'])}">
<meta property="og:description" content="{esc(c['og']['description'])}">
<meta property="og:url" content="{esc(self.abs_url(page_path))}">
<meta property="og:image" content="{esc(og_img)}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="{esc(ui['og_image_alt'])}">
<meta property="og:locale" content="{'ar_AR' if self.rtl else 'en_US'}">
<meta property="og:locale:alternate" content="{'en_US' if self.rtl else 'ar_AR'}">
<meta name="twitter:card" content="{esc(c['og']['twitter_card'])}">
<meta name="twitter:title" content="{esc(c['og']['title'])}">
<meta name="twitter:description" content="{esc(c['og']['description'])}">
<meta name="twitter:image" content="{esc(og_img)}">
<meta name="twitter:image:alt" content="{esc(ui['og_image_alt'])}">
<link rel="icon" href="{self.root}assets/favicon.svg" type="image/svg+xml">
<link rel="icon" href="{self.root}favicon.ico" sizes="48x48">
<link rel="apple-touch-icon" href="{self.root}assets/apple-touch-icon.png">
{pre}
<link rel="stylesheet" href="{self.root}assets/site.css">
<script type="application/ld+json">{ld_json}</script>
</head>
"""

    def header(self):
        c, ui = self.c, self.ui
        n = c["nav"]
        other_href = "../" if self.lang == "ar" else "ar/"
        other_lang = "en" if self.lang == "ar" else "ar"
        return f"""<body>
<a class="skip" href="#main">{esc(ui['skip'])}</a>
<header class="site-header">
  <div class="wrap bar">
    <a class="brand" href="#top" aria-label="{esc(ui['brand'])}">{esc(ui['brand'])}</a>
    <nav class="nav" aria-label="{esc(ui['nav_aria'])}">
      <a href="#features">{esc(n['features'])}</a>
      <a href="#gallery">{esc(ui['nav_gallery'])}</a>
      <a href="#trial">{esc(n['trial'])}</a>
      <a href="#pricing">{esc(n['pricing'])}</a>
      <a href="#faq">{esc(n['faq'])}</a>
    </nav>
    <div class="bar-end">
      {self.btn(self.primary, 'btn-small btn-primary bar-cta')}
      <a class="lang" data-lang-switch href="{other_href}" hreflang="{other_lang}" lang="{other_lang}" aria-label="{esc(ui['lang_switch_aria'])}">{esc(n['language'])}</a>
    </div>
  </div>
</header>
"""

    def trailer_on(self):
        return bool(CFG["trailer"]["video_mp4"])

    def hero(self):
        c, ui = self.c, self.ui
        h = c["hero"]
        headline = h["headline_options"][h["headline_pick"]]
        iid = CFG["images"]["hero"][self.lang]
        trust = h["trust_line_prelaunch"] if PHASE == "prelaunch" else h["trust_line"]
        tl = f'<p class="trailer-link"><a href="#trailer">{esc(ui["trailer_link"])}</a></p>' if self.trailer_on() else ""
        sec = self.btn(self.secondary, "btn-ghost")
        return f"""<main id="main">
<section class="hero" id="top" aria-labelledby="h1">
  <div class="wrap hero-grid">
    <figure class="hero-media">{self.img(iid, ui['alts'][iid], HERO_SIZES, eager=True)}</figure>
    <div class="hero-copy">
      <p class="eyebrow">{rich(h['eyebrow'])}</p>
      <h1 id="h1">{rich(headline)}</h1>
      <p class="lede">{rich(h['subline'])}</p>
      <div class="cta-row">{self.btn(self.primary, 'btn-primary btn-large')}</div>
      <p class="price-line">{self.price_line()}</p>
      <p class="trust-line">{rich(trust)}</p>
      {('<div class="cta-row cta-secondary">' + sec + '</div>') if sec else ''}
      {tl}
    </div>
  </div>
</section>
<section class="proof" aria-label="{esc(c['nav']['features'])}">
  <ul class="wrap proof-list">
{chr(10).join(self.proof_item(i) for i in ('p1', 'p2', 'p3'))}
  </ul>
</section>
"""

    def proof_item(self, k):
        p = self.c["proof"][k]
        svg = f'<svg viewBox="0 0 32 32" width="32" height="32" fill="none" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">{ICONS[k]}</svg>'
        return f'    <li>{svg}<div><strong>{rich(p["title"])}</strong><span>{rich(p["line"])}</span></div></li>'

    def kicker(self, key):
        return f'<p class="kicker">{esc(self.ui[key])}</p>'

    def trailer(self):
        if not self.trailer_on():
            return ""
        ui, T = self.ui, CFG["trailer"]
        pid = T["poster"][self.lang]
        mp4 = T["video_mp4"]
        webm = f'<source src="{esc(T["video_webm"])}" type="video/webm">' if T["video_webm"] else ""
        cap = T.get(f"captions_{self.lang}", "")
        track = f'<track kind="captions" src="{esc(cap)}" srclang="{self.lang}" label="{esc(self.lang.upper())}" default>' if cap else ""
        pimg = f'{self.root}assets/img/{IMGS[pid]["files"][-2]["file"]}'
        return f"""<section class="section trailer" id="trailer" aria-labelledby="h-trailer"><div class="wrap narrow center">
<h2 id="h-trailer">{esc(ui['trailer_heading'])}</h2>
<div class="trailer-frame"><video controls preload="none" playsinline poster="{pimg}" width="1280" height="720">{webm}<source src="{esc(mp4)}" type="video/mp4">{track}</video></div>
</div></section>
"""

    def features(self):
        c, ui = self.c, self.ui
        f = c["features"]
        out = [f'<section class="section" id="features" aria-labelledby="h-features"><div class="wrap">'
               f'{self.kicker("kicker_features")}<h2 id="h-features">{rich(f["heading"])}</h2>']
        for i in range(1, 9 if Z3 else 8):
            b = f[f"block_{i}"]
            iid = CFG["images"][f"feature_{i}"][self.lang]
            items = [b[k] for k in sorted(b) if k.startswith("list_")]
            lst = ('<ul class="paths-list">' + "".join(f"<li>{rich(x)}</li>" for x in items) + "</ul>") if items else ""
            out.append(f"""<article class="feature-row">
  <figure class="feature-media{' tall' if i == 6 else ''}">{self.img(iid, ui['alts'][iid], '(min-width: 900px) 46vw, 100vw')}</figure>
  <div class="feature-text"><h3>{rich(b['title'])}</h3><p>{rich(b['body'])}</p>{lst}</div>
</article>""")
        m, cm = f["more"], f.get("coming", {})
        cards = "".join(f'<li class="card"><h3>{rich(m[k]["title"])}</h3><p>{rich(m[k]["body"])}</p></li>' for k in ("card_1", "card_2", "card_3"))
        soon = "".join(f"<li>{rich(cm[k])}</li>" for k in ("c1", "c2", "c3")) if cm else ""
        coming = (f'<div class="coming"><h3>{rich(cm["heading"])}</h3><ul class="checks soon">{soon}</ul><p class="small-note">{rich(cm["note"])}</p></div>') if not Z3 else ""
        out.append(f'''<div class="more"><h3 class="more-h">{rich(m["heading"])}</h3><ul class="cards">{cards}</ul>
{coming}</div>''')
        out.append("</div></section>")
        return "\n".join(out)

    def cell(self, v, cm):
        mark = ""
        if v[:2] in ("+:", "-:"):
            yes = v[0] == "+"
            mark = (f'<span class="mk {"yes" if yes else "no"}" aria-hidden="true">{"✓" if yes else "✕"}</span>'
                    f'<span class="sr">{esc(cm["yes_word"] if yes else cm["no_word"])}: </span>')
            v = v[2:]
        return f"{mark}{rich(v)}"

    def compare(self):
        cm = self.c["compare"]
        rows = "".join(
            f'<tr><th scope="row">{rich(cm[k]["label"])}</th>'
            f'<td data-label="{esc(cm["col_trial"])}">{self.cell(cm[k]["trial"], cm)}</td>'
            f'<td data-label="{esc(cm["col_full"])}">{self.cell(cm[k]["full"], cm)}</td></tr>'
            for k in sorted((k for k in cm if re.fullmatch(r"r\d+", k)), key=lambda k: int(k[1:])))
        return f"""<section class="section" id="compare" aria-labelledby="h-compare"><div class="wrap">
{self.kicker('kicker_compare')}<h2 id="h-compare">{rich(cm['heading'])}</h2>
<p class="section-intro">{rich(cm['intro'])}</p>
<div class="table-wrap"><table class="compare" aria-label="{esc(cm['aria'])}">
<thead><tr><th scope="col">{rich(cm['col_feature'])}</th><th scope="col">{rich(cm['col_trial'])}</th><th scope="col" class="col-full">{rich(cm['col_full'])}</th></tr></thead>
<tbody>{rows}</tbody></table></div>
<p class="note">{rich(cm['foot'])}</p>
<div class="cta-row">{self.btn(self.primary, 'btn-primary btn-large')}</div>
</div></section>"""

    def gallery(self):
        ui = self.ui
        ids = CFG["images"]["gallery"][self.lang]
        total = len(ids)
        lis = []
        for n, iid in enumerate(ids, 1):
            full = IMGS[iid]["files"][-1]
            alt = ui["alts"][iid]
            thumb = self.img(iid, alt, "(min-width: 1200px) 360px, (min-width: 600px) 50vw, 86vw")
            lbl = ui["gallery_open"].replace("{n}", str(n)).replace("{total}", str(total))
            lis.append(f'<li><a class="shot" href="{self.root}assets/img/{full["file"]}" data-w="{full["w"]}" data-h="{full["h"]}" '
                       f'data-alt="{esc(alt)}" aria-label="{esc(lbl)}">{thumb}</a></li>')
        return f"""<section class="section alt" id="gallery" aria-labelledby="h-gallery"><div class="wrap">
{self.kicker('kicker_gallery')}<h2 id="h-gallery">{esc(ui['gallery_heading'])}</h2>
<p class="section-intro"><span class="hint-tap">{esc(ui['gallery_intro'])}</span><span class="hint-swipe">{esc(ui['gallery_swipe'])}</span></p>
<ul class="gallery">{''.join(lis)}</ul>
<p class="small-note">{esc(ui['build_note'])}</p>
</div></section>
<dialog class="lightbox" id="lightbox" aria-label="{esc(ui['lightbox_label'])}" data-count="{esc(ui['lightbox_count'])}">
  <div class="lb-bar"><span class="lb-count" aria-live="polite"></span>
    <button type="button" class="btn btn-small" data-lb="close">{esc(ui['lightbox_close'])}</button></div>
  <div class="lb-stage">
    <button type="button" class="lb-nav lb-prev" data-lb="prev" aria-label="{esc(ui['lightbox_prev'])}"><span class="chev" aria-hidden="true"></span></button>
    <figure><img alt="" width="16" height="9" src="data:image/gif;base64,R0lGODlhAQABAAAAACwAAAAAAQABAAA="><figcaption></figcaption></figure>
    <button type="button" class="lb-nav lb-next" data-lb="next" aria-label="{esc(ui['lightbox_next'])}"><span class="chev" aria-hidden="true"></span></button>
  </div>
</dialog>"""

    def sticky(self):
        if not self.primary:
            return ""
        return (f'<div class="sticky-cta" role="region" aria-label="{esc(self.ui["sticky_aria"])}">'
                f'{self.btn(self.primary, "btn-primary")}</div>')

    def trial(self):
        t = self.c["trial"]
        steps = "\n".join(
            f'<li class="step"><span class="step-n" aria-hidden="true"></span><div><h3>{rich(t[f"step_{i}"]["title"])}</h3>'
            f'<p>{rich(t[f"step_{i}"]["body"])}</p></div></li>' for i in (1, 2, 3))
        return f"""<section class="section alt" id="trial" aria-labelledby="h-trial"><div class="wrap">
{self.kicker('kicker_trial')}<h2 id="h-trial">{rich(t['heading'])}</h2>
<ol class="steps" aria-label="{esc(self.ui['flow_aria'])}">
{steps}
</ol>
<p class="note">{rich(t['note'])}</p>
<div class="cta-row center">{self.btn(self.primary, 'btn-primary btn-large')}</div>
</div></section>"""

    def pricing(self):
        p = self.c["pricing"]
        tr, ea, sp = p["trial"], p["early_access"], p["supporter"]
        # trial card button
        if PHASE == "prelaunch":
            trial_btn = self.btn({"label": self.c["cta"]["notify"], "href": "#notify", "kind": "notify"}, "btn-ghost btn-block") if self.form_shown else ""
        elif not DIRECT:
            trial_btn = self.btn({"label": self.c["cta"]["demo_steam"], "href": self.link("steam"), "kind": "steam", "ext": True}, "btn-ghost btn-block") if self.link("steam") else ""
        else:
            trial_btn = self.btn({"label": self.c["cta"]["download"], "href": self.link("download"), "kind": "download", "ext": True}, "btn-ghost btn-block") if self.link("download") else ""
        # full game card buttons
        steam, polar = self.link("steam"), self.link("polar_checkout")
        if PHASE == "ea":
            sb = {"label": ea["cta_steam"], "href": steam, "kind": "steam", "ext": True} if steam else None
            pb = {"label": ea["cta"], "href": polar, "kind": "buy", "ext": True} if (polar and DIRECT) else None
            first_steam = not DIRECT or CFG.get("buy_primary", {}).get(self.lang, "polar") == "steam"
            order = [sb, pb] if first_steam else [pb, sb]
            order = [b for b in order if b]
            full_btns = "".join(self.btn(b, "btn-primary btn-block" if i == 0 else "btn-ghost btn-block") for i, b in enumerate(order))
            if not order:
                PROBLEMS.append("phase ea needs links.steam or links.polar_checkout for the Full game card")
        else:
            wish = {"label": self.c["cta"]["wishlist"], "href": steam, "kind": "steam", "ext": True} if steam else None
            full_btns = self.btn(wish, "btn-primary btn-block")
        full_lines = "".join(f"<li>{rich(ea[k])}</li>" for k in ("line_1", "line_2", "line_3", "line_4"))
        if PHASE == "ea" and CFG.get("launch_offer_on"):
            full_lines += f'<li>{rich(ea["launch_line"])}</li>'
        explain = p["ea_explain"] if PHASE == "ea" else ""
        soon = f'<p class="small-note soon-line">{rich(ea["soon_line"])}</p>' if PHASE != "ea" else ""
        trial_lines = "".join(f"<li>{rich(tr[k])}</li>" for k in ("line_1", "line_2", "line_3", "line_4"))
        supporter = ""
        if PHASE == "ea":
            spb = self.link("polar_supporter_checkout") if DIRECT else self.link("steam")
            spbtn = self.btn({"label": sp["cta"], "href": spb, "kind": "buy-supporter", "ext": True}, "btn-ghost btn-small") if spb else ""
            supporter = f"""<div class="supporter"><div><h3>{rich(sp['name'])}</h3><p>{rich(sp['line_1'])} {rich(sp['line_2'])}</p></div>
  <div class="supporter-buy"><span class="sp-price">{rich(sp['price'])}</span>{spbtn}</div></div>"""
        # notes (V15)
        refund = rich(p["refund_line"] if DIRECT else p["refund_line_steam"])
        word = html.escape(p["refund_word"])
        refund = refund.replace(word, f'<a href="#faq-q4">{word}</a>', 1)
        note2 = p["same_price"] if CFG.get("direct_store_currency") == "local" else p["usd_note"]
        note2_li = f"<li>{rich(note2)}</li>" if DIRECT else ""
        notes = f'<ul class="price-notes"><li>{refund}</li>{note2_li}<li>{rich(p["tax_note"])}</li></ul>'
        grid_cls = "price-grid is-ea" if PHASE == "ea" else "price-grid"
        return f"""<section class="section" id="pricing" aria-labelledby="h-pricing"><div class="wrap">
{self.kicker('kicker_price')}<h2 id="h-pricing">{rich(p['heading'])}</h2>
<div class="{grid_cls}">
  <article class="plan" aria-labelledby="pl-trial">
    <h3 id="pl-trial">{rich(tr['name'])}</h3>
    <p class="price">{rich(tr['price'])}</p>
    <ul class="checks">{trial_lines}</ul>
    {trial_btn}
  </article>
  <article class="plan plan-featured" aria-labelledby="pl-ea">
    <h3 id="pl-ea">{rich(ea['name'])}</h3>
    <p class="price">{rich(ea['price'])}</p>{('<p class="price-sub">' + rich(ea['price_sub']) + '</p>') if ea.get('price_sub') else ''}
    <ul class="checks">{full_lines}</ul>
    {('<p class="small-note">' + rich(explain) + '</p>') if explain else ''}{soon}
    {full_btns}
  </article>
</div>
{supporter}
{notes}
</div></section>"""

    def faq(self):
        q = self.c["faq"]
        items = []
        keys = sorted((k for k in q if re.fullmatch(r"q\d+", k)), key=lambda k: q[k].get("sort", int(k[1:])))
        for k in keys:
            i = int(k[1:])
            it = q[k]
            if it.get("direct_only") and not DIRECT:
                continue
            if not DIRECT and it.get("a_steam"):
                it = dict(it, a=it["a_steam"])
            parts = [it["a"]] + [it[x] for x in ("a_specs", "a_limit", "a_end") if it.get(x)]
            if DIRECT and k == "q6":  # keep the sentence order: answer, activation limit, closing line
                parts = [it["a"]] + ([it["a_limit"]] if it.get("a_limit") else []) + [it["a_end"]]
            body = " ".join(parts)
            items.append(f'<details class="qa" id="faq-q{i}"><summary>{rich(it["q"])}</summary><div class="qa-a"><p>{rich(body)}</p></div></details>')
        return f"""<section class="section alt" id="faq" aria-labelledby="h-faq"><div class="wrap narrow">
<h2 id="h-faq">{rich(q['heading'])}</h2>
{chr(10).join(items)}
</div></section>"""

    def closing(self):
        c, ui = self.c, self.ui
        e = c["email"]
        form = ""
        if self.form_shown:
            action = CFG["links"]["email_form_action"]
            act_attr = f' action="{esc(action)}"' if self.form_ok else ' data-unconfigured="1"'
            priv = self.link("privacy")
            priv_html = f' <a href="{esc(priv)}">{esc(ui["email_privacy_link"])}</a>' if priv else ""
            h_, b_ = e[f"heading_{PHASE}"], e[f"body_{PHASE}"]
            form = f"""<div class="notify" id="notify">
<h3>{rich(h_)}</h3>
<p class="notify-body">{rich(b_)}</p>
<form class="signup" method="post"{act_attr} data-success="{esc(e['success'])}" data-error="{esc(e['error'])}" data-sending="{esc(ui['sending'])}" data-preview="{esc(ui['preview_msg'])}">
  <label for="em">{esc(ui['email_label'])}</label>
  <div class="signup-row">
    <input id="em" name="email" type="email" inputmode="email" autocomplete="email" required placeholder="{esc(e['placeholder'])}" dir="ltr">
    <button class="btn btn-primary" type="submit">{esc(e['button'])}</button>
  </div>
  <label class="check"><input type="checkbox" name="consent" value="yes" required><span>{esc(e['consent'])}</span></label>
  <input type="hidden" name="lang" value="{self.lang}">
  <div class="hp" aria-hidden="true"><input type="text" name="website" tabindex="-1" autocomplete="off"></div>
  <p class="status" role="status" aria-live="polite"></p>
  <p class="small-note">{esc(ui['email_privacy'])}{priv_html}</p>
</form>
</div>"""
        page_url = self.abs_url("ar/" if self.lang == "ar" else "")
        txt, u = quote(ui["share_text"]), quote(page_url, safe="")
        disc = self.link("discord")
        disc_html = f'<a class="btn btn-small btn-ghost" href="{esc(disc)}" rel="noopener" data-cta="discord">{esc(c["footer"]["discord"])}</a>' if disc else ""
        bg = CFG["images"]["closing"]
        bgf = IMGS[bg]["files"]
        bg_src = ", ".join(f"url({self.root}assets/img/{f['file']}) {f['w']}w" for f in bgf)
        return f"""<section class="closing" id="closing" aria-labelledby="h-closing">
<div class="closing-bg" aria-hidden="true" style="background-image:url({self.root}assets/img/{bgf[-1]['file']})"></div>
<div class="wrap narrow center closing-in">
<h2 id="h-closing">{rich(c['footer']['tagline'])}</h2>
<p class="price-line">{self.price_line()}</p>
<div class="cta-row center">{self.btn(self.primary, 'btn-primary btn-large')}</div>
{form}
<div class="share-wrap"><div class="share-row" role="group" aria-label="{esc(ui['share_aria'])}" data-text="{esc(ui['share_text'])}" data-copied="{esc(ui['share_copied'])}">
  <button type="button" class="btn btn-small btn-ghost" data-share="native" hidden>{esc(ui['share_native'])}</button>
  <a class="btn btn-small btn-ghost" data-share="whatsapp" rel="noopener" href="https://wa.me/?text={txt}%20{u}">{esc(ui['share_whatsapp'])}</a>
  <a class="btn btn-small btn-ghost" data-share="x" rel="noopener" href="https://twitter.com/intent/tweet?text={txt}&amp;url={u}">{esc(ui['share_x'])}</a>
  <button type="button" class="btn btn-small btn-ghost" data-share="copy" hidden>{esc(ui['share_copy'])}</button>
  {disc_html}
</div>
<p class="status" role="status" aria-live="polite"></p></div>
<p class="trust-line">{rich(c['closing']['trust'])}</p>
</div></section>
</main>"""

    def footer(self):
        f, ui = self.c["footer"], self.ui
        links = [("steam", f["steam"]), ("discord", f["discord"]), ("press_kit", f["press"]),
                 ("privacy", f["privacy"]), ("terms", f["terms"]), ("refunds", f["refunds"]),
                 ("credits", f["credits"])]
        lis = ""
        for k, lbl in links:
            u = self.link(k)
            if u:
                lis += f'<li><a href="{esc(u)}">{esc(lbl)}</a></li>'
        return f"""
<footer class="site-footer">
  <div class="wrap">
    <p class="foot-brand">{esc(ui['brand'])}</p>
    <p>{rich(f['tagline'])}</p>
    <nav aria-label="{esc(ui['footer_nav_aria'])}"><ul class="foot-links">{lis}<li><a href="#{esc(ui['faq_q9_anchor'])}" data-open="{esc(ui['faq_q9_anchor'])}">{esc(ui['ai_link'])}</a></li></ul></nav>
    <p class="small">{rich(f['ai_note'])}</p>
    <p class="small">{rich(f['studio_line'])} {rich(f['copyright'])}</p>
  </div>
</footer>
{self.sticky()}
<script src="{self.root}assets/site.js" defer></script>
</body>
</html>
"""

    def build(self):
        return (self.head() + self.header() + self.hero() + self.trailer() + self.features() + self.gallery()
                + self.trial() + self.compare() + self.pricing() + self.faq() + self.closing() + self.footer())


def esc_plain(s):
    return str(s).replace(B1, "").replace(B2, "")


def write_sitemap():
    raw = CFG["site_url"]
    b = (raw if filled(raw) else PREVIEW_BASE).rstrip("/") + "/"
    urls = [("", "en"), ("ar/", "ar")]
    rows = []
    for path, _ in urls:
        alts = "".join(f'<xhtml:link rel="alternate" hreflang="{l}" href="{html.escape(b + p)}"/>' for p, l in urls)
        alts += f'<xhtml:link rel="alternate" hreflang="x-default" href="{html.escape(b)}"/>'
        rows.append(f"<url><loc>{html.escape(b + path)}</loc>{alts}</url>")
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
           'xmlns:xhtml="http://www.w3.org/1999/xhtml">\n' + "\n".join(rows) + "\n</urlset>\n")
    with open(os.path.join(HERE, "sitemap.xml"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(xml)
    robots = (f"User-agent: *\nAllow: /\n\nSitemap: {b}sitemap.xml\n" if filled(raw)
              else "# Preview build: SITE_URL is not set yet. Do not publish this file.\nUser-agent: *\nDisallow: /\n")
    with open(os.path.join(HERE, "robots.txt"), "w", encoding="utf-8", newline="\n") as fh:
        fh.write(robots)
    print("wrote sitemap.xml, robots.txt")


def main():
    if not filled(CFG["site_url"]):
        MISSING.add(CFG["site_url"])
        PROBLEMS.append("config.json site_url is not set")
    pages = []
    for lang, out in (("en", "index.html"), ("ar", os.path.join("ar", "index.html"))):
        page = Page(lang).build()
        if "{{" in page or "}}" in re.sub(r"<script.*?</script>", "", page, flags=re.S):
            bad = sorted(set(re.findall(r"\{\{[^}]*\}\}", page)))
            sys.exit(f"BUILD FAILED [{lang}]: unresolved placeholder in output: {bad}")
        left = re.findall(r"\$?\{[a-z_0-9]+\}", re.sub(r"<script.*?</script>", "", page, flags=re.S))
        left = [t for t in left if t not in ("{n}", "{total}")]  # lightbox counters are filled by site.js
        if left:
            sys.exit(f"BUILD FAILED [{lang}]: unexpanded tokens in output: {sorted(set(left))}")
        pages.append((out, page))
    if RELEASE and PROBLEMS:
        print("RELEASE BUILD FAILED. Owner values missing for phase", PHASE)
        for p in sorted(set(PROBLEMS)):
            print("  -", p)
        sys.exit(1)
    for out, page in pages:
        path = os.path.join(HERE, out)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(page)
        print(f"wrote {out} ({len(page.encode('utf-8')) // 1024} KB)")
    write_sitemap()
    if PROBLEMS:
        print(f"PREVIEW BUILD (phase {PHASE}): noindex, not publishable until these are fixed:")
        for p in sorted(set(PROBLEMS)):
            print("  -", p)
    if MISSING:
        print("Hidden or left out because the owner value is still a placeholder:")
        for u in sorted(MISSING):
            print("  ", u)


if __name__ == "__main__":
    main()
