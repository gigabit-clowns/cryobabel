# SPDX-License-Identifier: LGPL-2.1-or-later

"""cryoglot's logo kit, written from code.

The mark is a speech bubble holding a power spectrum: a dark disc whose Thon
rings, at radii growing as the square root of their order, thin and fade
outwards, around a bright centre. The first «o» of the wordmark repeats it.

Holes are real knock-outs (masks), so the transparent marks work on any
background, and the text is outlined with fontTools: no SVG needs a font.

    pip install fonttools pillow resvg-py
    CRYOGLOT_FONT_DIR=/path/to/inter/otf python docs/logo/source/generate.py

It rewrites the kit in place.
"""

import io
import itertools
import math
import os
import pathlib

import resvg_py
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from PIL import Image

KIT = pathlib.Path(__file__).resolve().parent.parent
FONT_DIR = pathlib.Path(
	os.environ.get("CRYOGLOT_FONT_DIR", "/usr/share/fonts/opentype/inter")
)

FROST = "#e9f5f9"
NAVY = "#0e1a22"
ICE = "#8fe3f5"
WHITE = "#ffffff"
GRAPHITE = "#1e2327"
MUTED_L = "#4f6672"
MUTED_D = "#9fb4bf"

CTX = {
	"light": dict(disc=NAVY, ring=ICE, core=WHITE, rim=None, word=NAVY, mono=False),
	"dark": dict(disc=NAVY, ring=ICE, core=WHITE, rim=FROST, word=FROST, mono=False),
	"black": dict(disc="#000000", word="#000000", rim=None, mono=True),
	"white": dict(disc="#ffffff", word="#ffffff", rim=None, mono=True),
}

_ids = itertools.count()


def nid(prefix):
	return f"cg-{prefix}{next(_ids)}"


def _pt(cx, cy, r, deg):
	a = math.radians(deg)
	return cx + r * math.cos(a), cy + r * math.sin(a)


# ------------------------------------------------------------------ the mark
BUBBLE = dict(cx=64, cy=54, r=42, a1=118, a2=152, tip=(17, 106))


def bubble_path(b=BUBBLE):
	"""The bubble's circle, the arc between a1 and a2 given to the tail."""
	x1, y1 = _pt(b["cx"], b["cy"], b["r"], b["a2"])
	x2, y2 = _pt(b["cx"], b["cy"], b["r"], b["a1"])
	tx, ty = b["tip"]
	return (
		f"M{x1:.3f} {y1:.3f}A{b['r']} {b['r']} 0 1 1 {x2:.3f} {y2:.3f}"
		f"L{tx} {ty}Z"
	)


def rings(cx, cy, R, n, widths, fades, core):
	"""Thon rings at sqrt(k) radii, with their widths and opacities, and the
	centre's radius. Returns (radius, width, opacity) triples and the core."""
	out = []
	for k in range(1, n + 1):
		t = (k - 1) / (n - 1)
		r = R * math.sqrt(k / n)
		w = widths[0] + (widths[1] - widths[0]) * t
		o = fades[0] + (fades[1] - fades[0]) * t
		out.append((r, w, o))
	return out, core


def spectrum(C, cx, cy, R, n, widths, fades, core):
	"""The rings on the disc; in one colour they are knocked out of it."""
	found, core_r = rings(cx, cy, R, n, widths, fades, core)
	if C["mono"]:
		return "".join(
			f'<circle cx="{cx}" cy="{cy}" r="{r:.3f}" fill="none" stroke="#000" '
			f'stroke-width="{w:.3f}"/>'
			for r, w, _ in found
		) + f'<circle cx="{cx}" cy="{cy}" r="{core_r}" fill="#000"/>'
	return "".join(
		f'<circle cx="{cx}" cy="{cy}" r="{r:.3f}" fill="none" stroke="{C["ring"]}" '
		f'stroke-width="{w:.3f}"' + (f' opacity="{o:.2f}"' if o < 1 else "") + "/>"
		for r, w, o in found
	) + f'<circle cx="{cx}" cy="{cy}" r="{core_r}" fill="{C["core"]}"/>'


def _bubble(C, rings_svg, rim_width):
	shape = bubble_path()
	if C["mono"]:
		m = nid("knock")
		return (
			f'<defs><mask id="{m}" maskUnits="userSpaceOnUse" x="0" y="0" width="120" height="120">'
			f'<rect width="120" height="120" fill="#fff"/>{rings_svg}</mask></defs>'
			f'<path d="{shape}" fill="{C["disc"]}" stroke="{C["disc"]}" stroke-width="{rim_width}" '
			f'stroke-linejoin="round" mask="url(#{m})"/>'
		)
	rim = C["rim"] or C["disc"]
	return (
		f'<path d="{shape}" fill="{C["disc"]}" stroke="{rim}" stroke-width="{rim_width}" '
		f'stroke-linejoin="round"/>{rings_svg}'
	)


def mark(C, tile=None):
	"""The isotype in a 120 box; `tile` is the tile's colour, or none."""
	b = BUBBLE
	body = _bubble(C, spectrum(C, b["cx"], b["cy"], 35, 9, (2.6, 0.75), (1, 0.22), 4.4), 4)
	if tile:
		body = f'<rect width="120" height="120" rx="26" fill="{tile}"/>' + body
	return body


def mark_small(C, tile=None):
	"""The mark for 32 px and less: four thick rings."""
	b = BUBBLE
	body = _bubble(C, spectrum(C, b["cx"], b["cy"], 33, 4, (5, 3.4), (1, 0.55), 7), 6)
	if tile:
		body = f'<rect width="120" height="120" rx="26" fill="{tile}"/>' + body
	return body


# ------------------------------------------------------------------ wordmark
SW = 8
R = 20


def o_motif(C, cx, cy=40):
	"""The first «o»: the spectrum inside the letter's stroke."""
	inner = spectrum(C, cx, cy, 14.5, 4, (2.2, 1.5), (1, 0.6), 2.6) if not C["mono"] else None
	if C["mono"]:
		m = nid("o")
		knock = spectrum(C, cx, cy, 14.5, 4, (2.2, 1.5), (1, 1), 2.6)
		return (
			f'<defs><mask id="{m}" maskUnits="userSpaceOnUse" x="{cx - 30}" y="{cy - 30}" width="60" height="60">'
			f'<rect x="{cx - 30}" y="{cy - 30}" width="60" height="60" fill="#fff"/>{knock}</mask></defs>'
			f'<circle cx="{cx}" cy="{cy}" r="{R + SW / 2}" fill="{C["word"]}" mask="url(#{m})"/>'
		)
	return (
		f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="{C["disc"]}" stroke="{C["word"]}" stroke-width="{SW}"/>'
		+ inner
	)


def wordmark(C):
	"""«cryoglot» from strokes: x-height 20–60, descenders to 80."""
	w = C["word"]
	p = f'stroke="{w}" stroke-width="{SW}" stroke-linecap="round" stroke-linejoin="round" fill="none"'
	cx, cy = 22, 40
	c0 = _pt(cx, cy, R, -42)
	c1 = _pt(cx, cy, R, 42)
	gx = 204
	return (
		f'<path d="M{c0[0]:.3f} {c0[1]:.3f}A{R} {R} 0 1 0 {c1[0]:.3f} {c1[1]:.3f}" {p}/>'
		f'<path d="M56 60V20M56 40Q56 20 76 20" {p}/>'
		f'<path d="M88 20L101 60M114 20L94.5 80" {p}/>'
		+ o_motif(C, 146)
		+ f'<circle cx="{gx}" cy="40" r="{R}" {p}/>'
		f'<path d="M{gx + R} 20V66A18 18 0 0 1 {gx + 2} 84H{gx - 10}" {p}/>'
		f'<path d="M240 2V60" {p}/>'
		f'<circle cx="278" cy="40" r="{R}" {p}/>'
		f'<path d="M316 6V48Q316 60 328 60M308 22H328" {p}/>'
	)


WORD_BOX = (-2, -2, 336, 90)  # x, y, w, h, the strokes included

# ------------------------------------------------------------------ text as paths
_fonts = {}


def text_path(txt, size, weight="Regular", x=0, y=0, fill="#000", anchor="start"):
	"""Outline text in Inter. Returns (svg, width)."""
	if weight not in _fonts:
		_fonts[weight] = TTFont(FONT_DIR / f"Inter-{weight}.otf")
	f = _fonts[weight]
	gs, cmap = f.getGlyphSet(), f.getBestCmap()
	s = size / f["head"].unitsPerEm
	hmtx = f["hmtx"]
	adv = [hmtx[cmap.get(ord(ch), ".notdef")][0] * s for ch in txt]
	width = sum(adv)
	x0 = x - (width if anchor == "end" else width / 2 if anchor == "middle" else 0)
	ds, at = [], x0
	for ch, a in zip(txt, adv):
		pen = SVGPathPen(gs)
		gs[cmap.get(ord(ch), ".notdef")].draw(TransformPen(pen, (s, 0, 0, -s, at, y)))
		if pen.getCommands():
			ds.append(pen.getCommands())
		at += a
	return f'<path d="{" ".join(ds)}" fill="{fill}"/>', width


# ------------------------------------------------------------------ files
def svg(w, h, body, title="cryoglot", vb=None):
	vb = vb or f"0 0 {w} {h}"
	title = title.replace("&", "&amp;")
	return (
		f'<svg xmlns="http://www.w3.org/2000/svg" width="{w:g}" height="{h:g}" viewBox="{vb}" '
		f'role="img" aria-label="{title}"><title>{title}</title>{body}</svg>\n'
	)


def write(rel, content):
	path = KIT / rel
	path.parent.mkdir(parents=True, exist_ok=True)
	path.write_text(content, encoding="utf-8", newline="\n")
	return path


def png(svg_text, width):
	return bytes(resvg_py.svg_to_bytes(svg_string=svg_text, width=width))


def measure(body, box=120):
	"""The ink's bounds of `body` in its box: rendered, then trimmed."""
	scale = 10
	image = Image.open(io.BytesIO(png(svg(box, box, body), box * scale)))
	x0, y0, x1, y1 = image.getchannel("A").getbbox()
	return x0 / scale, y0 / scale, (x1 - x0) / scale, (y1 - y0) / scale


MARK_BOX = None


def lockup_h(C, pad=0):
	"""The mark, then the wordmark. Returns (body, width, height)."""
	mx, my, mw, mh = MARK_BOX
	H = 100.0
	ms = H / mh
	gap = 18
	ws = 0.86
	wx = pad + mw * ms + gap
	ww, wh = WORD_BOX[2] * ws, WORD_BOX[3] * ws
	wy = pad + (H - 64 * ws) / 2 - 2 * ws
	body = (
		f'<g transform="translate({pad - mx * ms:.3f} {pad - my * ms:.3f}) scale({ms:.4f})">{mark(C)}</g>'
		f'<g transform="translate({wx - WORD_BOX[0] * ws:.3f} {wy - WORD_BOX[1] * ws:.3f}) scale({ws})">{wordmark(C)}</g>'
	)
	return body, wx + ww + pad, max(H, wy - pad + wh) + 2 * pad


def lockup_v(C, pad=0):
	"""The mark above the wordmark."""
	mx, my, mw, mh = MARK_BOX
	ws = 0.8
	ww, wh = WORD_BOX[2] * ws, WORD_BOX[3] * ws
	H = 130.0
	ms = H / mh
	W = max(ww, mw * ms)
	gap = 22
	body = (
		f'<g transform="translate({pad + (W - mw * ms) / 2 - mx * ms:.3f} {pad - my * ms:.3f}) scale({ms:.4f})">{mark(C)}</g>'
		f'<g transform="translate({pad + (W - ww) / 2 - WORD_BOX[0] * ws:.3f} {pad + H + gap - WORD_BOX[1] * ws:.3f}) scale({ws})">{wordmark(C)}</g>'
	)
	return body, W + 2 * pad, H + gap + wh + 2 * pad


TAGLINE = "High-performance cryo-EM metadata I/O for Python"


def banner(mode):
	"""The README's header, 1280×320."""
	C = CTX[mode]
	bg = WHITE if mode == "light" else GRAPHITE
	sub = MUTED_L if mode == "light" else MUTED_D
	W, H = 1280, 320
	body, lw, lh = lockup_h(C)
	s = 1.25
	lx = (W - lw * s) / 2
	ly = 52
	t1, _ = text_path(TAGLINE, 30, "Medium", W / 2, ly + lh * s + 58, sub, "middle")
	return svg(
		W, H,
		f'<rect width="{W}" height="{H}" fill="{bg}"/>'
		f'<g transform="translate({lx:.2f} {ly}) scale({s})">{body}</g>{t1}',
		title="cryoglot, " + TAGLINE,
	)


def social():
	"""GitHub's social preview, 1280×640: dark, a spectrum bleeding off."""
	W, H = 1280, 640
	C = CTX["dark"]
	backdrop = "".join(
		f'<circle cx="1120" cy="560" r="{620 * math.sqrt(k / 9):.1f}" fill="none" stroke="{ICE}" '
		f'stroke-width="{3 + k * 0.8:.1f}" opacity="{0.05 + 0.012 * k:.3f}"/>'
		for k in range(1, 10)
	)
	body, lw, lh = lockup_h(C)
	s = 1.9
	lx, ly = 110, 150
	t1, _ = text_path("High-performance cryo-EM metadata I/O", 44, "SemiBold", lx, ly + lh * s + 80, FROST)
	t2, _ = text_path("STAR, XMD, SQLite, cryoSPARC to pandas, polars, Arrow", 30, "SemiBold", lx, ly + lh * s + 130, MUTED_D)
	t3, _ = text_path("github.com/gigabit-clowns/cryoglot", 22, "Medium", lx, H - 56, ICE)
	return svg(
		W, H,
		f'<rect width="{W}" height="{H}" fill="{GRAPHITE}"/>{backdrop}'
		f'<g transform="translate({lx} {ly}) scale({s})">{body}</g>{t1}{t2}{t3}',
		title="cryoglot social preview",
	)


def favicon_auto():
	"""An SVG favicon that follows the system's colour scheme."""
	light = mark_small(CTX["light"], tile=FROST)
	dark = mark_small(CTX["dark"], tile=NAVY)
	css = "<style>.d{display:none}@media (prefers-color-scheme:dark){.l{display:none}.d{display:inline}}</style>"
	return svg(32, 32, f'{css}<g class="l">{light}</g><g class="d">{dark}</g>', vb="0 0 120 120")


def brand_sheet():
	W, H = 1400, 940

	def T(s, size, x, y, fill=NAVY, weight="Regular", anchor="start"):
		return text_path(s, size, weight, x, y, fill, anchor)[0]

	out = [
		f'<rect width="{W}" height="{H}" fill="#f6f9fa"/>',
		T("cryoglot, logo system", 34, 60, 78, NAVY, "Bold"),
		T("A speech bubble holding a power spectrum: Thon rings at √k radii, thinning and fading outwards. The first «o» repeats it.", 16, 60, 108, MUTED_L),
	]
	for i, (mode, bg) in enumerate((("light", WHITE), ("dark", GRAPHITE))):
		body, lw, lh = lockup_h(CTX[mode])
		x = 60 + i * 660
		out.append(
			f'<rect x="{x}" y="140" width="620" height="230" rx="18" fill="{bg}" stroke="#dde6ea"/>'
			f'<g transform="translate({x + (620 - lw * 1.1) / 2:.1f} {255 - lh * 1.1 / 2:.1f}) scale(1.1)">{body}</g>'
		)
	y0 = 410
	out.append(T("Isotype", 18, 60, y0, NAVY, "SemiBold"))
	items = [
		(mark(CTX["light"], tile=FROST), None), (mark(CTX["dark"], tile=NAVY), None),
		(mark(CTX["light"]), WHITE), (mark(CTX["dark"]), GRAPHITE),
		(mark(CTX["black"]), WHITE), (mark(CTX["white"]), "#000000"),
	]
	for i, (m, bg) in enumerate(items):
		x = 60 + i * 150
		if bg:
			out.append(f'<rect x="{x}" y="{y0 + 20}" width="130" height="130" rx="14" fill="{bg}" stroke="#dde6ea"/>')
			out.append(f'<g transform="translate({x + 11} {y0 + 31}) scale(0.9)">{m}</g>')
		else:
			out.append(f'<g transform="translate({x} {y0 + 20}) scale(1.0833)">{m}</g>')
	fx = 60 + 6 * 150 + 20
	out.append(T("Favicon (≤ 32 px)", 18, fx, y0, NAVY, "SemiBold"))
	for i, s in enumerate((64, 32, 16)):
		dx = (0, 80, 126)[i]
		out.append(f'<g transform="translate({fx + dx} {y0 + 20 + (64 - s)}) scale({s / 120:.4f})">{mark_small(CTX["light"], tile=FROST)}</g>')
		out.append(f'<g transform="translate({fx + 200 + dx} {y0 + 20 + (64 - s)}) scale({s / 120:.4f})">{mark_small(CTX["dark"], tile=NAVY)}</g>')
	y1 = 620
	out.append(T("Palette, Frost (shared with vitrio)", 18, 60, y1, NAVY, "SemiBold"))
	swatches = [
		(NAVY, "Navy", "the disc · ink"), (ICE, "Ice", "Thon rings"), (WHITE, "White", "the centre"),
		(FROST, "Frost", "tile · ink on dark"), (GRAPHITE, "Graphite", "dark backgrounds"),
	]
	for i, (c, n, u) in enumerate(swatches):
		x = 60 + i * 215
		out.append(f'<rect x="{x}" y="{y1 + 20}" width="195" height="90" rx="12" fill="{c}" stroke="#d3dde2"/>')
		out.append(T(n, 15, x, y1 + 134, NAVY, "SemiBold"))
		out.append(T(c.upper() + "  ·  " + u, 12.5, x, y1 + 154, MUTED_L))
	y2 = 810
	out.append(T("Usage", 18, 60, y2, NAVY, "SemiBold"))
	rules = [
		"Clear space of at least the centre-to-rim radius of the disc on every side.  Minimum size: isotype 20 px, horizontal lockup 24 px tall.",
		"Below 32 px use the favicon mark.  On photos or busy backgrounds use the tile icon.",
		"Don't recolour single rings, add effects, flip the tail, or re-set the wordmark in a typeface.",
	]
	for i, r in enumerate(rules):
		out.append(T("•  " + r, 14.5, 60, y2 + 32 + i * 26, "#33454f"))
	return svg(W, H, "".join(out), title="cryoglot logo system")


def rasters():
	"""PNG and ICO renders, for places that refuse SVG."""
	jobs = [
		("github/social-preview.svg", "social-preview-1280x640.png", 1280),
		("github/avatar.svg", "avatar-500.png", 500),
		("isotype/cryoglot-icon.svg", "apple-touch-icon-180.png", 180),
		("isotype/cryoglot-icon.svg", "icon-192.png", 192),
		("isotype/cryoglot-icon.svg", "icon-512.png", 512),
		("lockup/cryoglot-logo-horizontal.svg", "cryoglot-logo-horizontal-600.png", 600),
		("lockup/cryoglot-logo-horizontal-on-dark.svg", "cryoglot-logo-horizontal-on-dark-600.png", 600),
	]
	(KIT / "png").mkdir(exist_ok=True)
	for src, dst, width in jobs:
		(KIT / "png" / dst).write_bytes(png((KIT / src).read_text(encoding="utf-8"), width))
	light = (KIT / "favicon/favicon-light.svg").read_text(encoding="utf-8")
	sizes = [Image.open(io.BytesIO(png(light, s))) for s in (16, 32, 48)]
	sizes[-1].save(KIT / "favicon/favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)], append_images=sizes[:-1])


def main():
	global MARK_BOX
	MARK_BOX = measure(mark(CTX["black"]))
	mx, my, mw, mh = MARK_BOX
	pad = 4
	mvb = f"{mx - pad:.1f} {my - pad:.1f} {mw + 2 * pad:.1f} {mh + 2 * pad:.1f}"

	write("isotype/cryoglot-icon.svg", svg(512, 512, mark(CTX["light"], tile=FROST), vb="0 0 120 120"))
	write("isotype/cryoglot-icon-dark.svg", svg(512, 512, mark(CTX["dark"], tile=NAVY), vb="0 0 120 120"))
	for k, name in [
		("light", "cryoglot-mark"), ("dark", "cryoglot-mark-on-dark"),
		("black", "cryoglot-mark-mono-black"), ("white", "cryoglot-mark-mono-white"),
	]:
		write(f"isotype/{name}.svg", svg(round((mw + 2 * pad) * 4), round((mh + 2 * pad) * 4), mark(CTX[k]), vb=mvb))

	write("favicon/favicon.svg", favicon_auto())
	write("favicon/favicon-light.svg", svg(32, 32, mark_small(CTX["light"], tile=FROST), vb="0 0 120 120"))
	write("favicon/favicon-dark.svg", svg(32, 32, mark_small(CTX["dark"], tile=NAVY), vb="0 0 120 120"))
	write("favicon/mask-icon.svg", svg(16, 16, mark_small(CTX["black"]), vb="0 0 120 120"))

	x, y, w, h = WORD_BOX
	for k, name in [
		("light", "cryoglot-wordmark"), ("dark", "cryoglot-wordmark-on-dark"),
		("black", "cryoglot-wordmark-mono-black"), ("white", "cryoglot-wordmark-mono-white"),
	]:
		write(f"wordmark/{name}.svg", svg(round(w * 2), round(h * 2), wordmark(CTX[k]), vb=f"{x} {y} {w} {h}"))

	for k, suffix in [("light", ""), ("dark", "-on-dark"), ("black", "-mono-black"), ("white", "-mono-white")]:
		body, W, H = lockup_h(CTX[k], pad=6)
		write(f"lockup/cryoglot-logo-horizontal{suffix}.svg", svg(round(W * 2), round(H * 2), body, vb=f"0 0 {W:.2f} {H:.2f}"))
		body, W, H = lockup_v(CTX[k], pad=6)
		write(f"lockup/cryoglot-logo-stacked{suffix}.svg", svg(round(W * 2), round(H * 2), body, vb=f"0 0 {W:.2f} {H:.2f}"))

	write("github/readme-banner-light.svg", banner("light"))
	write("github/readme-banner-dark.svg", banner("dark"))
	write("github/social-preview.svg", social())
	write("github/avatar.svg", svg(500, 500, f'<rect width="120" height="120" fill="{FROST}"/><g transform="translate(12 12) scale(0.8)">{mark(CTX["light"])}</g>', vb="0 0 120 120"))
	write("cryoglot-brand-sheet.svg", brand_sheet())
	rasters()
	print("mark box", MARK_BOX)


if __name__ == "__main__":
	main()
