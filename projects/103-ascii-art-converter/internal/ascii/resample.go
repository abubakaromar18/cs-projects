// Package ascii converts raster images into grids of characters,
// optionally carrying the colour of each cell so it can be rendered with
// ANSI escape codes or HTML.
package ascii

import (
	"image"
	"image/color"
)

// RGB is an sRGB, 8-bit-per-channel colour used for cells.
// Keeping our own small struct (rather than color.Color) avoids interface
// allocations in the inner loops.
type RGB struct{ R, G, B uint8 }

// Luma returns perceived brightness in [0,1] using Rec. 709 coefficients.
// Green dominates because the human eye is most sensitive to it.
func (c RGB) Luma() float64 {
	return (0.2126*float64(c.R) + 0.7152*float64(c.G) + 0.0722*float64(c.B)) / 255.0
}

// GridSize computes the output grid for an image of w×h pixels squeezed
// into `cols` columns. Terminal cells are roughly twice as tall as they
// are wide, so `charAspect` (cell height / cell width, usually ~2.0)
// is used to shrink the row count and keep the picture's proportions.
func GridSize(w, h, cols int, charAspect float64) (int, int) {
	if cols <= 0 || w <= 0 || h <= 0 {
		return 0, 0
	}
	if cols > w {
		cols = w // never upsample: one pixel per cell is the max detail
	}
	if charAspect <= 0 {
		charAspect = 2.0
	}
	rows := int(float64(h)/float64(w)*float64(cols)/charAspect + 0.5)
	if rows < 1 {
		rows = 1
	}
	return cols, rows
}

// Downsample reduces img to a cols×rows grid by box filtering: every output
// cell is the average of all source pixels whose centre falls inside it.
// Averaging (instead of picking one pixel) avoids aliasing — thin lines
// and fine textures blend into the right grey level instead of flickering
// in and out depending on where the sample lands.
//
// Alpha is composited over `bg` so transparent PNGs render predictably.
func Downsample(img image.Image, cols, rows int, bg RGB) [][]RGB {
	b := img.Bounds()
	w, h := b.Dx(), b.Dy()
	out := make([][]RGB, rows)
	if cols <= 0 || rows <= 0 || w == 0 || h == 0 {
		return out
	}
	for r := 0; r < rows; r++ {
		out[r] = make([]RGB, cols)
		y0 := r * h / rows
		y1 := (r + 1) * h / rows
		if y1 <= y0 {
			y1 = y0 + 1
		}
		for c := 0; c < cols; c++ {
			x0 := c * w / cols
			x1 := (c + 1) * w / cols
			if x1 <= x0 {
				x1 = x0 + 1
			}
			var sr, sg, sb, n float64
			for y := y0; y < y1 && y < h; y++ {
				for x := x0; x < x1 && x < w; x++ {
					pr, pg, pb := composite(img.At(b.Min.X+x, b.Min.Y+y), bg)
					sr += pr
					sg += pg
					sb += pb
					n++
				}
			}
			out[r][c] = RGB{clamp8(sr / n), clamp8(sg / n), clamp8(sb / n)}
		}
	}
	return out
}

// composite blends a (premultiplied) colour over an opaque background
// and returns 8-bit channel values as floats.
func composite(c color.Color, bg RGB) (float64, float64, float64) {
	r, g, b, a := c.RGBA() // 16-bit, alpha-premultiplied
	inv := float64(0xffff-a) / 0xffff
	return float64(r>>8) + inv*float64(bg.R),
		float64(g>>8) + inv*float64(bg.G),
		float64(b>>8) + inv*float64(bg.B)
}

func clamp8(v float64) uint8 {
	switch {
	case v <= 0:
		return 0
	case v >= 255:
		return 255
	default:
		return uint8(v + 0.5)
	}
}
