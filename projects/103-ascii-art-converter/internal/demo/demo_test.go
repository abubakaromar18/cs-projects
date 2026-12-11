package demo

import "testing"

func TestGenerateAll(t *testing.T) {
	for _, name := range Names {
		img, err := Generate(name, 64, 48)
		if err != nil {
			t.Fatalf("%s: %v", name, err)
		}
		if b := img.Bounds(); b.Dx() != 64 || b.Dy() != 48 {
			t.Errorf("%s: bounds %v", name, b)
		}
	}
	if _, err := Generate("missing", 10, 10); err == nil {
		t.Error("unknown scene should error")
	}
}

func TestGradientIncreases(t *testing.T) {
	img, _ := Generate("gradient", 50, 2)
	r0, _, _, _ := img.At(0, 0).RGBA()
	r1, _, _, _ := img.At(49, 0).RGBA()
	if r0 >= r1 {
		t.Errorf("gradient should brighten left→right: %d >= %d", r0, r1)
	}
}
