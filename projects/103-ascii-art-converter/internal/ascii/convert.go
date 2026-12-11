package ascii

import (
	"image"
	"math"
)

// Options control the conversion pipeline.
type Options struct {
	Cols       int     // output width in characters
	CharAspect float64 // terminal cell height/width (default 2.0)
	Ramp       Ramp    // glyphs dark→light
	Invert     bool    // flip brightness (for light-on-dark terminals)
	Dither     bool    // Floyd–Steinberg error diffusion over ramp levels
	Gamma      float64 // brightness curve; 1 = unchanged, <1 brightens
	Contrast   float64 // 1 = unchanged; >1 stretches around mid-grey
	Background RGB     // colour transparent pixels are composited over
}

// DefaultOptions returns sensible settings for an 80-column terminal.
func DefaultOptions() Options {
	return Options{
		Cols:       80,
		CharAspect: 2.0,
		Ramp:       Ramps["standard"],
		Gamma:      1.0,
		Contrast:   1.0,
		Background: RGB{255, 255, 255},
	}
}

// Cell is one character of output plus the average colour of the image
// region it stands for.
type Cell struct {
	Char  rune
	Color RGB
}

// Art is the converted picture: Rows × Cols cells.
type Art struct {
	Cols, Rows int
	Cells      [][]Cell
}

// Convert runs the full pipeline: downsample → tone-map → quantise to glyphs.
func Convert(img image.Image, o Options) Art {
	if o.Ramp == nil {
		o.Ramp = Ramps["standard"]
	}
	if o.Gamma <= 0 {
		o.Gamma = 1
	}
	if o.Contrast <= 0 {
		o.Contrast = 1
	}
	b := img.Bounds()
	cols, rows := GridSize(b.Dx(), b.Dy(), o.Cols, o.CharAspect)
	pix := Downsample(img, cols, rows, o.Background)

	// 1. Tone-map each cell's luminance into [0,1].
	lum := make([][]float64, rows)
	for r := range pix {
		lum[r] = make([]float64, cols)
		for c, px := range pix[r] {
			lum[r][c] = toneMap(px.Luma(), o)
		}
	}

	// 2. Quantise to ramp indices, optionally diffusing error.
	var idx [][]int
	if o.Dither {
		idx = FloydSteinberg(lum, o.Ramp.Levels())
	} else {
		idx = make([][]int, rows)
		for r := range lum {
			idx[r] = make([]int, cols)
			for c, v := range lum[r] {
				idx[r][c] = o.Ramp.Index(v)
			}
		}
	}

	art := Art{Cols: cols, Rows: rows, Cells: make([][]Cell, rows)}
	for r := 0; r < rows; r++ {
		art.Cells[r] = make([]Cell, cols)
		for c := 0; c < cols; c++ {
			art.Cells[r][c] = Cell{Char: o.Ramp[idx[r][c]], Color: pix[r][c]}
		}
	}
	return art
}

// toneMap applies contrast, gamma and inversion to a luminance value.
func toneMap(l float64, o Options) float64 {
	l = (l-0.5)*o.Contrast + 0.5
	l = math.Max(0, math.Min(1, l))
	if o.Gamma != 1 {
		l = math.Pow(l, o.Gamma)
	}
	if o.Invert {
		l = 1 - l
	}
	return l
}

// FloydSteinberg quantises a luminance field to `levels` evenly spaced
// steps, pushing each cell's rounding error onto its unvisited neighbours
// with the classic weights (X is the current cell, scanning left→right):
// right gets 7/16, below-left 3/16, below 5/16, below-right 1/16.
// The local average brightness is preserved, so smooth gradients come out
// as a texture of mixed glyphs rather than hard bands. The input is not
// modified.
func FloydSteinberg(lum [][]float64, levels int) [][]int {
	rows := len(lum)
	if rows == 0 || levels < 2 {
		return make([][]int, rows)
	}
	cols := len(lum[0])
	work := make([][]float64, rows)
	for r := range lum {
		work[r] = append([]float64(nil), lum[r]...)
	}
	step := 1.0 / float64(levels-1)
	out := make([][]int, rows)
	for r := 0; r < rows; r++ {
		out[r] = make([]int, cols)
		for c := 0; c < cols; c++ {
			old := math.Max(0, math.Min(1, work[r][c]))
			i := int(old/step + 0.5)
			out[r][c] = i
			err := old - float64(i)*step
			spread := func(rr, cc int, w float64) {
				if rr < rows && cc >= 0 && cc < cols {
					work[rr][cc] += err * w
				}
			}
			spread(r, c+1, 7.0/16)
			spread(r+1, c-1, 3.0/16)
			spread(r+1, c, 5.0/16)
			spread(r+1, c+1, 1.0/16)
		}
	}
	return out
}
