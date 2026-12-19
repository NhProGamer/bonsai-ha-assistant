package main

// Golden tests: testdata/golden.json holds requests from the bench (five versions of the test house's prompt)
// and what the original Python shim answered for them. The Go port matched it on 41118 such cases before the
// Python version was retired; these keep the behavior from drifting.

import (
	"encoding/json"
	"fmt"
	"math"
	"os"
	"reflect"
	"sort"
	"strings"
	"testing"
	"time"
)

type diffFile struct {
	Systems map[string]string `json:"systems"`
	Cases   []json.RawMessage `json:"cases"`
	Calc    []calcCase        `json:"calc"`
}

func houseSummary(h *House) map[string]any {
	var devs []any
	for _, d := range h.Devices {
		devs = append(devs, []any{nz(d.Names), d.Domain, nz(d.Areas)})
	}
	var areas []any
	keys := make([]string, 0, len(h.areas))
	for k := range h.areas {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	for _, k := range keys {
		areas = append(areas, []any{k, h.areas[k]})
	}
	var floors []any
	keys = keys[:0]
	for k := range h.floors {
		keys = append(keys, k)
	}
	sort.Strings(keys)
	for _, k := range keys {
		floors = append(floors, []any{k, nz(h.floors[k])})
	}
	var unav []string
	for k := range h.unavailable {
		unav = append(unav, k)
	}
	sort.Strings(unav)
	var sp []any
	for k, v := range h.setpoints {
		sp = append(sp, []any{k[0], k[1], v})
	}
	sort.Slice(sp, func(i, j int) bool { return fmt.Sprint(sp[i]) < fmt.Sprint(sp[j]) })
	var ak []any
	for _, k := range h.areaKeys {
		ak = append(ak, []any{nz(k.words), k.area})
	}
	var vocab []string
	for k := range h.vocab {
		vocab = append(vocab, k)
	}
	sort.Strings(vocab)
	return map[string]any{"devices": nzA(devs), "areas": nzA(areas), "floors": nzA(floors), "unavailable": nz(unav),
		"own_room": h.OwnRoom, "sat_area": h.SatArea, "setpoints": nzA(sp), "area_keys": nzA(ak), "vocab": nz(vocab)}
}

func nz(s []string) []string {
	if s == nil {
		return []string{}
	}
	return s
}

func nzA(s []any) []any {
	if s == nil {
		return []any{}
	}
	return s
}

// canon turns any value into its JSON form decoded with plain maps, for comparison.
func canon(v any) any {
	var b []byte
	switch t := v.(type) {
	case *Obj:
		b = Encode(t)
	default:
		b, _ = json.Marshal(normalizeForJSON(v))
	}
	var out any
	json.Unmarshal(b, &out)
	return out
}

func normalizeForJSON(v any) any {
	switch t := v.(type) {
	case map[string]any:
		m := map[string]any{}
		for k, x := range t {
			m[k] = normalizeForJSON(x)
		}
		return m
	case []any:
		out := make([]any, len(t))
		for i, x := range t {
			out[i] = normalizeForJSON(x)
		}
		return out
	case *Obj:
		var x any
		json.Unmarshal(Encode(t), &x)
		return x
	}
	return v
}

const golden = "testdata/golden.json"

func TestGolden(t *testing.T) {
	loadConfig()
	raw, err := os.ReadFile(golden)
	if err != nil {
		t.Fatal(err)
	}
	var f diffFile
	if err := json.Unmarshal(raw, &f); err != nil {
		t.Fatal(err)
	}
	houses := map[string]*House{}
	house := func(sh string) *House {
		if h, ok := houses[sh]; ok {
			return h
		}
		h := NewHouse(f.Systems[sh])
		houses[sh] = h
		return h
	}
	fails := map[string]int{}
	total := map[string]int{}
	shown := map[string]int{}
	report := func(kind, msg string) {
		fails[kind]++
		if shown[kind] < 6 {
			shown[kind]++
			t.Errorf("[%s] %s", kind, msg)
		}
	}
	for _, rc := range f.Cases {
		var c map[string]json.RawMessage
		json.Unmarshal(rc, &c)
		var kind, sh string
		json.Unmarshal(c["kind"], &kind)
		json.Unmarshal(c["sys"], &sh)
		total[kind]++
		var want any
		json.Unmarshal(c["want"], &want)
		switch kind {
		case "house":
			h := house(sh)
			if got := canon(houseSummary(h)); !reflect.DeepEqual(got, want) {
				g, _ := json.Marshal(got)
				w, _ := json.Marshal(want)
				report(kind, fmt.Sprintf("house %s\n got %.600s\nwant %.600s", sh[:8], g, w))
			}
			var now string
			json.Unmarshal(c["now"], &now)
			if got := houseNow(f.Systems[sh]).Format("2006-01-02T15:04:05"); reNowLine.Search(f.Systems[sh]) && !strings.HasPrefix(now, got[:16]) {
				report(kind, fmt.Sprintf("now %s want %s", got, now))
			}
		case "text":
			h := house(sh)
			var text string
			json.Unmarshal(c["text"], &text)
			calc := calcFacts(text, houseNow(f.Systems[sh]))
			fits := map[string]any{}
			for _, s := range []string{"depart_maison", "bonne_nuit", "soiree_film", "reveil"} {
				fits[s] = scriptFits(s, text)
			}
			got := canon(map[string]any{"missing": missing(text, h), "areas": nz(mentionedAreas(text, h)),
				"calc": nz(calc), "smart": reCalc.Search(text) && reQuestionOnly.Search(text), "script_fits": fits})
			if !reNowLine.Search(f.Systems[sh]) {
				dropNow(got)
				dropNow(want)
			}
			if !reflect.DeepEqual(got, want) {
				g, _ := json.Marshal(got)
				w, _ := json.Marshal(want)
				report(kind, fmt.Sprintf("%q\n got %s\nwant %s", text, g, w))
			}
		case "retry":
			h := house(sh)
			bv, _ := Decode(c["body"])
			mv, _ := Decode(c["msg"])
			got := needsRetry(bv.(*Obj), mv.(*Obj), h)
			if got != want.(bool) {
				report(kind, fmt.Sprintf("said %q answer %q got %v", lastUser(bv.(*Obj)), mv.(*Obj).Str("content"), got))
			}
		case "fix":
			h := house(sh)
			cv, _ := Decode(c["call"])
			var said string
			json.Unmarshal(c["said"], &said)
			unlock := isUnlock(DeepCopy(cv).(*Obj), h)
			calls, ref := fixCall(cv.(*Obj), h, said)
			var list []any
			for _, k := range calls {
				fn := k.ObjAt("function")
				list = append(list, []any{k.Str("id"), fn.Str("name"), fn.Str("arguments")})
			}
			got := canon(map[string]any{"calls": nzA(list), "refused": ref, "unlock": unlock})
			if !reflect.DeepEqual(got, want) {
				g, _ := json.Marshal(got)
				w, _ := json.Marshal(want)
				report(kind, fmt.Sprintf("said %q call %s\n got %s\nwant %s", said, c["call"], g, w))
			}
		case "score":
			var q, n, area string
			var name []string
			json.Unmarshal(c["q"], &q)
			json.Unmarshal(c["n"], &n)
			json.Unmarshal(c["area"], &area)
			json.Unmarshal(c["name"], &name)
			if got := score(q, n); math.Abs(got-want.(float64)) > 1e-9 {
				report(kind, fmt.Sprintf("score(%q, %q) = %v want %v", q, n, got, want))
			}
		}
	}
	for k, n := range total {
		t.Logf("%-6s %5d cases, %d differ", k, n, fails[k])
	}
}

// dropNow removes the "maintenant" line, which depends on the clock when the prompt has no date line.
func dropNow(v any) {
	m, _ := v.(map[string]any)
	list, _ := m["calc"].([]any)
	var kept []any
	for _, x := range list {
		if s, _ := x.(string); !strings.HasPrefix(s, "maintenant :") && !strings.HasPrefix(s, "temps restant avant minuit") {
			kept = append(kept, x)
		}
	}
	m["calc"] = nzA(kept)
}

type calcCase struct {
	Text string   `json:"text"`
	Now  string   `json:"now"`
	Want []string `json:"want"`
}

// TestCalc runs the calculator on synthetic texts (decimals, rounding, months, number words, holidays) at
// several dates, including the end of a month and a leap day.
func TestCalc(t *testing.T) {
	raw, err := os.ReadFile(golden)
	if err != nil {
		t.Fatal(err)
	}
	var f diffFile
	if err := json.Unmarshal(raw, &f); err != nil {
		t.Fatal(err)
	}
	if len(f.Calc) == 0 {
		t.Fatal("no calculator cases")
	}
	for _, c := range f.Calc {
		now, _ := time.Parse("2006-01-02T15:04:05", c.Now)
		if got := nz(calcFacts(c.Text, now)); !reflect.DeepEqual(got, nz(c.Want)) {
			t.Errorf("%s %q\n got %q\nwant %q", c.Now, c.Text, got, c.Want)
		}
	}
}
