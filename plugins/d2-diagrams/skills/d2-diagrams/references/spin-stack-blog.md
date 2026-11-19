# The spin-stack blog

What a D2 figure has to fit there, and what was tried. Kept so the next iteration starts here,
not from scratch.

## Constraints

- **Where it shows.** `src/components/Figure.astro`: a light panel in both themes, up to 60rem
  wide (about 960 px on a desktop), the screen's width on a phone, with a link to the SVG at full
  size. The hand-drawn figures are 1280 units wide, so they show at about 0.75.
- **What else renders it.** `scripts/social-images.mjs` turns every diagram into a PNG for X and
  LinkedIn with sharp (librsvg): fonts embedded by D2 are not used there, and Markdown labels are
  cut.
- **Font.** IBM Plex Sans and Mono. The repository converts the @fontsource WOFF files to TTF with
  `scripts/woff2ttf.mjs` (the Dockerfile does this for sharp); the same TTFs feed D2's `--font-*`.
- **Palette.** `scripts/diagrams/svg.mjs`, `c`: ink `#292722`, muted `#6E6A64`, border `#DDD8CE`,
  strong `#9B9388`, surface `#F3F0E9`, accent `#B84E2E` (fill `#F4D9CB`, text `#853B27`), ok
  `#39785A` (fill `#E7F5EE`), warn `#8A5A17` (fill `#FBF3E2`), white `#FFFDF9`. Its comment says it
  is spin-stack/brand's light theme, but brand's `palette.toml` is navy and cyan: which one the blog
  wants is an open question for the author.
- **Taste.** The blog's `CLAUDE.md`: figures are meant to be enjoyed by a reader who is not a Linux
  maintainer, never boxes of text that repeat the prose; the author found an early diagram (`kit`)
  cold. Text on a figure is real: names and claims from the post.

## Icons that may be used

- AWS Architecture Icons, the package spin-stack/ami pins in `versions.yaml`
  (`aws-architecture-icons`, version `07312026.5846e92413caa21490223536cc97f1269e44fa92`, sha256
  `d2d166c453526471749d520e0db022c459abef759d2946cf2dd1d1c992dc6526`). AWS's terms allow them in
  diagrams of what runs on AWS. Paths inside the zip, e.g.
  `Architecture-Service-Icons_07312026/Arch_Compute/48/Arch_Amazon-EC2_48.svg`,
  `Architecture-Service-Icons_07312026/Arch_Security-Identity/48/Arch_AWS-Key-Management-Service_48.svg`.
- simple-icons 16.36.0 (CC0), also pinned in ami: `icons/github.svg` and other brands. It has no
  Sigstore icon.

## Tried, for "What protects an installation, and who checks it"

The figure in `where-every-binary-came-from.mdx`: two zones (built in GitHub; runs in your AWS
account), five steps, checks on the hand-offs, a daily question. The hand-drawn version is
`scripts/diagrams/supply-chain.mjs`, 1280×780.

| variant | result | verdict |
|---|---|---|
| D2, ELK, `direction: right` at the root | one row, 1280 wide but tiny; everything in a line | too wide, unreadable |
| D2, ELK, root `down`, containers `right` | containers' direction ignored (ELK is global only): 1280×3424 | dropped |
| D2, ELK, icons centred | boxes grew around the icons, empty space | use `icon.near` |
| D2, TALA, root `down`, containers `right`, `icon.near: top-left` | zones horizontal, good routing, 1918×1052, empty quadrants | best D2 so far, too wide for the column |
| same, font-size 22/24 | 2988×1348: the drawing grows with the type | no gain |
| D2, `--sketch` | hand-drawn strokes, hatched containers; warm | liked the look more than the clean one |
| D2, Markdown labels for bold titles | librsvg cut them | dropped for PNG output |
| hand SVG + roughjs strokes (seeded), hatched zones, AWS/GitHub icons | layout kept, reads well in librsvg | the author did not like it |

Commands that produced them are in `scripts/render.sh` (engine, sketch, fonts); the TALA variant is
`examples/supply-chain.d2`.

## Where to pick up

- Make the AWS zone a grid (`grid-columns`) so its layout is fixed and compact, and keep TALA for
  the routing between zones.
- Fewer words per box: a title and one line, the rest in the post, or in a note beside the box
  (`near`, TALA), the way the D2 site's examples do.
- Restyle with the verified recipe ("A look that reads well" in `d2-0.9.md`): no borders, shadows on
  the main steps, tinted pills for checks and keys. The author liked how the D2 site's TALA
  examples look (d2lang.com/examples/tala).
- Try a theme (`Earth Tones` 103, `Origami` 302, `Terminal` 300) with `theme-overrides` from the
  palette, instead of styling every class by hand.
- Decide the palette first (blog's warm one or brand's navy and cyan).
- Compare each variant with the hand-drawn figure at the column's real width, not at full size.
