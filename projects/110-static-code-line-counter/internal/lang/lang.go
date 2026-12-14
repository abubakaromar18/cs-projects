// Package lang holds the table of known programming languages and the rules
// used to recognise a file's language from its name, extension or shebang.
//
// Each Language also describes its comment and string syntax, which is what
// the counter package needs to classify a line as code, comment or blank.
package lang

import (
	"bytes"
	"path/filepath"
	"sort"
	"strings"
)

// Quote describes a string-literal delimiter. Comment markers that appear
// inside a string literal must not be treated as comments, so the counter
// tracks when it is inside one.
type Quote struct {
	Open, Close string
	// Escapes reports whether a backslash escapes the next character.
	Escapes bool
	// Multiline reports whether the literal may span several lines
	// (Go raw strings, JavaScript template literals, ...).
	Multiline bool
}

// Block is a pair of block-comment delimiters such as /* and */.
type Block struct {
	Open, Close string
}

// Language describes one programming language.
type Language struct {
	Name          string
	Extensions    []string // lower-case, including the leading dot
	Filenames     []string // exact base names, e.g. "Makefile"
	Interpreters  []string // names that may appear in a #! line
	LineComments  []string
	BlockComments []Block
	// NestedBlocks is true for languages where block comments nest
	// (Rust, Swift, Haskell, ...): /* a /* b */ still a comment */.
	NestedBlocks bool
	Quotes       []Quote
}

// Common quote sets shared by many languages.
var (
	cQuotes  = []Quote{{`"`, `"`, true, false}, {`'`, `'`, true, false}}
	dqOnly   = []Quote{{`"`, `"`, true, false}}
	jsQuotes = []Quote{{`"`, `"`, true, false}, {`'`, `'`, true, false}, {"`", "`", true, true}}
	cBlock   = []Block{{"/*", "*/"}}
)

// All is the built-in language table.
var All = []*Language{
	{Name: "Go", Extensions: []string{".go"}, LineComments: []string{"//"}, BlockComments: cBlock,
		Quotes: []Quote{{`"`, `"`, true, false}, {`'`, `'`, true, false}, {"`", "`", false, true}}},
	{Name: "C", Extensions: []string{".c", ".h"}, LineComments: []string{"//"}, BlockComments: cBlock, Quotes: cQuotes},
	{Name: "C++", Extensions: []string{".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx"}, LineComments: []string{"//"}, BlockComments: cBlock, Quotes: cQuotes},
	{Name: "C#", Extensions: []string{".cs"}, LineComments: []string{"//"}, BlockComments: cBlock, Quotes: cQuotes},
	{Name: "Java", Extensions: []string{".java"}, LineComments: []string{"//"}, BlockComments: cBlock, Quotes: cQuotes},
	{Name: "Kotlin", Extensions: []string{".kt", ".kts"}, LineComments: []string{"//"}, BlockComments: cBlock, NestedBlocks: true, Quotes: cQuotes},
	{Name: "Scala", Extensions: []string{".scala", ".sc"}, LineComments: []string{"//"}, BlockComments: cBlock, NestedBlocks: true, Quotes: cQuotes},
	{Name: "Swift", Extensions: []string{".swift"}, LineComments: []string{"//"}, BlockComments: cBlock, NestedBlocks: true, Quotes: dqOnly},
	{Name: "Rust", Extensions: []string{".rs"}, LineComments: []string{"//"}, BlockComments: cBlock, NestedBlocks: true, Quotes: dqOnly},
	{Name: "Dart", Extensions: []string{".dart"}, LineComments: []string{"//"}, BlockComments: cBlock, NestedBlocks: true, Quotes: cQuotes},
	{Name: "JavaScript", Extensions: []string{".js", ".mjs", ".cjs", ".jsx"}, Interpreters: []string{"node"}, LineComments: []string{"//"}, BlockComments: cBlock, Quotes: jsQuotes},
	{Name: "TypeScript", Extensions: []string{".ts", ".tsx", ".mts", ".cts"}, Interpreters: []string{"deno", "ts-node"}, LineComments: []string{"//"}, BlockComments: cBlock, Quotes: jsQuotes},
	{Name: "CSS", Extensions: []string{".css"}, BlockComments: cBlock, Quotes: cQuotes},
	{Name: "SCSS", Extensions: []string{".scss", ".sass", ".less"}, LineComments: []string{"//"}, BlockComments: cBlock, Quotes: cQuotes},
	{Name: "HTML", Extensions: []string{".html", ".htm", ".xhtml"}, BlockComments: []Block{{"<!--", "-->"}}},
	{Name: "XML", Extensions: []string{".xml", ".svg", ".xsd", ".plist"}, BlockComments: []Block{{"<!--", "-->"}}},
	{Name: "Markdown", Extensions: []string{".md", ".markdown"}, BlockComments: []Block{{"<!--", "-->"}}},
	// Python docstrings ("""...""") are counted as comments, as cloc does.
	{Name: "Python", Extensions: []string{".py", ".pyw", ".pyi"}, Interpreters: []string{"python", "python2", "python3"},
		LineComments: []string{"#"}, BlockComments: []Block{{`"""`, `"""`}, {`'''`, `'''`}}, Quotes: cQuotes},
	{Name: "Ruby", Extensions: []string{".rb", ".rake", ".gemspec"}, Filenames: []string{"Rakefile", "Gemfile"}, Interpreters: []string{"ruby"},
		LineComments: []string{"#"}, BlockComments: []Block{{"=begin", "=end"}}, Quotes: cQuotes},
	{Name: "Perl", Extensions: []string{".pl", ".pm"}, Interpreters: []string{"perl"}, LineComments: []string{"#"}, Quotes: cQuotes},
	{Name: "PHP", Extensions: []string{".php"}, Interpreters: []string{"php"}, LineComments: []string{"//", "#"}, BlockComments: cBlock, Quotes: cQuotes},
	{Name: "Shell", Extensions: []string{".sh", ".bash", ".zsh", ".ksh"}, Filenames: []string{".bashrc", ".zshrc", ".profile"},
		Interpreters: []string{"sh", "bash", "zsh", "ksh", "dash"}, LineComments: []string{"#"}, Quotes: cQuotes},
	{Name: "PowerShell", Extensions: []string{".ps1", ".psm1"}, LineComments: []string{"#"}, BlockComments: []Block{{"<#", "#>"}}, Quotes: cQuotes},
	{Name: "Lua", Extensions: []string{".lua"}, Interpreters: []string{"lua"}, LineComments: []string{"--"}, BlockComments: []Block{{"--[[", "]]"}}, Quotes: cQuotes},
	{Name: "Haskell", Extensions: []string{".hs", ".lhs"}, LineComments: []string{"--"}, BlockComments: []Block{{"{-", "-}"}}, NestedBlocks: true, Quotes: dqOnly},
	{Name: "Elixir", Extensions: []string{".ex", ".exs"}, Interpreters: []string{"elixir"}, LineComments: []string{"#"}, Quotes: dqOnly},
	{Name: "Erlang", Extensions: []string{".erl", ".hrl"}, LineComments: []string{"%"}, Quotes: dqOnly},
	{Name: "OCaml", Extensions: []string{".ml", ".mli"}, BlockComments: []Block{{"(*", "*)"}}, NestedBlocks: true, Quotes: dqOnly},
	{Name: "Clojure", Extensions: []string{".clj", ".cljs", ".cljc", ".edn"}, LineComments: []string{";"}, Quotes: dqOnly},
	{Name: "Lisp", Extensions: []string{".lisp", ".lsp", ".el", ".scm", ".rkt"}, LineComments: []string{";"}, BlockComments: []Block{{"#|", "|#"}}, NestedBlocks: true, Quotes: dqOnly},
	{Name: "R", Extensions: []string{".r"}, Interpreters: []string{"Rscript"}, LineComments: []string{"#"}, Quotes: cQuotes},
	{Name: "Julia", Extensions: []string{".jl"}, Interpreters: []string{"julia"}, LineComments: []string{"#"}, BlockComments: []Block{{"#=", "=#"}}, NestedBlocks: true, Quotes: dqOnly},
	{Name: "SQL", Extensions: []string{".sql"}, LineComments: []string{"--"}, BlockComments: cBlock, Quotes: []Quote{{`'`, `'`, false, true}}},
	{Name: "YAML", Extensions: []string{".yml", ".yaml"}, LineComments: []string{"#"}, Quotes: cQuotes},
	{Name: "TOML", Extensions: []string{".toml"}, LineComments: []string{"#"}, Quotes: cQuotes},
	{Name: "JSON", Extensions: []string{".json"}, Quotes: dqOnly},
	{Name: "Make", Extensions: []string{".mk", ".mak"}, Filenames: []string{"Makefile", "makefile", "GNUmakefile"}, LineComments: []string{"#"}},
	{Name: "Dockerfile", Extensions: []string{".dockerfile"}, Filenames: []string{"Dockerfile", "Containerfile"}, LineComments: []string{"#"}},
	{Name: "Zig", Extensions: []string{".zig"}, LineComments: []string{"//"}, Quotes: cQuotes},
	{Name: "Nim", Extensions: []string{".nim"}, LineComments: []string{"#"}, BlockComments: []Block{{"#[", "]#"}}, NestedBlocks: true, Quotes: dqOnly},
	{Name: "Assembly", Extensions: []string{".asm", ".s"}, LineComments: []string{";", "#"}, Quotes: dqOnly},
	{Name: "GLSL", Extensions: []string{".glsl", ".vert", ".frag"}, LineComments: []string{"//"}, BlockComments: cBlock},
	{Name: "Protobuf", Extensions: []string{".proto"}, LineComments: []string{"//"}, BlockComments: cBlock, Quotes: cQuotes},
}

// Index lookup tables are built once at init time so detection is O(1).
var (
	byExt         = map[string]*Language{}
	byFilename    = map[string]*Language{}
	byInterpreter = map[string]*Language{}
	byName        = map[string]*Language{}
)

func init() {
	for _, l := range All {
		byName[strings.ToLower(l.Name)] = l
		for _, e := range l.Extensions {
			byExt[e] = l
		}
		for _, f := range l.Filenames {
			byFilename[f] = l
		}
		for _, i := range l.Interpreters {
			byInterpreter[i] = l
		}
	}
}

// ByName returns the language with the given (case-insensitive) name.
func ByName(name string) *Language { return byName[strings.ToLower(name)] }

// Names returns all language names, sorted.
func Names() []string {
	out := make([]string, 0, len(All))
	for _, l := range All {
		out = append(out, l.Name)
	}
	sort.Strings(out)
	return out
}

// Detect identifies a file's language. It tries, in order: an exact file
// name match, the extension, and finally a "#!" interpreter line found in
// head (the first bytes of the file; may be nil). It returns nil when the
// language is unknown.
func Detect(path string, head []byte) *Language {
	base := filepath.Base(path)
	if l, ok := byFilename[base]; ok {
		return l
	}
	if ext := strings.ToLower(filepath.Ext(base)); ext != "" {
		if l, ok := byExt[ext]; ok {
			return l
		}
	}
	return FromShebang(head)
}

// FromShebang parses a "#!" line such as "#!/usr/bin/env python3" or
// "#!/bin/bash -e" and maps the interpreter to a language.
func FromShebang(head []byte) *Language {
	if !bytes.HasPrefix(head, []byte("#!")) {
		return nil
	}
	line := head[2:]
	if i := bytes.IndexByte(line, '\n'); i >= 0 {
		line = line[:i]
	}
	fields := strings.Fields(string(line))
	if len(fields) == 0 {
		return nil
	}
	interp := filepath.Base(fields[0])
	if interp == "env" {
		// Skip env's own flags, e.g. "#!/usr/bin/env -S node --flag".
		interp = ""
		for _, f := range fields[1:] {
			if !strings.HasPrefix(f, "-") {
				interp = f
				break
			}
		}
	}
	if l, ok := byInterpreter[interp]; ok {
		return l
	}
	// Accept versioned names such as python3.12 or ruby2.7.
	trimmed := strings.TrimRight(interp, "0123456789.")
	return byInterpreter[trimmed]
}
