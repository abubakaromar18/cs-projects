package ascii

import (
	"bytes"
	"image"
	"image/color"
	"math"
	"strings"
	"testing"
)

func solid(w, h int, c color.Color) image.Image {
	img := image.NewRGBA(image.Rect(0, 0, w, h))
	for y := 0; y < h; y++ {
		for x := 0; x < w; x++ {
			img.Set(x, y, c)
		}
	}
	return img
}

func TestLuma(t *testing.T) {
	if l := (RGB{0, 0, 0}).Luma(); l != 0 {
		t.Errorf("black luma = %v", l)
	}
	if l := (RGB{255, 255, 255}).Luma(); math.Abs(l-1) > 1e-9 {
		t.Errorf("white luma = %v", l)
	}
	if g, b := (RGB{0, 255, 0}).Luma(), (RGB{0, 0, 255}).Luma(); g <= b {
		t.Errorf("green (%v) should be brighter than blue (%v)", g, b)
	}
}

func TestGridSize(t *testing.T) {
	cases := []struct {
		w, h, cols   int
		aspect       float64
		wantC, wantR int
	}{
		{200, 100, 80, 2, 80, 20},
		{100, 100, 50, 2, 50, 25},
		{10, 10, 80, 2, 10, 5},    // never upsample
		{1000, 1, 80, 2, 80, 1},   // at least one row
		{100, 100, 50, 1, 50, 50}, // square cells
	}
	for _, c := range cases {
		gc, gr := GridSize(c.w, c.h, c.cols, c.aspect)
		if gc != c.wantC || gr != c.wantR {
			t.Errorf("GridSize(%d,%d,%d,%v) = %d,%d want %d,%d", c.w, c.h, c.cols, c.aspect, gc, gr, c.wantC, c.wantR)
		}
	}
}

func TestDownsampleAverages(t *testing.T) {
	// 2×1 image: black | white → one cell should be mid-grey.
	img := image.NewRGBA(image.Rect(0, 0, 2, 1))
	img.Set(0, 0, color.Black)
	img.Set(1, 0, color.White)
	got := Downsample(img, 1, 1, RGB{})
	if p := got[0][0]; p.R < 127 || p.R > 128 || p.R != p.G || p.G != p.B {
		t.Errorf("average = %+v, want ~128 grey", p)
	}
}

func TestDownsampleAlphaComposite(t *testing.T) {
	img := solid(4, 4, color.RGBA{0, 0, 0, 0}) // fully transparent
	got := Downsample(img, 2, 2, RGB{10, 20, 30})
	if got[1][1] != (RGB{10, 20, 30}) {
		t.Errorf("transparent pixel = %+v, want background", got[1][1])
	}
}

func TestDownsampleNonZeroOrigin(t *testing.T) {
	// SubImage keeps original coordinates; Downsample must honour Bounds().Min.
	full := image.NewRGBA(image.Rect(0, 0, 4, 4))
	for y := 0; y < 4; y++ {
		for x := 0; x < 4; x++ {
			if x >= 2 {
				full.Set(x, y, color.White)
			} else {
				full.Set(x, y, color.Black)
			}
		}
	}
	sub := full.SubImage(image.Rect(2, 0, 4, 4))
	got := Downsample(sub, 1, 1, RGB{})
	if got[0][0] != (RGB{255, 255, 255}) {
		t.Errorf("subimage avg = %+v, want white", got[0][0])
	}
}

func TestRampIndex(t *testing.T) {
	r := Ramp("@. ")
	for _, c := range []struct {
		lum  float64
		want rune
	}{{0, '@'}, {-1, '@'}, {0.5, '.'}, {1, ' '}, {2, ' '}, {0.2, '@'}, {0.8, ' '}} {
		if g := r.Glyph(c.lum); g != c.want {
			t.Errorf("Glyph(%v) = %q want %q", c.lum, g, c.want)
		}
	}
}

func TestLookupRamp(t *testing.T) {
	if r, err := LookupRamp("blocks"); err != nil || r[0] != '█' {
		t.Errorf("blocks ramp: %q %v", string(r), err)
	}
	if r, err := LookupRamp("#o "); err != nil || string(r) != "#o " {
		t.Errorf("custom ramp: %q %v", string(r), err)
	}
	if _, err := LookupRamp("x"); err == nil {
		t.Error("single-char ramp should error")
	}
}

func TestConvertSolidColours(t *testing.T) {
	o := DefaultOptions()
	o.Cols = 4
	black := Convert(solid(8, 8, color.Black), o)
	if black.Cols != 4 || black.Rows != 2 {
		t.Fatalf("size %dx%d", black.Cols, black.Rows)
	}
	if s := black.String(); s != "@@@@\n@@@@\n" {
		t.Errorf("black = %q", s)
	}
	white := Convert(solid(8, 8, color.White), o)
	if s := white.String(); s != "    \n    \n" {
		t.Errorf("white = %q", s)
	}
	o.Invert = true
	if s := Convert(solid(8, 8, color.White), o).String(); s != "@@@@\n@@@@\n" {
		t.Errorf("inverted white = %q", s)
	}
}

func TestConvertGradientMonotonic(t *testing.T) {
	img := image.NewGray(image.Rect(0, 0, 100, 10))
	for x := 0; x < 100; x++ {
		for y := 0; y < 10; y++ {
			img.SetGray(x, y, color.Gray{uint8(x * 255 / 99)})
		}
	}
	o := DefaultOptions()
	o.Cols = 20
	art := Convert(img, o)
	prev := -1
	for _, cell := range art.Cells[0] {
		i := strings.IndexRune(string(o.Ramp), cell.Char)
		if i < prev {
			t.Fatalf("ramp index decreased along a left→right brightening gradient: %s", art.String())
		}
		prev = i
	}
	if art.Cells[0][0].Char != '@' || art.Cells[0][19].Char != ' ' {
		t.Errorf("gradient endpoints wrong: %q", art.String())
	}
}

func TestContrastAndGamma(t *testing.T) {
	o := DefaultOptions()
	if v := toneMap(0.5, o); math.Abs(v-0.5) > 1e-9 {
		t.Errorf("identity tone map changed 0.5 → %v", v)
	}
	o.Contrast = 3
	if v := toneMap(0.7, o); v != 1 {
		t.Errorf("high contrast should clip 0.7 to 1, got %v", v)
	}
	o.Contrast, o.Gamma = 1, 0.5
	if v := toneMap(0.25, o); math.Abs(v-0.5) > 1e-9 {
		t.Errorf("gamma 0.5 of 0.25 = %v, want 0.5", v)
	}
}

func TestFloydSteinbergPreservesMean(t *testing.T) {
	// A flat 30% grey field quantised to 2 levels should come out ~30% "on".
	rows, cols := 40, 40
	lum := make([][]float64, rows)
	for r := range lum {
		lum[r] = make([]float64, cols)
		for c := range lum[r] {
			lum[r][c] = 0.3
		}
	}
	out := FloydSteinberg(lum, 2)
	on := 0
	for r := range out {
		for _, v := range out[r] {
			if v != 0 && v != 1 {
				t.Fatalf("level %d out of range", v)
			}
			on += v
		}
	}
	frac := float64(on) / float64(rows*cols)
	if math.Abs(frac-0.3) > 0.02 {
		t.Errorf("dithered mean = %.3f, want ≈0.30", frac)
	}
	if lum[0][0] != 0.3 {
		t.Error("FloydSteinberg mutated its input")
	}
	// Without dithering, everything would round to 0 — dithering must differ.
	if on == 0 {
		t.Error("dithering produced no 'on' cells")
	}
}

func TestTo256(t *testing.T) {
	cases := map[RGB]int{
		{0, 0, 0}:       16,  // cube black
		{255, 255, 255}: 231, // cube white
		{255, 0, 0}:     196,
		{0, 0, 255}:     21,
		{128, 128, 128}: 244, // grey ramp beats cube
	}
	for c, want := range cases {
		if got := To256(c); got != want {
			t.Errorf("To256(%v) = %d want %d", c, got, want)
		}
	}
}

func TestWriteTextColorModes(t *testing.T) {
	o := DefaultOptions()
	o.Cols = 3
	art := Convert(solid(6, 6, color.RGBA{255, 0, 0, 255}), o)

	var tc bytes.Buffer
	if err := art.WriteText(&tc, ColorTrueColor); err != nil {
		t.Fatal(err)
	}
	s := tc.String()
	if !strings.Contains(s, "\x1b[38;2;255;0;0m") || !strings.HasSuffix(s, "\x1b[0m\n") {
		t.Errorf("truecolor output = %q", s)
	}
	// Same colour across a row → escape emitted only once per line.
	if n := strings.Count(s, "\x1b[38;2;"); n != art.Rows {
		t.Errorf("expected %d colour escapes (one per row), got %d", art.Rows, n)
	}

	var c256 bytes.Buffer
	_ = art.WriteText(&c256, ColorANSI256)
	if !strings.Contains(c256.String(), "\x1b[38;5;196m") {
		t.Errorf("256 output = %q", c256.String())
	}
}

func TestParseColorMode(t *testing.T) {
	for in, want := range map[string]ColorMode{"none": ColorNone, "256": ColorANSI256, "truecolor": ColorTrueColor, "RGB": ColorTrueColor} {
		if got, err := ParseColorMode(in); err != nil || got != want {
			t.Errorf("ParseColorMode(%q) = %v,%v", in, got, err)
		}
	}
	if _, err := ParseColorMode("rainbow"); err == nil {
		t.Error("expected error")
	}
}

func TestWriteHTMLEscapes(t *testing.T) {
	art := Art{Cols: 2, Rows: 1, Cells: [][]Cell{{{'<', RGB{1, 2, 3}}, {'&', RGB{1, 2, 3}}}}}
	var buf bytes.Buffer
	if err := art.WriteHTML(&buf, "a<b"); err != nil {
		t.Fatal(err)
	}
	h := buf.String()
	for _, want := range []string{"<title>a&lt;b</title>", `<span style="color:#010203">&lt;&amp;</span>`} {
		if !strings.Contains(h, want) {
			t.Errorf("HTML missing %q:\n%s", want, h)
		}
	}
}
