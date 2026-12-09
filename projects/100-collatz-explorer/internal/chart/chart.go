// Package chart renders simple terminal (ASCII/Unicode) and SVG charts with
// no third-party dependencies.
package chart

import (
	"fmt"
	"math"
	"strings"
)

// Line draws ys as a width×height terminal plot using block characters.
// Each column shows the maximum of the samples that fall into it, so sharp
// spikes (common in Collatz trajectories) are never averaged away. With
// logScale the y axis is log10, which makes long trajectories readable.
func Line(ys []uint64, width, height int, logScale bool) string {
	if len(ys) == 0 || width < 1 || height < 1 {
		return ""
	}
	cols := bucketMax(ys, width)
	vals := make([]float64, len(cols))
	for i, v := range cols {
		vals[i] = scale(v, logScale)
	}
	lo, hi := minMax(vals)
	if hi == lo {
		hi = lo + 1
	}

	grid := make([][]rune, height)
	for r := range grid {
		grid[r] = []rune(strings.Repeat(" ", len(vals)))
	}
	for c, v := range vals {
		// Row 0 is the top. Fill from the bottom up to the value's height.
		h := int(math.Round((v - lo) / (hi - lo) * float64(height-1)))
		for r := 0; r <= h; r++ {
			ch := '│'
			if r == h {
				ch = '█'
			}
			grid[height-1-r][c] = ch
		}
	}

	topLabel := axisLabel(hi, logScale)
	botLabel := axisLabel(lo, logScale)
	pad := max(len(topLabel), len(botLabel))
	var b strings.Builder
	for r, row := range grid {
		label := ""
		switch r {
		case 0:
			label = topLabel
		case height - 1:
			label = botLabel
		}
		fmt.Fprintf(&b, "%*s ┤%s\n", pad, label, string(row))
	}
	fmt.Fprintf(&b, "%*s └%s\n", pad, "", strings.Repeat("─", len(vals)))
	fmt.Fprintf(&b, "%*s  step 0%*s\n", pad, "", max(len(vals)-6, 1), fmt.Sprintf("%d", len(ys)-1))
	return b.String()
}

// Histogram renders a horizontal bar chart of integer samples grouped into
// the given number of equal-width bins.
func Histogram(samples []int, bins, barWidth int) string {
	if len(samples) == 0 || bins < 1 {
		return ""
	}
	lo, hi := samples[0], samples[0]
	for _, s := range samples {
		lo, hi = min(lo, s), max(hi, s)
	}
	span := hi - lo + 1
	bins = min(bins, span)
	binSize := (span + bins - 1) / bins
	counts := make([]int, bins)
	for _, s := range samples {
		counts[(s-lo)/binSize]++
	}
	maxC := 0
	for _, c := range counts {
		maxC = max(maxC, c)
	}
	var b strings.Builder
	for i, c := range counts {
		from := lo + i*binSize
		to := from + binSize - 1
		bar := int(math.Round(float64(c) / float64(maxC) * float64(barWidth)))
		if c > 0 && bar == 0 {
			bar = 1 // keep non-empty bins visible
		}
		fmt.Fprintf(&b, "%4d-%-4d │%s %d\n", from, to, strings.Repeat("■", bar), c)
	}
	return b.String()
}

// SVG renders ys as a standalone SVG polyline chart.
func SVG(ys []uint64, title string, width, height int, logScale bool) string {
	const margin = 50
	vals := make([]float64, len(ys))
	for i, v := range ys {
		vals[i] = scale(v, logScale)
	}
	lo, hi := minMax(vals)
	if hi == lo {
		hi = lo + 1
	}
	plotW := float64(width - 2*margin)
	plotH := float64(height - 2*margin)
	n := max(len(vals)-1, 1)

	var pts strings.Builder
	for i, v := range vals {
		x := margin + float64(i)/float64(n)*plotW
		y := float64(height-margin) - (v-lo)/(hi-lo)*plotH
		fmt.Fprintf(&pts, "%.1f,%.1f ", x, y)
	}

	var b strings.Builder
	fmt.Fprintf(&b, `<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" font-family="sans-serif">`+"\n", width, height, width, height)
	fmt.Fprintf(&b, `  <rect width="100%%" height="100%%" fill="#ffffff"/>`+"\n")
	fmt.Fprintf(&b, `  <text x="%d" y="28" font-size="16" fill="#222">%s</text>`+"\n", margin, escape(title))
	fmt.Fprintf(&b, `  <line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#888"/>`+"\n", margin, height-margin, width-margin, height-margin)
	fmt.Fprintf(&b, `  <line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#888"/>`+"\n", margin, margin, margin, height-margin)
	fmt.Fprintf(&b, `  <text x="%d" y="%d" font-size="11" fill="#555" text-anchor="end">%s</text>`+"\n", margin-4, margin+4, axisLabel(hi, logScale))
	fmt.Fprintf(&b, `  <text x="%d" y="%d" font-size="11" fill="#555" text-anchor="end">%s</text>`+"\n", margin-4, height-margin, axisLabel(lo, logScale))
	fmt.Fprintf(&b, `  <text x="%d" y="%d" font-size="11" fill="#555" text-anchor="end">step %d</text>`+"\n", width-margin, height-margin+16, len(ys)-1)
	fmt.Fprintf(&b, `  <polyline fill="none" stroke="#2563eb" stroke-width="1.5" points="%s"/>`+"\n", strings.TrimSpace(pts.String()))
	b.WriteString("</svg>\n")
	return b.String()
}

// bucketMax downsamples ys to at most width columns, keeping each bucket's max.
func bucketMax(ys []uint64, width int) []uint64 {
	if len(ys) <= width {
		return ys
	}
	out := make([]uint64, width)
	for i := range out {
		from := i * len(ys) / width
		to := (i + 1) * len(ys) / width
		m := ys[from]
		for _, v := range ys[from:to] {
			m = max(m, v)
		}
		out[i] = m
	}
	return out
}

func scale(v uint64, logScale bool) float64 {
	if logScale {
		return math.Log10(float64(v))
	}
	return float64(v)
}

func axisLabel(v float64, logScale bool) string {
	if logScale {
		v = math.Pow(10, v)
	}
	switch {
	case v >= 1e9:
		return fmt.Sprintf("%.1fG", v/1e9)
	case v >= 1e6:
		return fmt.Sprintf("%.1fM", v/1e6)
	case v >= 1e4:
		return fmt.Sprintf("%.1fk", v/1e3)
	default:
		return fmt.Sprintf("%.0f", v)
	}
}

func minMax(v []float64) (float64, float64) {
	lo, hi := v[0], v[0]
	for _, x := range v {
		lo, hi = math.Min(lo, x), math.Max(hi, x)
	}
	return lo, hi
}

func escape(s string) string {
	return strings.NewReplacer("&", "&amp;", "<", "&lt;", ">", "&gt;", `"`, "&quot;").Replace(s)
}
