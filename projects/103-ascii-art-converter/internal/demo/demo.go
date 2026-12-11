// Package demo generates procedural test images so the converter can be
// tried (and tested) without shipping binary image files in the repo.
package demo

import (
	"fmt"
	"image"
	"image/color"
	"math"
)

// Names lists the available demo scenes.
var Names = []string{"sphere", "gradient", "rings", "sunset"}

// Generate renders the named scene at w×h pixels.
func Generate(name string, w, h int) (image.Image, error) {
	img := image.NewRGBA(image.Rect(0, 0, w, h))
	var f func(x, y float64) color.RGBA
	switch name {
	case "gradient":
		f = func(x, y float64) color.RGBA { v := uint8(x * 255); return color.RGBA{v, v, v, 255} }
	case "rings":
		f = func(x, y float64) color.RGBA {
			d := math.Hypot(x-0.5, y-0.5)
			v := uint8(127.5 + 127.5*math.Cos(d*40))
			return color.RGBA{v, uint8(255 - int(v)/2), 200, 255}
		}
	case "sunset":
		f = sunset
	case "sphere":
		f = sphere
	default:
		return nil, fmt.Errorf("unknown demo %q", name)
	}
	for y := 0; y < h; y++ {
		for x := 0; x < w; x++ {
			img.SetRGBA(x, y, f((float64(x)+0.5)/float64(w), (float64(y)+0.5)/float64(h)))
		}
	}
	return img, nil
}

// sphere is a Lambert-shaded ball lit from the upper left on a dark field.
func sphere(x, y float64) color.RGBA {
	nx, ny := (x-0.5)*2.4, (y-0.5)*2.4
	d2 := nx*nx + ny*ny
	if d2 > 1 {
		return color.RGBA{20, 20, 30, 255}
	}
	nz := math.Sqrt(1 - d2)
	lx, ly, lz := -0.5, -0.6, 0.62 // light direction (roughly unit)
	diff := math.Max(0, nx*lx+ny*ly+nz*lz)
	spec := math.Pow(diff, 40)
	r := 40 + 180*diff + 35*spec
	g := 70 + 120*diff + 65*spec
	b := 160 + 80*diff + 15*spec
	return color.RGBA{uint8(math.Min(r, 255)), uint8(math.Min(g, 255)), uint8(math.Min(b, 255)), 255}
}

// sunset: sky gradient, a sun disc and a sea band.
func sunset(x, y float64) color.RGBA {
	if y > 0.65 {
		s := 0.6 + 0.4*math.Sin(x*60+y*30)
		return color.RGBA{uint8(30 * s), uint8(60 * s), uint8(120 * s), 255}
	}
	if math.Hypot(x-0.5, (y-0.55)*1.2) < 0.15 {
		return color.RGBA{255, 220, 120, 255}
	}
	t := y / 0.65
	return color.RGBA{uint8(60 + 195*t), uint8(40 + 80*t), uint8(120 - 60*t), 255}
}
