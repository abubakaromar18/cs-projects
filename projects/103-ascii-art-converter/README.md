# 103 · ASCII Art Converter (Go)

A command-line tool that turns PNG, JPEG and GIF images into ASCII art —
plain text, ANSI-coloured terminal output (256-colour or 24-bit truecolor),
or a standalone coloured HTML page. Uses only the Go standard library.

```
$ asciiart -demo sphere -w 48 -invert -ramp blocks
                  ░░░░░░░░░░░░
            ░░▒▒▓▓▓▓▓▓▓▓▓▓▓▓▒▒▒▒▒░░░
         ░▒▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▒▒▒▒▒▒▒░░
       ░▒▓▓▓█████▓▓▓▓▓▓▓▓▓▓▓▓▒▒▒▒▒▒▒▒▒░░░
      ▒▓▓▓▓▓██▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▒▒▒▒▒▒▒▒▒▒░░░
     ▒▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▒▒▒▒▒▒▒▒▒▒▒▒░░░░
    ░▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▒▒▒▒▒▒▒▒▒▒▒▒▒░░░░░░
    ▒▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▓▒▒▒▒▒▒▒▒▒▒▒▒▒▒░░░░░░░
    ▒▒▓▓▓▓▓▓▓▓▓▓▓▓▓▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒░░░░░░░░░
    ░▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒▒░░░░░░░░░░░
```

## Key CS concepts

| Concept | Where |
|---|---|
| **Box-filter downsampling** — each character is the *average* of the pixels it covers, which prevents aliasing (thin lines don't vanish or flicker). | `internal/ascii/resample.go` |
| **Aspect-ratio correction** — terminal cells are ~2× taller than wide, so rows are scaled by `1/aspect`. | `GridSize` |
| **Perceptual luminance** — Rec. 709 weights (`0.2126 R + 0.7152 G + 0.0722 B`), not a naive RGB mean. | `RGB.Luma` |
| **Alpha compositing** — premultiplied-alpha pixels are blended over a background colour. | `composite` |
| **Quantisation** to a glyph "ramp" ordered by ink coverage, with tone mapping (contrast, gamma, invert). | `ramp.go`, `toneMap` |
| **Floyd–Steinberg error diffusion** — rounding error is pushed to unvisited neighbours (7/16, 3/16, 5/16, 1/16) so average brightness is preserved even with a 2-glyph ramp. | `FloydSteinberg` |
| **Colour-space approximation** — nearest-colour search over the xterm-256 6×6×6 cube and 24-step grey ramp. | `To256` |
| **Run-length style output** — escapes / `<span>`s are only emitted when the colour changes. | `render.go` |
| **Decoder registration** via blank imports (`_ "image/png"`) and `image.Decode`. | `cmd/asciiart/main.go` |

## Layout

```
cmd/asciiart/        CLI (flag parsing, input loading, output selection)
internal/ascii/      conversion pipeline: resample → tone map → quantise → render
internal/demo/       procedural test scenes (no binary images in the repo)
```

## Build, run, test

Requires Go 1.22+.

```sh
make build              # → bin/asciiart
make test               # go test ./...
make cover              # coverage report
make demo               # render the built-in sphere

bin/asciiart photo.jpg                       # 80 columns, plain text
bin/asciiart -w 120 -color truecolor pic.png # 24-bit colour in the terminal
bin/asciiart -color 256 -invert pic.png      # for dark terminals w/o truecolor
bin/asciiart -dither -ramp binary pic.png    # 2-glyph dithered output
bin/asciiart -ramp '#o. ' pic.png            # custom ramp (dark → light)
bin/asciiart -html out.html pic.png          # coloured HTML page
cat pic.gif | bin/asciiart -                 # read from stdin
bin/asciiart -demo sunset -w 44              # demo scenes: sphere|gradient|rings|sunset
```

### Flags

| Flag | Default | Meaning |
|---|---|---|
| `-w` | 80 | output width in characters (never upsamples beyond 1 px/cell) |
| `-aspect` | 2.0 | character cell height ÷ width |
| `-ramp` | standard | `standard`, `detailed` (70 levels), `blocks`, `binary`, or a literal string |
| `-invert` | false | flip brightness — use on light-on-dark terminals |
| `-dither` | false | Floyd–Steinberg dithering |
| `-gamma` | 1.0 | `<1` brightens midtones, `>1` darkens |
| `-contrast` | 1.0 | stretch around mid-grey |
| `-color` | none | `none`, `256`, `truecolor` |
| `-html` | — | write an HTML file instead of stdout |
| `-demo` | — | use a generated scene instead of a file |

### Example output

```
$ asciiart -demo sunset -w 44
############################################
############################################
********************************************
++++++++++++++++++++++++++++++++++++++++++++
+++++++++++++++++=--::::--=+++++++++++++++++
+++++++++++++++=:..........:=+++++++++++++++
===============-............:===============
================-:.........:================
#%%%##%%##%%%##%%%##%%##%%%##%%##%%%##%%%##%
%%%#%%%##%%%##%%%#%%%##%%%#%%%##%%%##%%%#%%%
```

Tests cover luminance, grid sizing, averaging, alpha, sub-image origins,
ramp mapping, tone mapping, dithering (mean preservation), xterm-256
mapping, ANSI/HTML rendering and escaping, and the CLI end to end
(file, stdin, HTML, error paths).

## Possible extensions

- Edge-aware glyphs: use a Sobel filter to pick `| / - \` along edges.
- Shape matching: rasterise each glyph and choose the one with the lowest
  per-cell error, instead of brightness alone.
- Animated GIF playback in the terminal (`gif.DecodeAll` + cursor reset).
- Half-block mode (`▀` with separate fg/bg colours) for 2× vertical resolution.
- Ordered (Bayer) dithering as a faster, parallelisable alternative.
- Auto-detect terminal width and truecolor support (`$COLUMNS`, `$COLORTERM`).
