package diff

import (
	"strconv"
	"strings"
)

// Segment is one step in a path through the config tree: a map key, a list
// index, or (when lists are matched by a key field) a "field=value" selector.
type Segment struct {
	Key   string // map key, or the selector text for keyed list items
	Index int    // list index, when IsIndex
	Kind  SegKind
}

// SegKind tells the three segment flavours apart.
type SegKind int

const (
	KeySeg SegKind = iota
	IndexSeg
	SelectorSeg
)

// Path is a location in the tree, e.g. server.listeners[0].port.
type Path []Segment

func (p Path) withKey(k string) Path      { return p.append(Segment{Key: k, Kind: KeySeg}) }
func (p Path) withIndex(i int) Path       { return p.append(Segment{Index: i, Kind: IndexSeg}) }
func (p Path) withSelector(s string) Path { return p.append(Segment{Key: s, Kind: SelectorSeg}) }
func (p Path) append(s Segment) Path {
	// Copy so sibling paths never share a backing array.
	out := make(Path, len(p), len(p)+1)
	copy(out, p)
	return append(out, s)
}

// String renders the path in a familiar jq-like dotted form. Keys that are
// not simple identifiers are quoted: servers["eu.west"].port.
func (p Path) String() string {
	if len(p) == 0 {
		return "(root)"
	}
	var b strings.Builder
	for i, s := range p {
		switch s.Kind {
		case IndexSeg:
			b.WriteString("[" + strconv.Itoa(s.Index) + "]")
		case SelectorSeg:
			b.WriteString("[" + s.Key + "]")
		default:
			if isIdent(s.Key) {
				if i > 0 {
					b.WriteByte('.')
				}
				b.WriteString(s.Key)
			} else {
				b.WriteString("[" + strconv.Quote(s.Key) + "]")
			}
		}
	}
	return b.String()
}

func isIdent(s string) bool {
	if s == "" {
		return false
	}
	for _, r := range s {
		if !(r == '_' || r == '-' || r >= 'a' && r <= 'z' || r >= 'A' && r <= 'Z' || r >= '0' && r <= '9') {
			return false
		}
	}
	return true
}

// Matcher decides whether a path should be ignored. Patterns use the same
// dotted syntax as Path.String, with two wildcards:
//
//   - matches exactly one segment (a key or an index)
//     **  matches any number of segments (including zero)
//
// A pattern that matches a path also ignores everything beneath it, so
// "metadata" ignores metadata.labels.app too.
type Matcher struct {
	patterns [][]string
}

// NewMatcher compiles ignore patterns.
func NewMatcher(patterns []string) *Matcher {
	m := &Matcher{}
	for _, p := range patterns {
		if p = strings.TrimSpace(p); p != "" {
			m.patterns = append(m.patterns, splitPattern(p))
		}
	}
	return m
}

// splitPattern turns `a.b[0]["x.y"]` into ["a","b","0","x.y"].
func splitPattern(p string) []string {
	var segs []string
	var cur strings.Builder
	flush := func() {
		if cur.Len() > 0 {
			segs = append(segs, cur.String())
			cur.Reset()
		}
	}
	for i := 0; i < len(p); i++ {
		switch c := p[i]; c {
		case '.':
			flush()
		case '[':
			flush()
			end := strings.IndexByte(p[i:], ']')
			if end < 0 {
				cur.WriteString(p[i:])
				i = len(p)
				continue
			}
			inner := p[i+1 : i+end]
			if uq, err := strconv.Unquote(inner); err == nil {
				inner = uq
			}
			segs = append(segs, inner)
			i += end
		default:
			cur.WriteByte(c)
		}
	}
	flush()
	return segs
}

// segText is the text a pattern segment is compared against.
func segText(s Segment) string {
	if s.Kind == IndexSeg {
		return strconv.Itoa(s.Index)
	}
	return s.Key
}

// Ignored reports whether path (or one of its ancestors) matches a pattern.
func (m *Matcher) Ignored(path Path) bool {
	if m == nil {
		return false
	}
	texts := make([]string, len(path))
	for i, s := range path {
		texts[i] = segText(s)
	}
	for _, pat := range m.patterns {
		if matchPrefix(pat, texts) {
			return true
		}
	}
	return false
}

// matchPrefix reports whether pat matches some prefix of segs. It is a
// classic backtracking glob matcher, working on segments instead of runes.
func matchPrefix(pat, segs []string) bool {
	if len(pat) == 0 {
		return true // the whole pattern matched an ancestor (or the path)
	}
	if pat[0] == "**" {
		for i := 0; i <= len(segs); i++ {
			if matchPrefix(pat[1:], segs[i:]) {
				return true
			}
		}
		return false
	}
	if len(segs) == 0 {
		return false
	}
	if pat[0] == "*" || pat[0] == segs[0] {
		return matchPrefix(pat[1:], segs[1:])
	}
	return false
}
