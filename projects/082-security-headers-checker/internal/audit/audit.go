// Package audit evaluates a set of HTTP response headers against modern
// security best practices (OWASP Secure Headers Project, MDN guidance) and
// produces a scored, graded report.
//
// The package is pure: it never touches the network. Callers hand it an
// http.Header plus a little context (was the response served over HTTPS?),
// which makes every rule trivially unit-testable.
package audit

import (
	"net/http"
	"sort"
)

// Status is the outcome of a single check.
type Status int

const (
	Pass Status = iota // header present and well configured
	Info               // nothing wrong, but worth knowing
	Warn               // present but weak, or a minor issue
	Fail               // missing or dangerously configured
)

func (s Status) String() string {
	switch s {
	case Pass:
		return "PASS"
	case Info:
		return "INFO"
	case Warn:
		return "WARN"
	case Fail:
		return "FAIL"
	}
	return "?"
}

// MarshalText lets Status serialise as "PASS"/"WARN"/... in JSON output.
func (s Status) MarshalText() ([]byte, error) { return []byte(s.String()), nil }

// Finding is the result of evaluating one rule.
type Finding struct {
	Header  string `json:"header"`
	Status  Status `json:"status"`
	Message string `json:"message"`
	// Earned and Max are the points this rule contributed to the score.
	// Penalty findings (information leaks, weak cookies) have Max == 0 and
	// a negative Earned value.
	Earned int    `json:"earned"`
	Max    int    `json:"max"`
	Value  string `json:"value,omitempty"`
}

// Input is everything a check needs to know about a response.
type Input struct {
	Headers http.Header
	// HTTPS reports whether the response was delivered over TLS. HSTS and the
	// cookie Secure flag are only meaningful over HTTPS.
	HTTPS bool
}

// Result is the complete audit of one response.
type Result struct {
	Findings []Finding `json:"findings"`
	Score    int       `json:"score"` // 0..100
	Grade    string    `json:"grade"` // A+, A, B, C, D, F
}

// check is a single scored rule. Each returns one or more findings.
type check func(in Input) []Finding

// scoredChecks are the positive rules; their Max values sum to 100.
var scoredChecks = []check{
	checkHSTS,                // 20
	checkCSP,                 // 25
	checkClickjacking,        // 15
	checkContentTypeOptions,  // 10
	checkReferrerPolicy,      // 10
	checkPermissionsPolicy,   // 10
	checkCrossOriginOpener,   // 5
	checkCrossOriginResource, // 5
}

// penaltyChecks only ever subtract points (or add informational notes).
var penaltyChecks = []check{
	checkInfoDisclosure,
	checkCookies,
	checkLegacyXSSProtection,
}

// MaxPenalty caps how much the penalty checks can subtract in total, so a
// site with otherwise perfect headers is not sunk by one chatty Server header.
const MaxPenalty = 15

// Run evaluates every rule and computes the final score and grade.
func Run(in Input) Result {
	if in.Headers == nil {
		in.Headers = http.Header{}
	}
	var res Result
	earned, max := 0, 0
	for _, c := range scoredChecks {
		for _, f := range c(in) {
			earned += f.Earned
			max += f.Max
			res.Findings = append(res.Findings, f)
		}
	}
	penalty := 0
	for _, c := range penaltyChecks {
		for _, f := range c(in) {
			penalty += -f.Earned
			res.Findings = append(res.Findings, f)
		}
	}
	if penalty > MaxPenalty {
		penalty = MaxPenalty
	}

	score := 0
	if max > 0 {
		score = earned * 100 / max
	}
	score -= penalty
	if score < 0 {
		score = 0
	}
	res.Score = score
	res.Grade = grade(score, res.Findings)

	// Stable presentation order: worst problems first, then by header name.
	sort.SliceStable(res.Findings, func(i, j int) bool {
		a, b := res.Findings[i], res.Findings[j]
		if a.Status != b.Status {
			return a.Status > b.Status
		}
		return a.Header < b.Header
	})
	return res
}

// grade maps a numeric score to a letter. A+ additionally requires that no
// rule failed outright.
func grade(score int, findings []Finding) string {
	hasFail := false
	for _, f := range findings {
		if f.Status == Fail {
			hasFail = true
			break
		}
	}
	switch {
	case score >= 95 && !hasFail:
		return "A+"
	case score >= 85:
		return "A"
	case score >= 70:
		return "B"
	case score >= 55:
		return "C"
	case score >= 40:
		return "D"
	default:
		return "F"
	}
}

// Counts tallies findings by status, handy for summaries.
func (r Result) Counts() map[Status]int {
	m := map[Status]int{}
	for _, f := range r.Findings {
		m[f.Status]++
	}
	return m
}
