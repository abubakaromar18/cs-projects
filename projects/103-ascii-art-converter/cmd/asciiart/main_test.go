package main

import (
	"bytes"
	"image"
	"image/color"
	"image/png"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestRunDemo(t *testing.T) {
	var out, errb bytes.Buffer
	if err := run([]string{"-demo", "sphere", "-w", "40"}, nil, &out, &errb); err != nil {
		t.Fatalf("run: %v (%s)", err, errb.String())
	}
	lines := strings.Split(strings.TrimRight(out.String(), "\n"), "\n")
	if len(lines) != 15 { // 400x300 at 40 cols, aspect 2 → 15 rows
		t.Errorf("got %d lines", len(lines))
	}
	for _, l := range lines {
		if n := len([]rune(l)); n != 40 {
			t.Fatalf("line width %d: %q", n, l)
		}
	}
	if !strings.ContainsAny(out.String(), "@%#") {
		t.Error("sphere should contain dense glyphs")
	}
}

func TestRunPNGFileAndStdin(t *testing.T) {
	img := image.NewRGBA(image.Rect(0, 0, 20, 20))
	for y := 0; y < 20; y++ {
		for x := 0; x < 20; x++ {
			if x < 10 {
				img.Set(x, y, color.Black)
			} else {
				img.Set(x, y, color.White)
			}
		}
	}
	var pngBuf bytes.Buffer
	if err := png.Encode(&pngBuf, img); err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(t.TempDir(), "half.png")
	if err := os.WriteFile(path, pngBuf.Bytes(), 0o644); err != nil {
		t.Fatal(err)
	}

	var fromFile, fromStdin bytes.Buffer
	if err := run([]string{"-w", "4", path}, nil, &fromFile, &bytes.Buffer{}); err != nil {
		t.Fatal(err)
	}
	if !strings.HasPrefix(fromFile.String(), "@@  \n") {
		t.Errorf("file output = %q", fromFile.String())
	}
	if err := run([]string{"-w", "4", "-"}, bytes.NewReader(pngBuf.Bytes()), &fromStdin, &bytes.Buffer{}); err != nil {
		t.Fatal(err)
	}
	if fromFile.String() != fromStdin.String() {
		t.Error("stdin and file outputs differ")
	}
}

func TestRunHTML(t *testing.T) {
	path := filepath.Join(t.TempDir(), "out.html")
	if err := run([]string{"-demo", "sunset", "-w", "30", "-html", path}, nil, &bytes.Buffer{}, &bytes.Buffer{}); err != nil {
		t.Fatal(err)
	}
	b, err := os.ReadFile(path)
	if err != nil {
		t.Fatal(err)
	}
	if !strings.HasPrefix(string(b), "<!doctype html>") || !strings.Contains(string(b), "<span style=\"color:#") {
		t.Error("HTML output malformed")
	}
}

func TestRunErrors(t *testing.T) {
	for _, args := range [][]string{
		{},                // no input
		{"-demo", "nope"}, // bad demo
		{"-color", "x", "-demo", "sphere"},
		{"-ramp", "x", "-demo", "sphere"},
		{"-w", "0", "-demo", "sphere"},
		{"/no/such/file.png"},
	} {
		if err := run(args, nil, &bytes.Buffer{}, &bytes.Buffer{}); err == nil {
			t.Errorf("run(%q) should fail", args)
		}
	}
}
