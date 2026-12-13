"""Subset the OFL game fonts to WOFF2 for the website (keeps variable axes).
Run: python -I -X utf8 landing/tools/make_fonts.py   (needs fontTools + brotli)"""
import os, shutil
from fontTools import subset
HERE = os.path.dirname(os.path.abspath(__file__)); L = os.path.dirname(HERE); R = os.path.dirname(L)
SRC = os.path.join(R, "game", "assets", "fonts"); OUT = os.path.join(L, "assets", "fonts")
LATIN = "U+0020-007E,U+00A0-00FF,U+2013-2014,U+2018-201D,U+2022,U+2026,U+2192,U+25BC,U+20AC"
ARAB = "U+0020-007E,U+00A0,U+00AB,U+00BB,U+060C,U+061B,U+061F,U+0600-06FF,U+0750-077F,U+200C-200F,U+2013-2014,U+2018-201D,U+2026,U+FB50-FDFF,U+FE70-FEFF"
JOBS = [("Cinzel-VF.ttf", "cinzel.woff2", LATIN), ("Inter-VF.ttf", "inter.woff2", LATIN),
        ("ReemKufi-VF.ttf", "reemkufi.woff2", ARAB), ("NotoKufiArabic-VF.ttf", "notokufiarabic.woff2", ARAB)]  # 2026-12-12: clearer Arabic (was Noto Sans Arabic)
for src, dst, uni in JOBS:
    o = subset.Options(); o.flavor = "woff2"; o.layout_features = ["*"]; o.notdef_outline = True
    f = subset.load_font(os.path.join(SRC, src), o)
    if "wdth" in [a.axisTag for a in f["fvar"].axes]:  # pin width to Normal: only weight is used
        from fontTools.varLib import instancer
        import io
        f = instancer.instantiateVariableFont(f, {"wdth": 100})
        b = io.BytesIO(); f.save(b); b.seek(0)
        f = subset.load_font(b, o)
    s = subset.Subsetter(o); s.populate(unicodes=subset.parse_unicodes(uni)); s.subset(f)
    subset.save_font(f, os.path.join(OUT, dst), o)
for n in os.listdir(SRC):
    if n.startswith("OFL-"): shutil.copy(os.path.join(SRC, n), os.path.join(OUT, n))
