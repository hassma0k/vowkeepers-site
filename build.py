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
    usd, t = cur["USD"], cfg["text"]
    t["price_ea"] = "%.2f" % usd["ea"]
    t["price_supporter"] = "%.2f" % usd["supporter"]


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
TRIAL_VERSION = str(CFG.get("trial_version", "")).strip()
TRIAL_SHA = str(CFG.get("trial_sha256", "")).strip().lower()
if TRIAL_SHA and not re.fullmatch(r"[0-9a-f]{64}", TRIAL_SHA):
    sys.exit("BUILD FAILED: config.json trial_sha256 must be the 64 characters of a SHA-256 code, or empty")


def filled(v):
    return bool(v) and "{{" not in v


# Mac free trial: off (and the pages unchanged) until links.download_mac is set; texts in content/mac_<lang>.json
MAC = (PHASE == "demo" and filled(CFG["links"]["download"]) and filled(CFG["links"].get("download_mac", "")))
if MAC:
    if not CFG["links"]["download_mac"].startswith("https://"):
        sys.exit("BUILD FAILED: links.download_mac must be a full https:// address")
    if not filled(str(CFG.get("mac_size", "")).strip()):
        sys.exit("BUILD FAILED: links.download_mac is set, so mac_size is needed (for example 176 MB)")
    if not isinstance(CFG.get("mac_checked_by_apple"), bool):
        sys.exit("BUILD FAILED: mac_checked_by_apple must be true or false")
elif CFG["links"].get("download_mac"):
    print("NOTE: links.download_mac is set but not shown (needs phase demo, a filled link and links.download)")
# runs before first paint and sends nothing: marks the visitor's system; vkOs() puts its button first (DOM order = tab order)
# changes whenever a style or script changes, so returning visitors never see an old mix
VER = __import__("hashlib").md5(b"".join(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", f), "rb").read() for f in ("site.css", "site.js", "mac.css"))).hexdigest()[:8]
OS_JS = ("""(function(){var n=navigator,u=n.userAgent||"",t=n.maxTouchPoints||0,"""
         """o=/Android|iPhone|iPad|iPod|Mobi/i.test(u)||(/Macintosh/.test(u)&&t>1)?"mobile":/Windows NT/.test(u)?"win":/Macintosh|Mac OS X/.test(u)?"mac":"other";"""
         """document.documentElement.className+=" os-"+o;"""
         """window.vkOs=function(){var l=document.querySelectorAll(".dl-pair:not([data-done])"),i,p,m,c,j,b;for(i=0;i<l.length;i++){p=l[i];p.setAttribute("data-done","");"""
         """m=p.querySelector('[data-os="'+o+'"]');if(!m)continue;p.insertBefore(m,p.firstElementChild);c=p.children;"""
         """for(j=0;j<c.length;j++){b=c[j].querySelector(".btn");b.classList.toggle("btn-primary",c[j]===m);b.classList.toggle("btn-ghost",c[j]!==m);}}};})();""")


def protect(page):
    """Browser rules in every page: only our own files and exactly the small scripts built here may run,
    and the forms may only talk to our own list."""
    import base64
    import hashlib
    ok = sorted({"'sha256-" + base64.b64encode(hashlib.sha256(s.encode("utf-8")).digest()).decode() + "'"
                 for s in re.findall(r"<script>(.*?)</script>", page, re.S)})
    api = "/".join(CFG["links"]["notify_endpoint"].split("/")[:3])
    rules = ("default-src 'self'; script-src 'self' " + " ".join(ok) + "; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
             f"connect-src 'self' {api}; form-action 'self'; base-uri 'none'; object-src 'none'")
    return page.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n<meta http-equiv="Content-Security-Policy" content="'
                        + rules + '">\n<meta name="referrer" content="strict-origin-when-cross-origin">', 1)


def esc(s):
    """Escape for attributes and plain text: bidi markers are dropped."""
    return html.escape(str(s).replace(B1, "").replace(B2, ""), quote=True)


def rich(s):
    """Escape for body text: bidi markers become <bdi>."""
    out = html.escape(str(s), quote=True).replace(B1, "<bdi>").replace(B2, "</bdi>")
    return out


def merge(base, over):
    """dictionaries merge key by key; anything else is replaced"""
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            merge(base[k], v)
        else:
            base[k] = v
    return base


def bold(s):
    """**name** in a step becomes a strong name"""
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", rich(s))


ICONS = {
    "p1": '<circle cx="16" cy="9" r="3.5"/><path d="M9.5 26v-4a6.5 6.5 0 0 1 13 0v4"/><circle cx="6" cy="12" r="2.5"/><path d="M2 24v-2.5a4 4 0 0 1 5-3.8"/><circle cx="26" cy="12" r="2.5"/><path d="M30 24v-2.5a4 4 0 0 0-5-3.8"/>',
    "p2": '<path d="M16 4v11"/><path d="M9.5 8.5a11 11 0 1 0 13 0"/>',
    "p3": '<path d="M4 4h11.5L28 16.5 16.5 28 4 15.5z"/><circle cx="9.5" cy="9.5" r="1.6"/><path d="M15 17.5l2.2-1.4v7.4"/>',
    "p4": '<path d="M16 4v14M10 13l6 6 6-6"/><path d="M5 21v4a2 2 0 0 0 2 2h18a2 2 0 0 0 2-2v-4"/>',
    "p5": '<circle cx="16" cy="16" r="12"/><ellipse cx="16" cy="16" rx="5" ry="12"/><path d="M4 16h24"/>',
}


class Page:
    def __init__(self, lang, depth=None):
        self.lang = lang
        d = (1 if lang == "ar" else 0) if depth is None else depth
        self.root = "../" * d
        self.tokens = dict(CFG["text"])
        self.tokens["trial_version"] = TRIAL_VERSION
        self.tokens.update({f"fg_{k}": str(v) for k, v in CFG["full_game"].items() if not k.startswith("_")})
        self.tokens["steam_url"] = CFG["links"]["steam"]
        self.tokens["discord_url"] = CFG["links"]["discord"]
        copy, self.ui = load("content", f"{lang}.json"), load("content", f"ui_{lang}.json")
        if MAC:
            self.tokens["mac_size"] = str(CFG["mac_size"]).strip()
            mac = load("content", f"mac_{lang}.json")
            merge(copy, mac["content"])
            merge(self.ui, mac["ui"])
        self.c = self.expand(apply_launch(copy))
        self.rtl = self.c["_meta"]["dir"] == "rtl"
        self.price = CFG["text"]["price_ea"]
        self.base = CFG["site_url"] if filled(CFG["site_url"]) else PREVIEW_BASE
        # WEB4: the one "tell me when it is out" sign-up posts (fetch, JSON) to the FormSubmit AJAX endpoint; hidden while it is a placeholder
        L = CFG["links"]
        self.form_ok = filled(L.get("notify_endpoint", ""))
        if not self.form_ok:
            MISSING.add(L.get("notify_endpoint", ""))
        self.form_shown = self.form_ok and not (PHASE == "ea" and not CFG.get("email_in_ea"))
        self.fb_action = L.get("feedback_form_action", "")
        self.fb_ok = filled(self.fb_action) and PHASE != "prelaunch"
        self.dl_on = filled(L["download"]) and PHASE == "demo"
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
        if PHASE == "demo" and dl:  # WEB4: the trial is a direct installer download; the full game stays "coming soon"
            return {"label": cta["download"], "href": dl, "kind": "download", "ext": True}, notify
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

    def phone_btn(self, cls):
        """phones cannot run the game: there the same place offers the email sign-up"""
        return self.btn({"label": self.c["cta"]["notify"], "href": "#notify", "kind": "notify"}, cls + " for-phone") if MAC and self.form_shown else ""

    def bar_button(self):
        """header and sticky bar: with two systems they jump to the two buttons, so nobody gets the wrong file"""
        if MAC and self.primary:
            return {"label": self.primary["label"], "href": "#download", "kind": "download-choose"}
        return self.primary

    def os_pair(self):
        m = self.c["mac"]
        cols = []
        for os_id, link, needs, size in (("win", "download", m["win_need"], m["win_size"]),
                                         ("mac", "download_mac", m["mac_need"], m["size"])):
            lines = "".join(f'<p class="dl-need">{rich(x)}</p>' for x in (needs if isinstance(needs, list) else [needs]))
            b = self.btn({"label": m[f"button_{os_id}"], "href": self.link(link), "kind": "download", "ext": True},
                         "btn-primary btn-large")
            how = f'<p class="dl-need"><a class="dl-how" href="#mac-start">{rich(m["start_heading"])}</a></p>' if os_id == "mac" else ""
            cols.append(f'<div class="dl-os" data-os="{os_id}">{b}{lines}'
                        f'<p class="dl-need">{rich(size)}</p>{how}</div>')
        return (f'<div class="cta-row dl-pair">{"".join(cols)}</div><script>vkOs()</script>'
                f'<p class="dl-same">{rich(m["same"])}</p>')

    def mac_start(self):
        m = self.c["mac"]
        v = m["start_checked"] if CFG["mac_checked_by_apple"] else m["start_unchecked"]
        intro = f'<p>{bold(v["intro"])}</p>' if v.get("intro") else ""
        outro = f'<p>{bold(v["outro"])}</p>' if v.get("outro") else ""
        steps = "".join(f"<li>{bold(x)}</li>" for x in v["steps"])
        return f'<div class="callout mac-start" id="mac-start"><h3>{rich(m["start_heading"])}</h3>{intro}<ol>{steps}</ol>{outro}</div>'

    def price_line(self):
        key = "price_line_prelaunch" if PHASE == "prelaunch" else ("price_line_demo" if PHASE == "demo" else "price_line")
        txt = rich(self.c["hero"][key])
        needle = (re.escape(f"<bdi>{self.price}</bdi> دولار") if self.rtl else re.escape(f"${self.price}"))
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

    def full_tag(self, iid):
        """visible "Full game" label on a picture that shows something the free trial does not have"""
        if iid not in CFG["images"].get("full_game", []):
            return ""
        return f'<span class="tag-full">{esc(self.ui["full_game_tag"])}</span>'

    # ---- sections --------------------------------------------------------------------
    def head(self):
        c, ui = self.c, self.ui
        page_path = "ar/" if self.lang == "ar" else ""
        og_img = self.abs_url(f"assets/img/{CFG['images']['og']}.jpg")
        pre = "\n".join(
            f'<link rel="preload" href="{self.root}assets/fonts/{f}.woff2" as="font" type="font/woff2" crossorigin>'
            for f in (["cinzel", "inter"] if self.lang == "en" else ["notokufiarabic"]))
        # the hero is a <picture>: a wide picture from 900 px up, its own picture on phones; preload the one that will show
        for hero_id, media in ((CFG["images"]["hero"][self.lang], "(min-width: 900px)"), (CFG["images"]["hero_phone"], "(max-width: 899px)")):
            hero_srcset = ", ".join(f"{self.root}assets/img/{f['file']} {f['w']}w" for f in IMGS[hero_id]["files"])
            pre += (f'\n<link rel="preload" as="image" type="image/webp" media="{media}" imagesrcset="{hero_srcset}" '
                    f'imagesizes="100vw" fetchpriority="high">')
        ld = {
            "@context": "https://schema.org", "@type": "VideoGame", "name": "Vowkeepers",
            "url": self.abs_url(page_path), "image": og_img,
            "description": esc_plain(c["seo"]["description"]), "inLanguage": self.lang,
            "operatingSystem": "Windows 10, Windows 11" + (", macOS" if MAC else ""), "applicationCategory": "Game",
            "genre": ["Action RPG"], "playMode": "SinglePlayer", "gamePlatform": ["PC", "Mac"] if MAC else "PC",
            "availableLanguage": ["en", "ar"],
        }
        if PHASE == "ea":
            ld["offers"] = {"@type": "Offer", "price": self.price, "priceCurrency": "USD",
                            "availability": "https://schema.org/InStock", "url": self.abs_url(page_path)}
        tv = self.trailer_file()
        if tv:
            vurl = tv if tv.startswith("http") else self.abs_url(tv)
            ld["trailer"] = {"@type": "VideoObject", "name": esc_plain(c["seo"]["title"]), "description": esc_plain(c["seo"]["description"]),
                             "thumbnailUrl": og_img, "contentUrl": vurl, "uploadDate": CFG["trailer"].get("upload_date", "2026-01-01")}
        ld_json = json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")
        noindex = "" if filled(CFG["site_url"]) else '<meta name="robots" content="noindex, nofollow">\n'
        mac_head = f'\n<link rel="stylesheet" href="{self.root}assets/mac.css?v={VER}">\n<script>{OS_JS}</script>' if MAC else ""
        if MAC and self.lang == "ar":   # the system names are Latin: load Inter early so their lines do not move
            mac_head = f'\n<link rel="preload" href="{self.root}assets/fonts/inter.woff2" as="font" type="font/woff2" crossorigin>' + mac_head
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
<link rel="stylesheet" href="{self.root}assets/site.css?v={VER}">{mac_head}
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
      {f'<a href="#download">{esc(ui["nav_download"])}</a>' if self.dl_on else ''}
      <a href="#gallery">{esc(ui['nav_gallery'])}</a>
      <a href="#features">{esc(n['features'])}</a>
      <a href="#pricing">{esc(n['pricing'])}</a>
      <a href="#faq">{esc(n['faq'])}</a>
      {f'<a href="#feedback">{esc(ui["nav_feedback"])}</a>' if self.fb_ok else ''}
    </nav>
    <div class="bar-end">
      {self.btn(self.bar_button(), 'btn-small btn-primary bar-cta for-computer')}{self.phone_btn('btn-small btn-primary bar-cta')}
      <a class="lang" data-lang-switch href="{other_href}" hreflang="{other_lang}" lang="{other_lang}" aria-label="{esc(ui['lang_switch_aria'])}">{esc(n['language'])}</a>
    </div>
  </div>
</header>
"""

    def trailer_file(self):
        v = CFG["trailer"]["video_mp4"]   # one file for both pages, or {"en": ..., "ar": ...}
        return v.get(self.lang, "") if isinstance(v, dict) else v

    def trailer_on(self):
        return bool(self.trailer_file())

    def hero(self):
        c, ui = self.c, self.ui
        h = c["hero"]
        headline = h["headline_options"][h["headline_pick"]]
        iid = CFG["images"]["hero"][self.lang]
        pf = IMGS[CFG["images"]["hero_phone"]]["files"]
        phone_src = ('<source media="(max-width: 899px)" type="image/webp" sizes="100vw" width="%d" height="%d" srcset="%s">'
                     % (pf[-1]["w"], pf[-1]["h"], ", ".join(f"{self.root}assets/img/{f['file']} {f['w']}w" for f in pf)))
        trust = h["trust_line_prelaunch"] if PHASE == "prelaunch" else h["trust_line"]
        tl = f'<p class="trailer-link"><a href="#trailer">{esc(ui["trailer_link"])}</a></p>' if self.trailer_on() else ""
        sec = self.btn(self.secondary, "btn-ghost")
        row = f'<div class="cta-row">{self.btn(self.primary, 'btn-primary btn-large')}{sec}</div>'
        if MAC:
            row = self.os_pair() + (f'<div class="cta-row">{sec}</div>' if sec else "")
        badge = f'<p class="soon-badge"><span class="dot" aria-hidden="true"></span>{rich(h["soon_badge"])}</p>' if PHASE in ("prelaunch", "demo") else ""
        return f"""<main id="main">
<section class="hero" id="top" aria-labelledby="h1">
  <div class="hero-grid">
    <figure class="hero-media"><picture>{phone_src}{self.img(iid, ui['alts']['hero-keyart'], '100vw', eager=True)}</picture>{self.full_tag(iid)}</figure>
    <div class="hero-copy">
      {badge}
      <p class="eyebrow">{rich(h['eyebrow'])}</p>
      <h1 id="h1">{rich(headline)}</h1>
      <p class="lede">{rich(h['subline'])}</p>
      <p class="phone-note">{rich(h['phone_note'])}</p>
      {row}
      <p class="price-line">{self.price_line()}</p>
      <p class="trust-line">{rich(trust)}</p>
      {tl}
    </div>
  </div>
</section>
<section class="proof" aria-label="{esc(c['nav']['features'])}">
  <ul class="wrap proof-list">
{chr(10).join(self.proof_item(i) for i in ('p1', 'p2', 'p3', 'p4', 'p5'))}
  </ul>
</section>
"""

    def proof_item(self, k):
        p = self.c["proof"][k]
        svg = f'<svg viewBox="0 0 32 32" width="32" height="32" fill="none" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">{ICONS[k]}</svg>'
        return f'    <li>{svg}<strong>{rich(p["title"])}</strong></li>'

    def kicker(self, key):
        return f'<p class="kicker">{esc(self.ui[key])}</p>'

    def trailer(self):
        if not self.trailer_on():
            return ""
        ui, T = self.ui, CFG["trailer"]
        pid = T["poster"][self.lang]
        mp4 = self.trailer_file()
        mp4 = mp4 if mp4.startswith("http") else self.root + mp4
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
        ui = self.ui
        f = self.c["features"]
        out = [f'<section class="section" id="features" aria-labelledby="h-features"><div class="wrap">'
               f'<h2 id="h-features">{rich(f["heading"])}</h2><ul class="fcards">']
        for i in range(1, 5):
            b = f[f"block_{i}"]
            iid = CFG["images"][f"feature_{i}"][self.lang]
            out.append(f'''<li class="fcard"><figure>{self.img(iid, ui['alts'][iid], '(min-width: 900px) 46vw, 100vw')}</figure>
  <div><h3>{rich(b['title'])}</h3><p>{rich(b['body'])}</p></div></li>''')
        out.append("</ul></div></section>")
        return "\n".join(out)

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
                       f'data-alt="{esc(alt)}" aria-label="{esc(lbl)}">{thumb}{self.full_tag(iid)}</a></li>')
        return f"""<section class="section alt" id="gallery" aria-labelledby="h-gallery"><div class="wrap">
<h2 id="h-gallery">{esc(ui['gallery_heading'])}</h2>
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
                f'{self.btn(self.bar_button(), "btn-primary for-computer")}{self.phone_btn("btn-primary")}</div>')

    def pricing(self):
        p = self.c["pricing"]
        tr, ea = p["trial"], p["early_access"]
        if PHASE == "prelaunch":
            trial_btn = self.btn({"label": self.c["cta"]["notify"], "href": "#notify", "kind": "notify"}, "btn-ghost btn-block") if self.form_shown else ""
        elif self.dl_on:
            trial_btn = self.btn({"label": self.c["cta"]["download"], "href": self.link("download"), "kind": "download", "ext": True}, "btn-primary btn-block")
        elif not DIRECT:
            trial_btn = self.btn({"label": self.c["cta"]["demo_steam"], "href": self.link("steam"), "kind": "steam", "ext": True}, "btn-ghost btn-block") if self.link("steam") else ""
        else:
            trial_btn = self.btn({"label": self.c["cta"]["download"], "href": self.link("download"), "kind": "download", "ext": True}, "btn-ghost btn-block") if self.link("download") else ""
        if MAC:
            trial_btn = self.os_pair()
        steam, polar = self.link("steam"), self.link("polar_checkout")
        if PHASE == "ea":
            sb = {"label": ea["cta_steam"], "href": steam, "kind": "steam", "ext": True} if steam else None
            pb = {"label": ea["cta"], "href": polar, "kind": "buy", "ext": True} if (polar and DIRECT) else None
            first_steam = not DIRECT or CFG.get("buy_primary", {}).get(self.lang, "polar") == "steam"
            order = [b for b in ([sb, pb] if first_steam else [pb, sb]) if b]
            full_btns = "".join(self.btn(b, "btn-primary btn-block" if i == 0 else "btn-ghost btn-block") for i, b in enumerate(order))
            if not order:
                PROBLEMS.append("phase ea needs links.steam or links.polar_checkout for the Full game card")
        else:
            wish = {"label": self.c["cta"]["wishlist"], "href": steam, "kind": "steam", "ext": True} if steam else None
            full_btns = self.btn(wish, "btn-primary btn-block")
            if not full_btns and self.form_shown:
                full_btns = self.btn({"label": self.c["cta"]["notify"], "href": "#notify", "kind": "notify"}, "btn-ghost btn-block")
        full_lines = "".join(f"<li>{rich(ea[k])}</li>" for k in ("line_1", "line_2"))
        trial_lines = "".join(f"<li>{rich(tr[k])}</li>" for k in ("line_1", "line_2") if k in tr)
        more = "".join(f"<li>{rich(ea[k])}</li>" for k in (f"line_{i}" for i in range(3, 8)) if k in ea)
        if more:
            more = f'<h4 class="in-full">{rich(ea["more_heading"])}</h4><ul class="checks">{more}</ul>'
        soon_badge = f'<p class="soon-badge small"><span class="dot" aria-hidden="true"></span>{rich(self.c["hero"]["soon_badge"])}</p>' if PHASE in ("prelaunch", "demo") else ""
        sub = f'<p class="price-sub">{rich(ea["price_sub"])}</p>' if ea.get("price_sub") else ""
        return f"""<section class="section alt" id="pricing" aria-labelledby="h-pricing"><div class="wrap">
<h2 id="h-pricing">{rich(p['heading'])}</h2>
<div class="price-grid">
  <article class="plan" aria-labelledby="pl-trial">
    <h3 id="pl-trial">{rich(tr['name'])}</h3>
    <p class="price">{rich(tr['price'])}</p>
    <ul class="checks">{trial_lines}</ul>
    {trial_btn}
  </article>
  <article class="plan plan-featured" aria-labelledby="pl-ea">
    {soon_badge}
    <h3 id="pl-ea">{rich(ea['name'])}</h3>
    <p class="price">{rich(ea['price'])}</p>{sub}
    <ul class="checks">{full_lines}</ul>
    {more}
    {full_btns}
  </article>
</div>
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
            parts = [it.get("a_prelaunch", it["a"]) if PHASE == "prelaunch" else it["a"]] + [it[x] for x in ("a_specs", "a_limit", "a_check" if TRIAL_SHA else "a_nocheck", "a_end") if it.get(x)]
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
        page_url = self.abs_url("ar/" if self.lang == "ar" else "")
        txt, u = quote(ui["share_text"]), quote(page_url, safe="")
        disc = self.link("discord")
        row = f'<div class="cta-row center">{self.btn(self.primary, 'btn-primary btn-large')}</div>'
        if MAC:
            row = self.os_pair()
        disc_html = f'<a class="btn btn-small btn-ghost" href="{esc(disc)}" rel="noopener" data-cta="discord">{esc(c["footer"]["discord"])}</a>' if disc else ""
        bg = CFG["images"]["closing"]
        bgf = IMGS[bg]["files"]
        bg_src = ", ".join(f"url({self.root}assets/img/{f['file']}) {f['w']}w" for f in bgf)
        return f"""<section class="closing" id="closing" aria-labelledby="h-closing">
<div class="closing-bg" aria-hidden="true" style="background-image:url({self.root}assets/img/{bgf[-1]['file']})"></div>
<div class="wrap narrow center closing-in">
<h2 id="h-closing">{rich(c['footer']['tagline'])}</h2>
<p class="price-line">{self.price_line()}</p>
{row}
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
                 ("privacy", f["privacy"]), ("terms", f["terms"]),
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
    <nav aria-label="{esc(ui['footer_nav_aria'])}"><ul class="foot-links">{lis}{f'<li><a href="#feedback">{esc(ui["nav_feedback"])}</a></li>' if self.fb_ok else ''}<li><a href="#{esc(ui['faq_q9_anchor'])}" data-open="{esc(ui['faq_q9_anchor'])}">{esc(ui['ai_link'])}</a></li></ul></nav>
    <p class="small">{rich(f['ai_note'])}</p>
    <p class="small">{rich(f['music_credit'])}</p>
    <p class="small">{rich(f['studio_line'])} {rich(f['copyright'])}</p>
  </div>
</footer>
{self.sticky()}
<script src="{self.root}assets/site.js?v={VER}" defer></script>
</body>
</html>
"""

    # ---- WEB4: trial download, notify sign-up, feedback form ----------------------------
    def download(self):
        if not self.dl_on:
            return ""
        d = self.c["download"]
        btn = self.btn({"label": self.c["cta"]["download"], "href": self.link("download"), "kind": "download", "ext": True}, "btn-primary btn-large")
        facts = "".join(f"<li>{rich(d[k])}</li>" for k in ("fact_1", "fact_2", "fact_3", "fact_4"))
        fb = f'<p class="dl-feedback"><a href="#feedback">{rich(d["feedback_link"])}</a></p>' if self.fb_ok else ""
        ver = ""
        if TRIAL_VERSION and TRIAL_SHA:
            ver = f'\n<p class="small-note ver">{rich(d["version_line"])} <bdi dir="ltr">{TRIAL_SHA}</bdi></p>'
        row = f'''<div class="cta-row">{btn}</div>{ver}
<p class="small-note">{rich(d['size_line'])}</p>'''
        if CFG["links"].get("itch"):
            row += f'\n<p class="small-note"><a href="{esc(CFG["links"]["itch"])}" rel="noopener">{rich(d["itch_link"])}</a></p>'
        news = "".join(f"<li>{rich(d[k])}</li>" for k in (f"new_{i}" for i in range(1, 10)) if k in d)
        if news:
            news = f'\n<div class="newbox"><h3>{rich(d["new_heading"])}</h3><ul class="checks">{news}</ul></div>'
        start = ""
        if MAC:
            row = f'<p class="phone-note">{rich(self.c["hero"]["phone_note"])}</p>\n{self.os_pair()}{ver}'
            start = "\n" + self.mac_start()
        return f"""<section class="section" id="download" aria-labelledby="h-download"><div class="wrap narrow">
<h2 id="h-download">{rich(d['heading'])}</h2>
<p class="section-intro">{rich(d['intro'])}</p>
<ul class="checks">{facts}</ul>
{row}{news}
<div class="callout" role="note"><h3>{rich(d['warn_title'])}</h3><p>{rich(d['warn_body'])}</p><p>{rich(d['warn_steps'])}</p></div>{start}
<p class="small-note">{rich(d['sysreq'])}</p>
{fb}
</div></section>
"""

    def join(self):
        if not (self.form_shown and self.dl_on and self.fb_ok):
            return ""
        j = self.c["join"]
        cards = "".join(f'<li><a href="#{t}"><strong>{rich(j[k])}</strong><span>{rich(j[k + "b"])}</span></a></li>'
                        for k, t in (("c1", "download"), ("c2", "notify"), ("c3", "feedback")))
        return f"""<section class="section join" aria-labelledby="h-join"><div class="wrap">
<h2 id="h-join">{rich(j['heading'])}</h2>
<p class="section-intro">{rich(j['body'])}</p>
<ul class="join-cards">{cards}</ul>
</div></section>
"""

    def notify(self):
        if not self.form_shown:
            return ""
        n, L = self.c["notify"], CFG["links"]
        msgs = " ".join(f'data-{k}="{esc(n[k])}"' for k in ("success", "exists", "error", "invalid", "sending"))
        return f"""<section class="section alt" id="notify" aria-labelledby="h-notify"><div class="wrap narrow">
<p class="soon-badge"><span class="dot" aria-hidden="true"></span>{rich(self.c["hero"]["soon_badge"])}</p>
<h2 id="h-notify">{rich(n['heading'])}</h2>
<p class="section-intro">{rich(n['body'])}</p>
<form class="signup form-stack" id="notify-form" novalidate data-endpoint="{esc(L['notify_endpoint'])}" data-key="{esc(L['notify_key'])}" data-lang="{self.lang}" {msgs}>
  <div class="field"><label for="nf-email">{esc(n['email_label'])}</label>
  <input id="nf-email" name="email" type="email" inputmode="email" autocomplete="email" required aria-required="true" maxlength="254" dir="ltr" placeholder="you@example.com"></div>
  <label class="check"><input name="test" type="checkbox"> <span>{esc(n['test_label'])}</span></label>
  <div class="hp" aria-hidden="true"><label>Website<input type="text" name="website" tabindex="-1" autocomplete="off"></label></div>
  <div><button class="btn btn-primary" type="submit">{esc(n['button'])}</button></div>
  <p class="status" role="status" aria-live="polite"></p>
  <p class="small-note">{rich(n['privacy'])} <a href="{esc(self.link('privacy'))}">{esc(self.c['privacy_page']['link'])}</a></p>
</form>
</div></section>
"""

    def feedback(self):
        if not self.fb_ok:
            return ""
        f = self.c["feedback"]
        L = CFG["links"]
        opts = "".join(f'<option value="{esc(v)}">{esc(f[k])}</option>' for k, v in
                       (("class_none", ""), ("class_bulwark", "Bulwark (tank)"), ("class_mender", "Mender (healer)"),
                        ("class_swiftblade", "Swiftblade (melee)"), ("class_emberwright", "Emberwright (ranged)"), ("class_other", "Not sure")))
        return f"""<section class="section" id="feedback" aria-labelledby="h-feedback"><div class="wrap narrow">
<h2 id="h-feedback">{rich(f['heading'])}</h2>
<p class="section-intro">{rich(f['intro'])}</p>
<noscript><p class="small-note">{esc(f['noscript'])}</p></noscript>
<form class="form-stack" id="feedback-form" method="post" action="#feedback" data-endpoint="{esc(self.fb_action)}" data-key="{esc(L.get('notify_key', ''))}" data-lang="{self.lang}" data-sending="{esc(f['sending'])}" data-success="{esc(f['success'])}" data-error="{esc(f['error'])}" data-empty="{esc(f['empty'])}" novalidate>
  <div class="field"><label for="fb-what">{esc(f['what_label'])} <span class="req">{esc(f['required'])}</span></label>
  <textarea id="fb-what" name="what_happened" rows="6" required aria-required="true" maxlength="5000" aria-describedby="fb-what-h"></textarea>
  <p class="hint" id="fb-what-h">{rich(f['what_hint'])}</p></div>
  <div class="field"><label for="fb-class">{esc(f['class_label'])}</label>
  <select id="fb-class" name="class">{opts}</select></div>
  <div class="field"><label for="fb-area">{esc(f['area_label'])}</label>
  <input id="fb-area" name="area" type="text" maxlength="200" aria-describedby="fb-area-h">
  <p class="hint" id="fb-area-h">{rich(f['area_hint'])}</p></div>
  <div class="field"><label for="fb-like">{esc(f['like_label'])}</label>
  <textarea id="fb-like" name="like" rows="3" maxlength="2000"></textarea></div>
  <div class="field"><label for="fb-party">{esc(f['party_label'])}</label>
  <textarea id="fb-party" name="party" rows="3" maxlength="2000"></textarea></div>
  <div class="field"><label for="fb-keep">{esc(f['keep_label'])}</label>
  <select id="fb-keep" name="keep"><option value="">{esc(f['class_none'])}</option><option value="yes">{esc(f['keep_yes'])}</option><option value="maybe">{esc(f['keep_maybe'])}</option><option value="no">{esc(f['keep_no'])}</option></select></div>
  <fieldset class="field"><legend>{esc(f['sys_label'])}</legend>
  <label for="fb-win">{esc(f['win_label'])}</label>
  <input id="fb-win" name="{'system_version' if MAC else 'windows_version'}" type="text" maxlength="100" placeholder="{esc(f['win_ph'])}">
  <label for="fb-gpu">{esc(f['gpu_label'])}</label>
  <input id="fb-gpu" name="graphics_card" type="text" maxlength="150" placeholder="{esc(f['gpu_ph'])}"></fieldset>
  <div class="hp" aria-hidden="true"><label>Leave empty<input type="text" name="_honey" tabindex="-1" autocomplete="off"></label></div>
  <div><button class="btn btn-primary" type="submit">{esc(f['button'])}</button></div>
  <p class="status" role="status" aria-live="polite"></p>
  <p class="small-note">{rich(f['privacy'])} <a href="{esc(self.link('privacy'))}">{esc(self.c['privacy_page']['link'])}</a></p>
</form>
</div></section>
"""

    def privacy(self):
        return self.thanks(self.c["privacy_page"])

    def thanks(self, t=None):
        t, ui = t or self.c["thanks"], self.ui
        text = "".join(f"<li>{rich(x)}</li>" for x in t.get("points", []))
        text = f'<ul class="plain-list">{text}</ul>' if text else f"""<p class="section-intro">{rich(t['body'])}</p>"""
        back = self.root if self.lang == "en" else self.root + "ar/"
        return f"""<!doctype html>
<html lang="{self.lang}" dir="{self.c['_meta']['dir']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(t['title'])} | Vowkeepers</title>
<meta name="robots" content="noindex, nofollow">
<meta name="theme-color" content="#0A0B0F">
<meta name="color-scheme" content="dark">
<link rel="icon" href="{self.root}assets/favicon.svg" type="image/svg+xml">
<link rel="preload" href="{self.root}assets/fonts/{'inter' if self.lang == 'en' else 'notokufiarabic'}.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{self.root}assets/site.css?v={VER}">
</head>
<body>
<main id="main"><section class="section" aria-labelledby="h1"><div class="wrap narrow center">
<p class="brand">{esc(ui['brand'])}</p>
<h1 id="h1">{rich(t['title'])}</h1>
{text}
<p><a class="btn btn-primary" href="{esc(back)}">{rich(t['back'])}</a></p>
</div></section></main>
</body>
</html>
"""

    def build(self):
        return (self.head() + self.header() + self.hero() + self.trailer() + self.join() + self.download() + self.gallery()
                + self.features() + self.pricing() + self.notify() + self.faq() + self.feedback() + self.closing() + self.footer())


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
    if TRIAL_VERSION == "0.3.0" and not TRIAL_SHA:
        PROBLEMS.append("config.json trial_sha256 is empty: upload the final 0.3.0 trial, then put the SHA-256 of that exact file there "
                        "(also check links.download and text.trial_size)")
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
    if any(Page(l).fb_ok for l in ("en", "ar")):
        pages.append((os.path.join("thanks", "index.html"), Page("en", 1).thanks()))
        pages.append((os.path.join("ar", "thanks", "index.html"), Page("ar", 2).thanks()))
        pages.append((os.path.join("privacy", "index.html"), Page("en", 1).privacy()))
        pages.append((os.path.join("ar", "privacy", "index.html"), Page("ar", 2).privacy()))
    for out, page in pages:
        path = os.path.join(HERE, out)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(protect(page))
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
