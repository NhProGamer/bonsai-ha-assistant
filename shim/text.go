package main

import (
	"regexp"
	"strings"
	"unicode"
	"unicode/utf8"
)

var stopWords = set("le", "la", "les", "l", "du", "de", "des", "d", "un", "une", "a", "au", "aux", "en", "et")

func set(words ...string) map[string]bool {
	m := make(map[string]bool, len(words))
	for _, w := range words {
		m[w] = true
	}
	return m
}

// norm lowercases, drops accents and stop words, and keeps ASCII words: "Chambre d'Emma" -> "chambre emma".
func norm(text string) string {
	var b strings.Builder
	for _, r := range text {
		r = unicode.ToLower(r)
		switch {
		case r < 128 && (r >= 'a' && r <= 'z' || r >= '0' && r <= '9'):
			b.WriteRune(r)
		case r >= 128:
			if s, ok := normTab[r]; ok {
				b.WriteString(s)
			} else {
				b.WriteByte(' ')
			}
		default:
			b.WriteByte(' ')
		}
	}
	var out []string
	for _, w := range strings.Fields(b.String()) {
		if !stopWords[w] {
			out = append(out, w)
		}
	}
	return strings.Join(out, " ")
}

func words(text string) []string { return strings.Fields(norm(text)) }

func wordSet(text string) map[string]bool { return set(words(text)...) }

func stems(text string) map[string]bool {
	out := map[string]bool{}
	for _, w := range words(text) {
		if len(w) >= 4 {
			if len(w) > 5 {
				w = w[:5]
			}
			out[w] = true
		}
	}
	return out
}

func subset(a, b map[string]bool) bool {
	for k := range a {
		if !b[k] {
			return false
		}
	}
	return true
}

// fold replaces every non-ASCII letter by "_", and returns for each byte offset of the folded text the byte
// offset in the original text. Go's \b and \w only know ASCII; with this, "é" counts as a word character as in
// Python, and "è" still does not match "e" (the patterns get the same replacement, see mustRe).
func fold(s string) (string, []int) {
	var b strings.Builder
	idx := make([]int, 0, len(s)+1)
	for i, r := range s {
		n := utf8.RuneLen(r)
		if r >= 128 && unicode.IsLetter(r) {
			r, n = '_', 1
		} else if r == utf8.RuneError {
			n = 1
		}
		for k := 0; k < n; k++ {
			idx = append(idx, i)
		}
		if r == utf8.RuneError {
			b.WriteByte(s[i])
		} else {
			b.WriteRune(r)
		}
	}
	idx = append(idx, len(s))
	return b.String(), idx
}

func foldPattern(p string) string {
	var b strings.Builder
	for _, r := range p {
		if r >= 128 && unicode.IsLetter(r) {
			r = '_'
		}
		b.WriteRune(r)
	}
	return b.String()
}

// Re is a regexp run on the folded text, so that \b and \w treat accented letters as letters, as Python does.
// Groups are cut from the original text.
type Re struct{ re *regexp.Regexp }

func mustRe(p string) Re { return Re{regexp.MustCompile(foldPattern(p))} }

func (r Re) Search(s string) bool {
	f, _ := fold(s)
	return r.re.MatchString(f)
}

func (r Re) groups(orig string, idx []int, loc []int) []string {
	out := make([]string, len(loc)/2)
	for g := range out {
		if loc[2*g] < 0 {
			out[g] = ""
			continue
		}
		out[g] = orig[idx[loc[2*g]]:idx[loc[2*g+1]]]
	}
	return out
}

func (r Re) Find(s string) []string {
	f, idx := fold(s)
	loc := r.re.FindStringSubmatchIndex(f)
	if loc == nil {
		return nil
	}
	return r.groups(s, idx, loc)
}

// FindIndex also reports which groups took part in the match (Python m.group(i) is not None).
func (r Re) FindIndex(s string) (groups []string, present []bool) {
	f, idx := fold(s)
	loc := r.re.FindStringSubmatchIndex(f)
	if loc == nil {
		return nil, nil
	}
	present = make([]bool, len(loc)/2)
	for g := range present {
		present[g] = loc[2*g] >= 0
	}
	return r.groups(s, idx, loc), present
}

func (r Re) FindAll(s string) [][]string {
	f, idx := fold(s)
	var out [][]string
	for _, loc := range r.re.FindAllStringSubmatchIndex(f, -1) {
		out = append(out, r.groups(s, idx, loc))
	}
	return out
}

// ratio is difflib.SequenceMatcher(None, a, b).ratio().
func ratio(a, b string) float64 {
	ra, rb := []rune(a), []rune(b)
	la, lb := len(ra), len(rb)
	if la+lb == 0 {
		return 1.0
	}
	b2j := map[rune][]int{}
	for j, r := range rb {
		b2j[r] = append(b2j[r], j)
	}
	if lb >= 200 {
		ntest := lb/100 + 1
		for r, js := range b2j {
			if len(js) > ntest {
				delete(b2j, r)
			}
		}
	}
	longest := func(alo, ahi, blo, bhi int) (int, int, int) {
		besti, bestj, bestsize := alo, blo, 0
		j2len := map[int]int{}
		for i := alo; i < ahi; i++ {
			newj2len := map[int]int{}
			for _, j := range b2j[ra[i]] {
				if j < blo {
					continue
				}
				if j >= bhi {
					break
				}
				k := j2len[j-1] + 1
				newj2len[j] = k
				if k > bestsize {
					besti, bestj, bestsize = i-k+1, j-k+1, k
				}
			}
			j2len = newj2len
		}
		for besti > alo && bestj > blo && ra[besti-1] == rb[bestj-1] {
			besti, bestj, bestsize = besti-1, bestj-1, bestsize+1
		}
		for besti+bestsize < ahi && bestj+bestsize < bhi && ra[besti+bestsize] == rb[bestj+bestsize] {
			bestsize++
		}
		return besti, bestj, bestsize
	}
	type span struct{ alo, ahi, blo, bhi int }
	queue := []span{{0, la, 0, lb}}
	matched := 0
	for len(queue) > 0 {
		q := queue[len(queue)-1]
		queue = queue[:len(queue)-1]
		i, j, k := longest(q.alo, q.ahi, q.blo, q.bhi)
		if k == 0 {
			continue
		}
		matched += k
		if q.alo < i && q.blo < j {
			queue = append(queue, span{q.alo, i, q.blo, j})
		}
		if i+k < q.ahi && j+k < q.bhi {
			queue = append(queue, span{i + k, q.ahi, j + k, q.bhi})
		}
	}
	return 2.0 * float64(matched) / float64(la+lb)
}

// score compares a requested name with a device name.
func score(query, name string) float64 {
	q, n := norm(query), norm(name)
	if q == "" || n == "" {
		return 0
	}
	if q == n {
		return 1
	}
	qs, ns := set(strings.Fields(q)...), set(strings.Fields(n)...)
	if subset(qs, ns) {
		extra := 0
		for w := range ns {
			if !qs[w] {
				extra++
			}
		}
		return 0.9 - 0.02*float64(extra)
	}
	return ratio(q, n)
}

func contains(list []string, s string) bool {
	for _, x := range list {
		if x == s {
			return true
		}
	}
	return false
}

func endsWithAny(s string, suffixes ...string) bool {
	for _, x := range suffixes {
		if strings.HasSuffix(s, x) {
			return true
		}
	}
	return false
}
