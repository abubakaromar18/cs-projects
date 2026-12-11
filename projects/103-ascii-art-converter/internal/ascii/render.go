package ascii

import (
	"fmt"
	"html"
	"io"
	"strings"
)

// ColorMode selects how (or whether) cell colours are emitted.
type ColorMode int

const (
	ColorNone      ColorMode = iota // plain text
	ColorANSI256                    // xterm 256-colour palette (wide support)
	ColorTrueColor                  // 24-bit "\x1b[38;2;r;g;bm" escapes
)

// ParseColorMode maps a CLI flag value to a ColorMode.
func ParseColorMode(s string) (ColorMode, error) {
	switch strings.ToLower(s) {
	case "", "none", "off":
		return ColorNone, nil
	case "256", "ansi256":
		return ColorANSI256, nil
	case "true", "truecolor", "24bit", "rgb":
		return ColorTrueColor, nil
	}
	return ColorNone, fmt.Errorf("unknown color mode %q (none|256|truecolor)", s)
}

// String renders the art as plain text, one line per row.
func (a Art) String() string {
	var sb strings.Builder
	_ = a.WriteText(&sb, ColorNone)
	return sb.String()
}

// WriteText writes the art to w using the requested colour mode. Escape
// codes are only emitted when the colour changes from the previous cell,
// which keeps output size down for large flat regions.
func (a Art) WriteText(w io.Writer, mode ColorMode) error {
	var sb strings.Builder
	for _, row := range a.Cells {
		last := ""
		for _, cell := range row {
			if mode != ColorNone {
				code := escape(cell.Color, mode)
				if code != last {
					sb.WriteString(code)
					last = code
				}
			}
			sb.WriteRune(cell.Char)
		}
		if mode != ColorNone {
			sb.WriteString("\x1b[0m") // reset at end of every line
		}
		sb.WriteByte('\n')
	}
	_, err := io.WriteString(w, sb.String())
	return err
}

func escape(c RGB, mode ColorMode) string {
	if mode == ColorTrueColor {
		return fmt.Sprintf("\x1b[38;2;%d;%d;%dm", c.R, c.G, c.B)
	}
	return fmt.Sprintf("\x1b[38;5;%dm", To256(c))
}

// To256 maps an RGB colour to the nearest xterm-256 palette index.
// The palette has a 6×6×6 colour cube (16–231) and a 24-step grey ramp
// (232–255); we compute the best candidate from each and keep whichever
// is closer in (squared) Euclidean RGB distance.
func To256(c RGB) int {
	cubeLevels := [6]int{0, 95, 135, 175, 215, 255}
	nearest := func(v uint8) int {
		best, bd := 0, 1<<30
		for i, l := range cubeLevels {
			d := int(v) - l
			if d < 0 {
				d = -d
			}
			if d < bd {
				best, bd = i, d
			}
		}
		return best
	}
	ri, gi, bi := nearest(c.R), nearest(c.G), nearest(c.B)
	cube := RGB{uint8(cubeLevels[ri]), uint8(cubeLevels[gi]), uint8(cubeLevels[bi])}
	cubeIdx := 16 + 36*ri + 6*gi + bi

	avg := (int(c.R) + int(c.G) + int(c.B)) / 3
	gi2 := (avg - 8 + 5) / 10 // grey levels are 8, 18, …, 238
	if gi2 < 0 {
		gi2 = 0
	} else if gi2 > 23 {
		gi2 = 23
	}
	gv := uint8(8 + 10*gi2)
	grey := RGB{gv, gv, gv}

	if dist2(c, grey) < dist2(c, cube) {
		return 232 + gi2
	}
	return cubeIdx
}

func dist2(a, b RGB) int {
	dr, dg, db := int(a.R)-int(b.R), int(a.G)-int(b.G), int(a.B)-int(b.B)
	return dr*dr + dg*dg + db*db
}

// WriteHTML emits a standalone HTML page with each run of same-coloured
// glyphs wrapped in a <span>. Useful for sharing colour output.
func (a Art) WriteHTML(w io.Writer, title string) error {
	var sb strings.Builder
	sb.WriteString("<!doctype html>\n<html><head><meta charset=\"utf-8\"><title>")
	sb.WriteString(html.EscapeString(title))
	sb.WriteString("</title>\n<style>body{background:#111;margin:1rem}" +
		"pre{font:10px/1.0 monospace;letter-spacing:0}</style></head><body><pre>")
	for _, row := range a.Cells {
		i := 0
		for i < len(row) {
			j := i
			for j < len(row) && row[j].Color == row[i].Color {
				j++
			}
			var run strings.Builder
			for _, cell := range row[i:j] {
				run.WriteRune(cell.Char)
			}
			c := row[i].Color
			fmt.Fprintf(&sb, "<span style=\"color:#%02x%02x%02x\">%s</span>",
				c.R, c.G, c.B, html.EscapeString(run.String()))
			i = j
		}
		sb.WriteByte('\n')
	}
	sb.WriteString("</pre></body></html>\n")
	_, err := io.WriteString(w, sb.String())
	return err
}
