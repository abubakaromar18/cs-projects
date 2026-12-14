package counter

import (
	"strings"
	"testing"

	"github.com/abubakaromar18/cs-projects/projects/110-static-code-line-counter/internal/lang"
)

func TestCount(t *testing.T) {
	tests := []struct {
		name, lang, src string
		want            Stats
	}{
		{"empty file", "Go", "", Stats{}},
		{"blank lines", "Go", "\n   \n\t\n", Stats{Blank: 3}},
		{"line comment", "Go", "// hi\nx := 1\n", Stats{Comment: 1, Code: 1}},
		{"trailing comment is code", "Go", "x := 1 // hi\n", Stats{Code: 1}},
		{"block comment over lines", "C", "/*\n * a\n\n */\nint x;\n", Stats{Blank: 1, Comment: 3, Code: 1}},
		{"code after block close", "C", "/* a\n b */ int x;\n", Stats{Comment: 1, Code: 1}},
		{"code before block open", "C", "int x; /* a\n b */\n", Stats{Comment: 1, Code: 1}},
		{"comment marker in string", "Go", "s := \"// no\"\n", Stats{Code: 1}},
		{"block marker in string", "C", "char *s = \"/*\";\nint y;\n", Stats{Code: 2}},
		{"escaped quote in string", "C", "s = \"a\\\" // still string\";\n// real\n", Stats{Comment: 1, Code: 1}},
		{"go raw string multiline", "Go", "s := `\n// inside raw\n`\n// out\n", Stats{Code: 3, Comment: 1}},
		{"js template literal", "JavaScript", "const s = `\n/* not a comment */\n`;\n", Stats{Code: 3}},
		{"unterminated string resets", "C", "char c = '\n// comment\n", Stats{Code: 1, Comment: 1}},
		{"nested rust comments", "Rust", "/* a /* b */\nstill */\nfn main() {}\n", Stats{Comment: 2, Code: 1}},
		{"non-nested C comments", "C", "/* a /* b */\nint x; */\n", Stats{Comment: 1, Code: 1}},
		{"python docstring", "Python", "def f():\n    \"\"\"Doc\n    more\n    \"\"\"\n    return 1\n", Stats{Comment: 3, Code: 2}},
		{"python hash in string", "Python", "x = '#'\n# c\n", Stats{Code: 1, Comment: 1}},
		{"lua block beats line", "Lua", "--[[\nlocal x = 1\n]]\nprint(1) -- hi\n", Stats{Comment: 3, Code: 1}},
		{"html comment", "HTML", "<!-- a\nb -->\n<p>hi</p>\n", Stats{Comment: 2, Code: 1}},
		{"sql", "SQL", "-- q\nSELECT '--' FROM t; /* c */\n", Stats{Comment: 1, Code: 1}},
		{"haskell nested", "Haskell", "{- a {- b -} c -}\nmain = pure ()\n", Stats{Comment: 1, Code: 1}},
		{"crlf line endings", "Go", "// a\r\n\r\nx := 1\r\n", Stats{Comment: 1, Blank: 1, Code: 1}},
		{"no trailing newline", "Go", "x := 1", Stats{Code: 1}},
	}
	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			l := lang.ByName(tt.lang)
			if l == nil {
				t.Fatalf("unknown language %q", tt.lang)
			}
			got, err := Count(strings.NewReader(tt.src), l)
			if err != nil {
				t.Fatal(err)
			}
			if got != tt.want {
				t.Errorf("got %+v, want %+v", got, tt.want)
			}
		})
	}
}

func TestStatsTotalAndAdd(t *testing.T) {
	s := Stats{1, 2, 3}
	s.Add(Stats{10, 20, 30})
	if s != (Stats{11, 22, 33}) || s.Total() != 66 {
		t.Fatalf("unexpected %+v total %d", s, s.Total())
	}
}

func TestVeryLongLine(t *testing.T) {
	src := strings.Repeat("x", 1<<20) + "\n// c\n"
	got := CountBytes([]byte(src), lang.ByName("Go"))
	if got != (Stats{Code: 1, Comment: 1}) {
		t.Fatalf("got %+v", got)
	}
}

func BenchmarkCount(b *testing.B) {
	src := []byte(strings.Repeat("/* c */\nfunc f() { s := \"// x\" } // t\n\n", 1000))
	l := lang.ByName("Go")
	b.SetBytes(int64(len(src)))
	for i := 0; i < b.N; i++ {
		CountBytes(src, l)
	}
}
