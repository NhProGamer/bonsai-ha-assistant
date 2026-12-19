package main

import (
	"fmt"
	"math"
	"strconv"
	"strings"
	"time"
)

var (
	moisASCII = []string{"janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout", "septembre", "octobre", "novembre", "decembre"}
	moisFR    = []string{"janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"}
	jours     = []string{"lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"}
	reNowLine = mustRe(`Nous sommes le \w+ (\d+) (\w+) (\d{4}), il est (\d+):(\d+)`)
	holidays  = []struct {
		name       string
		month, day int
		re         Re
	}{{"noel", 12, 25, mustRe(`\bnoel\b`)}, {"nouvel an", 1, 1, mustRe(`\bnouvel an\b`)}, {"jour de l an", 1, 1, mustRe(`\bjour de l an\b`)}, {"saint valentin", 2, 14, mustRe(`\bsaint valentin\b`)},
		{"fete nationale", 7, 14, mustRe(`\bfete nationale\b`)}, {"14 juillet", 7, 14, mustRe(`\b14 juillet\b`)}, {"halloween", 10, 31, mustRe(`\bhalloween\b`)}, {"toussaint", 11, 1, mustRe(`\btoussaint\b`)},
		{"1er mai", 5, 1, mustRe(`\b1er mai\b`)}, {"fete du travail", 5, 1, mustRe(`\bfete du travail\b`)}, {"11 novembre", 11, 11, mustRe(`\b11 novembre\b`)}, {"8 mai", 5, 8, mustRe(`\b8 mai\b`)},
		{"15 aout", 8, 15, mustRe(`\b15 aout\b`)}, {"saint sylvestre", 12, 31, mustRe(`\bsaint sylvestre\b`)}}
	numWords = map[string]int{"un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7,
		"huit": 8, "neuf": 9, "dix": 10, "onze": 11, "douze": 12, "quinze": 15, "vingt": 20, "trente": 30}
	reNumWord = mustRe(`(?i)\b(un|une|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|onze|douze|quinze|vingt|trente)\b (?:jours?|semaines?|mois|heures?)\b`)
	reArith   = mustRe(`\b(combien|calcule|font|fait|égal|egal|résultat)\b|=`)
	reOp      = mustRe(`(-?\d+(?:[.,]\d+)?) ?(fois|x|×|\*|multiplié par|plus|\+|moins|-|divisé par|sur|/) ?(-?\d+(?:[.,]\d+)?)`)
	reMinusSp = mustRe(`\d - \d`)
	rePctOf   = mustRe(`(-?\d+(?:[.,]\d+)?) ?(?:%|pour ?cent) (?:de |d')(-?\d+(?:[.,]\d+)?)`)
	reTemp    = mustRe(`(-?\d+(?:[.,]\d+)?) ?(?:°|degr[ée]s?)? ?(fahrenheit|celsius|°f|°c)\b`)
	reIn      = mustRe(`dans (\d+) (jours?|semaines?|mois)`)
	reAgo     = mustRe(`il y a (\d+) (jours?|semaines?)`)
	reRelDay  = mustRe(`\b(demain|apres demain|hier)\b`)
	reDayQ    = mustRe(`\b(quel|quelle|date|jour)\b`)
	ops       = map[string]string{"fois": "*", "x": "*", "×": "*", "*": "*", "multiplie par": "*", "plus": "+", "+": "+",
		"moins": "-", "-": "-", "divise par": "/", "sur": "/", "/": "/"}
)

// houseNow reads "Nous sommes le samedi 19 décembre 2026, il est 10:29." from the prompt (Home Assistant's time).
func houseNow(system string) time.Time {
	if m := reNowLine.Find(system); m != nil {
		mon := norm(m[2])
		for i, x := range moisASCII {
			if x == mon {
				d, _ := strconv.Atoi(m[1])
				y, _ := strconv.Atoi(m[3])
				hh, _ := strconv.Atoi(m[4])
				mm, _ := strconv.Atoi(m[5])
				return time.Date(y, time.Month(i+1), d, hh, mm, 0, 0, time.UTC)
			}
		}
	}
	n := time.Now()
	return time.Date(n.Year(), n.Month(), n.Day(), n.Hour(), n.Minute(), n.Second(), 0, time.UTC)
}

// pyRound2 is Python round(x, 2) for the values met here (half to even on the decimal string).
func pyRound2(x float64) float64 {
	s := strconv.FormatFloat(x, 'f', 2, 64)
	r, _ := strconv.ParseFloat(s, 64)
	return r
}

func fmtNum(x float64) string {
	x = pyRound2(x)
	if x == math.Trunc(x) {
		return strconv.FormatInt(int64(x), 10)
	}
	return strings.ReplaceAll(strconv.FormatFloat(x, 'f', -1, 64), ".", ",")
}

func weekday(t time.Time) int { return (int(t.Weekday()) + 6) % 7 }

func fdate(t time.Time) string {
	return fmt.Sprintf("%s %d %s %d", jours[weekday(t)], t.Day(), moisFR[t.Month()-1], t.Year())
}

func parseNum(s string) float64 {
	f, _ := strconv.ParseFloat(strings.ReplaceAll(s, ",", "."), 64)
	return f
}

// calcFacts computes the arithmetic and date results the text asks for.
func calcFacts(said string, now time.Time) []string {
	said = replaceNumWords(said)
	t := norm(strings.NewReplacer("'", " ", "-", " ").Replace(said))
	raw := strings.NewReplacer("\u202f", " ", "\u00a0", " ").Replace(strings.ToLower(said))
	var out []string
	arith := reArith.Search(raw)
	for _, m := range reOp.FindAll(raw) {
		if !arith || (m[2] == "-" && !reMinusSp.Search(m[0])) {
			continue
		}
		a, b := parseNum(m[1]), parseNum(m[3])
		op, ok := ops[norm(m[2])]
		if !ok {
			op = ops[m[2]]
		}
		if op == "/" && b == 0 {
			continue
		}
		var r float64
		switch op {
		case "*":
			r = a * b
		case "+":
			r = a + b
		case "-":
			r = a - b
		case "/":
			r = a / b
		}
		out = append(out, fmt.Sprintf("%s %s %s = %s", m[1], m[2], m[3], fmtNum(r)))
	}
	for _, m := range rePctOf.FindAll(raw) {
		out = append(out, fmt.Sprintf("%s %% de %s = %s", m[1], m[2], fmtNum(parseNum(m[1])*parseNum(m[2])/100)))
	}
	for _, m := range reTemp.FindAll(raw) {
		v := parseNum(m[1])
		if m[2] == "fahrenheit" || m[2] == "°f" {
			out = append(out, fmt.Sprintf("%s °F = %s °C", m[1], fmtNum((v-32)*5/9)))
		} else {
			out = append(out, fmt.Sprintf("%s °C = %s °F", m[1], fmtNum(v*9/5+32)))
		}
	}
	today := time.Date(now.Year(), now.Month(), now.Day(), 0, 0, 0, 0, time.UTC)
	for _, m := range reIn.FindAll(t) {
		n, _ := strconv.Atoi(m[1])
		unit := m[2]
		var d time.Time
		if strings.HasPrefix(unit, "mois") {
			y, mo := (int(today.Month())-1+n)/12, (int(today.Month())-1+n)%12
			last := time.Date(today.Year()+y, time.Month(mo+2), 0, 0, 0, 0, 0, time.UTC).Day()
			day := today.Day()
			if day > last {
				day = last
			}
			d = time.Date(today.Year()+y, time.Month(mo+1), day, 0, 0, 0, 0, time.UTC)
		} else {
			k := 1
			if strings.HasPrefix(unit, "semaine") {
				k = 7
			}
			d = today.AddDate(0, 0, n*k)
		}
		out = append(out, fmt.Sprintf("dans %d %s : %s", n, unit, fdate(d)))
	}
	for _, m := range reAgo.FindAll(t) {
		n, _ := strconv.Atoi(m[1])
		if strings.HasPrefix(m[2], "semaine") {
			n *= 7
		}
		out = append(out, fmt.Sprintf("il y a %s %s : %s", m[1], m[2], fdate(today.AddDate(0, 0, -n))))
	}
	for _, hd := range holidays {
		if !hd.re.Search(t) {
			continue
		}
		d := time.Date(today.Year(), time.Month(hd.month), hd.day, 0, 0, 0, 0, time.UTC)
		if d.Before(today) {
			d = time.Date(today.Year()+1, time.Month(hd.month), hd.day, 0, 0, 0, 0, time.UTC)
		}
		out = append(out, fmt.Sprintf("%s : %s, dans %d jours", hd.name, fdate(d), int(d.Sub(today).Hours()/24+0.5)))
	}
	if strings.Contains(t, "minuit") {
		left := int(today.AddDate(0, 0, 1).Sub(now).Seconds()) / 60
		out = append(out, fmt.Sprintf("temps restant avant minuit : %d h %02d min", left/60, left%60))
	}
	if reRelDay.Search(t) && reDayQ.Search(t) {
		for _, x := range []struct {
			w string
			k int
		}{{"apres demain", 2}, {"demain", 1}, {"hier", -1}} {
			if strings.Contains(t, x.w) {
				out = append(out, fmt.Sprintf("%s : %s", x.w, fdate(today.AddDate(0, 0, x.k))))
				break
			}
		}
	}
	if len(out) > 0 {
		out = append([]string{fmt.Sprintf("maintenant : %s, %d h %02d", fdate(today), now.Hour(), now.Minute())}, out...)
	}
	return out
}

// replaceNumWords turns "deux semaines" into "2 semaines".
func replaceNumWords(s string) string {
	f, idx := fold(s)
	matches := reNumWord.re.FindAllStringSubmatchIndex(f, -1)
	if matches == nil {
		return s
	}
	var b strings.Builder
	prev := 0
	for _, loc := range matches {
		start, end := idx[loc[2]], idx[loc[3]]
		b.WriteString(s[prev:start])
		b.WriteString(strconv.Itoa(numWords[strings.ToLower(s[start:end])]))
		prev = end
	}
	b.WriteString(s[prev:])
	return b.String()
}
