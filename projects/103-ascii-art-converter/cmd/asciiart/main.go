// Command asciiart converts PNG, JPEG or GIF images (or built-in demo
// scenes) into ASCII art, optionally coloured with ANSI escapes or HTML.
//
//	asciiart -w 100 -color truecolor photo.jpg
//	asciiart -demo sphere -ramp blocks -invert
//	asciiart -html out.html photo.png
package main

import (
	"errors"
	"flag"
	"fmt"
	"image"
	_ "image/gif" // register decoders with image.Decode
	_ "image/jpeg"
	_ "image/png"
	"io"
	"os"
	"strings"

	"github.com/abubakaromar18/cs-projects/projects/103-ascii-art-converter/internal/ascii"
	"github.com/abubakaromar18/cs-projects/projects/103-ascii-art-converter/internal/demo"
)

func main() {
	if err := run(os.Args[1:], os.Stdin, os.Stdout, os.Stderr); err != nil {
		if !errors.Is(err, flag.ErrHelp) {
			fmt.Fprintln(os.Stderr, "asciiart:", err)
		}
		os.Exit(2)
	}
}

// run is main without the process-level side effects, so tests can drive it.
func run(args []string, stdin io.Reader, stdout, stderr io.Writer) error {
	fs := flag.NewFlagSet("asciiart", flag.ContinueOnError)
	fs.SetOutput(stderr)
	opts := ascii.DefaultOptions()
	fs.IntVar(&opts.Cols, "w", opts.Cols, "output width in characters")
	fs.Float64Var(&opts.CharAspect, "aspect", opts.CharAspect, "character cell height/width ratio")
	rampName := fs.String("ramp", "standard", "glyph ramp: "+strings.Join(ascii.RampNames, "|")+" or a literal string (dark→light)")
	fs.BoolVar(&opts.Invert, "invert", false, "invert brightness (use on dark terminals)")
	fs.BoolVar(&opts.Dither, "dither", false, "apply Floyd–Steinberg dithering")
	fs.Float64Var(&opts.Gamma, "gamma", 1.0, "gamma curve (<1 brightens, >1 darkens)")
	fs.Float64Var(&opts.Contrast, "contrast", 1.0, "contrast multiplier")
	colorFlag := fs.String("color", "none", "colour output: none|256|truecolor")
	htmlOut := fs.String("html", "", "write a coloured HTML page to this file instead of stdout")
	demoName := fs.String("demo", "", "render a built-in scene: "+strings.Join(demo.Names, "|"))
	fs.Usage = func() {
		fmt.Fprintln(stderr, "usage: asciiart [flags] <image.png|jpg|gif|->")
		fs.PrintDefaults()
	}
	if err := fs.Parse(args); err != nil {
		return err
	}

	ramp, err := ascii.LookupRamp(*rampName)
	if err != nil {
		return err
	}
	opts.Ramp = ramp
	mode, err := ascii.ParseColorMode(*colorFlag)
	if err != nil {
		return err
	}
	if opts.Cols < 1 {
		return fmt.Errorf("-w must be positive")
	}

	img, title, err := loadImage(fs.Args(), *demoName, stdin)
	if err != nil {
		return err
	}
	art := ascii.Convert(img, opts)

	if *htmlOut != "" {
		f, err := os.Create(*htmlOut)
		if err != nil {
			return err
		}
		if err := art.WriteHTML(f, title); err != nil {
			f.Close()
			return err
		}
		return f.Close()
	}
	return art.WriteText(stdout, mode)
}

// loadImage picks the input source: a demo scene, stdin ("-"), or a file.
func loadImage(args []string, demoName string, stdin io.Reader) (image.Image, string, error) {
	if demoName != "" {
		img, err := demo.Generate(demoName, 400, 300)
		return img, "demo: " + demoName, err
	}
	if len(args) != 1 {
		return nil, "", fmt.Errorf("expected exactly one image path (or -demo NAME); try -h")
	}
	var r io.Reader = stdin
	if args[0] != "-" {
		f, err := os.Open(args[0])
		if err != nil {
			return nil, "", err
		}
		defer f.Close()
		r = f
	}
	img, format, err := image.Decode(r)
	if err != nil {
		return nil, "", fmt.Errorf("decode %s: %w", args[0], err)
	}
	_ = format
	return img, args[0], nil
}
