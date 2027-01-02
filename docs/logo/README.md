# cryoglot: logo kit

A speech bubble holding a power spectrum: a dark disc whose Thon rings, at radii growing as √k, thin and fade outwards around a bright centre. The first «o» of the wordmark repeats it. It shares vitrio's Frost palette and stroke wordmark.

Everything is plain SVG with no font dependency: the wordmark is built from strokes and the text is outlined. The rings of the one-colour marks are real knock-outs, so those work on any background.

## What's inside

| Folder | Files | Use for |
|---|---|---|
| `isotype/` | `cryoglot-icon.svg` (Frost tile), `cryoglot-icon-dark.svg` | App icon, avatars, the Rust reference |
| | `cryoglot-mark.svg`, `cryoglot-mark-on-dark.svg` | Transparent mark on light / dark |
| | `cryoglot-mark-mono-black.svg`, `-mono-white.svg` | One colour: print, stickers |
| `wordmark/` | `cryoglot-wordmark*.svg` | Name only (light, on-dark, mono) |
| `lockup/` | `cryoglot-logo-horizontal*.svg` | **Primary logo.** README, docs header, slides |
| | `cryoglot-logo-stacked*.svg` | Square-ish spaces, title slides, posters |
| `favicon/` | `favicon.svg` (follows the system's light/dark), `favicon.ico` (16/32/48), `favicon-light/dark.svg`, `mask-icon.svg` | Browser tabs, the docs site |
| `github/` | `readme-banner-light/dark.svg` (1280×320) | README header |
| | `social-preview.svg` (1280×640), `avatar.svg` | Repository social card, avatar |
| `png/` | Social preview, avatar, touch and PWA icons, 600 px lockups | Places that refuse SVG |
| `source/generate.py` | Generator | Re-run to change anything |

**GitHub social preview:** Settings → General → Social preview, upload `png/social-preview-1280x640.png`. GitHub takes only PNG or JPG there.

## Palette: Frost

| Name | Hex | Role |
|---|---|---|
| Navy | `#0E1A22` | The disc, ink |
| Ice | `#8FE3F5` | Thon rings |
| White | `#FFFFFF` | The centre |
| Frost | `#E9F5F9` | Light tile, ink on dark, the bubble's rim on dark |
| Graphite | `#1E2327` | Dark backgrounds |

## Usage rules

- Keep clear space of at least the disc's radius on every side.
- Minimum sizes: isotype 20 px; horizontal lockup 24 px tall. Below 32 px, use the favicon mark, which has four rings.
- Don't recolour single rings, add shadows or effects, flip the tail, or re-set the wordmark in a typeface.

## Regenerating

```sh
pip install fonttools pillow resvg-py
CRYOGLOT_FONT_DIR=/path/to/inter/otf python docs/logo/source/generate.py
```

It needs Inter's OTF files (`Inter-Medium.otf` and the like, from [rsms/inter](https://github.com/rsms/inter)), and overwrites the kit in place.
