package chart

import (
	"encoding/xml"
	"strings"
	"testing"
)

func TestLineDimensions(t *testing.T) {
	ys := []uint64{6, 3, 10, 5, 16, 8, 4, 2, 1}
	out := Line(ys, 40, 8, false)
	lines := strings.Split(strings.TrimRight(out, "\n"), "\n")
	if len(lines) != 8+2 { // plot rows + axis + footer
		t.Fatalf("got %d lines; want 10\n%s", len(lines), out)
	}
	// Peak (16) is the 5th sample, so the top row has exactly one block there.
	if strings.Count(lines[0], "█") != 1 {
		t.Errorf("top row should hold one peak block:\n%s", out)
	}
	if !strings.Contains(lines[0], "16") {
		t.Errorf("top label missing: %q", lines[0])
	}
}

func TestLineDownsampleKeepsPeak(t *testing.T) {
	ys := make([]uint64, 1000)
	for i := range ys {
		ys[i] = 1
	}
	ys[537] = 999
	cols := bucketMax(ys, 50)
	if len(cols) != 50 {
		t.Fatalf("len = %d", len(cols))
	}
	found := false
	for _, v := range cols {
		found = found || v == 999
	}
	if !found {
		t.Error("spike lost during downsampling")
	}
}

func TestLineEmpty(t *testing.T) {
	if Line(nil, 10, 5, true) != "" {
		t.Error("expected empty output for no data")
	}
}

func TestHistogram(t *testing.T) {
	out := Histogram([]int{1, 1, 1, 2, 5, 9, 10}, 2, 10)
	lines := strings.Split(strings.TrimRight(out, "\n"), "\n")
	if len(lines) != 2 {
		t.Fatalf("got %d bins:\n%s", len(lines), out)
	}
	if !strings.HasSuffix(lines[0], " 5") || !strings.HasSuffix(lines[1], " 2") {
		t.Errorf("unexpected counts:\n%s", out)
	}
	if strings.Count(lines[0], "■") != 10 {
		t.Errorf("largest bin should span full width:\n%s", out)
	}
}

func TestSVGIsWellFormed(t *testing.T) {
	svg := SVG([]uint64{27, 82, 41, 124, 62, 31}, "n = 27 <demo>", 600, 300, true)
	dec := xml.NewDecoder(strings.NewReader(svg))
	for {
		_, err := dec.Token()
		if err != nil {
			if err.Error() == "EOF" {
				break
			}
			t.Fatalf("invalid XML: %v\n%s", err, svg)
		}
	}
	if !strings.Contains(svg, "&lt;demo&gt;") {
		t.Error("title not escaped")
	}
	if strings.Count(strings.Split(svg, `points="`)[1], ",") != 6 {
		t.Error("expected 6 polyline points")
	}
}
