package ascii

import "fmt"

// A Ramp is an ordered list of glyphs from "darkest ink" (most visual
// coverage) to "lightest" (least coverage). On a dark terminal background
// the meaning flips, which is what Options.Invert handles.
type Ramp []rune

// Built-in ramps. "standard" is Paul Bourke's classic 10-level ramp;
// "detailed" is his 70-level one; "blocks" uses Unicode shade characters.
var Ramps = map[string]Ramp{
	"standard": Ramp("@%#*+=-:. "),
	"detailed": Ramp("$@B%8&WM#*oahkbdpqwmZO0QLCJUYXzcvunxrjft/\\|()1{}[]?-_+~<>i!lI;:,\"^`'. "),
	"blocks":   Ramp("█▓▒░ "),
	"binary":   Ramp("# "),
}

// RampNames lists the built-in ramps in a stable order (for help text).
var RampNames = []string{"standard", "detailed", "blocks", "binary"}

// LookupRamp returns a named ramp, or treats the name as a literal custom
// ramp if it is not a built-in (e.g. "-ramp '#o. '").
func LookupRamp(name string) (Ramp, error) {
	if r, ok := Ramps[name]; ok {
		return r, nil
	}
	r := Ramp(name)
	if len(r) < 2 {
		return nil, fmt.Errorf("ramp %q: need at least 2 characters", name)
	}
	return r, nil
}

// Levels is the number of distinct brightness steps the ramp can express.
func (r Ramp) Levels() int { return len(r) }

// Index maps brightness in [0,1] (0 = black, 1 = white) to a ramp index.
// Black maps to index 0 (densest glyph) and white to the last glyph.
func (r Ramp) Index(lum float64) int {
	if lum < 0 {
		lum = 0
	} else if lum > 1 {
		lum = 1
	}
	i := int(lum*float64(len(r)-1) + 0.5) // round to nearest level
	return i
}

// Glyph is shorthand for r[r.Index(lum)].
func (r Ramp) Glyph(lum float64) rune { return r[r.Index(lum)] }
