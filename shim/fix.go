package main

import (
	"fmt"
	"math"
	"sort"
	"strconv"
	"strings"
)

func toolArgs(call *Obj) (*Obj, bool) {
	fn := call.ObjAt("function")
	raw := fn.Str("arguments")
	if raw == "" {
		raw = "{}"
	}
	v, err := Decode([]byte(raw))
	if err != nil {
		return nil, false
	}
	args, ok := v.(*Obj)
	return args, ok
}

func domainsOf(v any) []string {
	switch t := v.(type) {
	case string:
		return []string{t}
	case []any:
		var out []string
		for _, x := range t {
			if s, ok := x.(string); ok {
				out = append(out, s)
			}
		}
		return out
	}
	return nil
}

func strList(xs []string) []any {
	out := make([]any, len(xs))
	for i, x := range xs {
		out[i] = x
	}
	return out
}

func wordsOrdered(text string) []string { return strings.Fields(norm(text)) }

// minus keeps the words of a that are not in b, in order and without repeats.
func minus(a []string, b map[string]bool) []string {
	var out []string
	seen := map[string]bool{}
	for _, w := range a {
		if !b[w] && !seen[w] {
			seen[w] = true
			out = append(out, w)
		}
	}
	return out
}

func scriptFits(name, said string) bool {
	ws := minus(wordsOrdered(strings.ReplaceAll(name, "_", " ")), set("de", "la", "le", "du", "des", "maison", "script", "scene"))
	text := wordSet(strings.NewReplacer("'", " ", "-", " ").Replace(said))
	var joined []string
	for w := range text {
		joined = append(joined, w)
	}
	all := strings.Join(joined, " ")
	for _, w := range ws {
		if text[w] {
			return true
		}
		if len(w) > 4 && strings.Contains(all, w[:5]) {
			return true
		}
	}
	for key, hints := range scriptHints {
		hit := false
		for _, w := range ws {
			if strings.Contains(w, key) {
				hit = true
			}
		}
		if !hit {
			continue
		}
		for _, x := range strings.Fields(hints) {
			if text[x] {
				return true
			}
		}
	}
	return false
}

// fixCall corrects one tool call. It returns the calls to keep and the refused device name (or "").
func fixCall(call *Obj, h *House, said string) ([]*Obj, string) {
	fn := call.ObjAt("function")
	if fn == nil {
		return []*Obj{call}, ""
	}
	tool := fn.Str("name")
	args, ok := toolArgs(call)
	if !ok {
		return []*Obj{call}, ""
	}
	for _, k := range args.Keys() {
		if s, ok := args.Get(k).(string); ok && (strings.ToLower(s) == "true" || strings.ToLower(s) == "false") {
			args.Set(k, strings.ToLower(s) == "true")
		}
	}
	if isTimerTool(tool) {
		fixTimerArgs(tool, args)
		fn.Set("arguments", PyDumps(args))
		return []*Obj{call}, ""
	}
	domains := domainsOf(args.Get("domain"))
	if area, ok := args.Get("area").(string); ok && area != "" && !truthy(args.Get("name")) && !h.knownArea(norm(h.Area(area))) {
		if n, dev := h.Name(area, "", domains); dev != nil {
			args.Set("name", n)
			args.Del("area")
		}
	}
	for _, pair := range [][2]string{{"name", "area"}, {"player_name", "player_area"}} {
		nameKey, areaKey := pair[0], pair[1]
		area, _ := args.Get(areaKey).(string)
		if area != "" {
			area = h.Area(area)
			args.Set(areaKey, area)
		}
		name, isStr := args.Get(nameKey).(string)
		if isStr && strings.Trim(name, "' ") != "" {
			n, dev := h.Name(name, area, domains)
			args.Set(nameKey, n)
			if dev != nil {
				if len(domains) > 0 && !contains(domains, dev.Domain) {
					args.Set("domain", strList([]string{dev.Domain}))
					domains = []string{dev.Domain}
				}
				if len(dev.Areas) == 0 {
					args.Del(areaKey)
				} else if area != "" && dev.Areas[0] != area {
					args.Set(areaKey, dev.Areas[0])
				}
				if endsWithAny(tool, "HassTurnOn", "HassTurnOff") && readOnly[dev.Domain] {
					return nil, n
				}
			} else if h.SatArea != "" && area == "" && endsWithAny(tool, areaTools...) {
				for _, d := range h.Devices {
					if d.hasName(n) && len(d.Areas) > 0 && d.Areas[0] == h.SatArea {
						args.Set(areaKey, h.SatArea)
						break
					}
				}
			}
		} else if args.Has(nameKey) {
			args.Del(nameKey)
		}
	}

	room := h.OwnRoom
	saidWords := wordsOrdered(said)
	saidSet := set(saidWords...)
	otherNamed := false
	for _, a := range h.areas {
		na := norm(a)
		if na != "" && na != norm(room) {
			f := strings.Fields(na)
			if saidSet[f[len(f)-1]] {
				otherNamed = true
				break
			}
		}
	}
	if room != "" && rePossessive.Search(said) && !otherNamed {
		curArea, _ := args.Get("area").(string)
		name, _ := args.Get("name").(string)
		var devAreas []string
		for _, d := range h.Devices {
			if name != "" && d.hasName(name) && len(d.Areas) > 0 {
				devAreas = append(devAreas, d.Areas[0])
			}
		}
		if (curArea != "" && curArea != room) || (len(devAreas) > 0 && !contains(devAreas, room)) {
			oldArea := curArea
			if oldArea == "" {
				oldArea = devAreas[0]
			}
			core := minus(wordsOrdered(name), wordSet(oldArea))
			best, bestS := "", 0.0
			for _, d := range h.Devices {
				if len(d.Areas) == 0 || d.Areas[0] != room || (len(domains) > 0 && !contains(domains, d.Domain)) {
					continue
				}
				for _, n := range d.Names {
					sc := 0.0
					if len(core) > 0 {
						sc = score(strings.Join(core, " "), strings.Join(minus(wordsOrdered(n), wordSet(room)), " "))
					}
					if sc > bestS {
						best, bestS = n, sc
					}
				}
			}
			if name != "" && best != "" && bestS >= 0.6 {
				args.Set("name", best)
			} else if name != "" {
				args.Del("name")
			}
			if args.Has("area") || name == "" || best == "" {
				args.Set("area", room)
			}
		}
	}
	if name, ok := args.Get("name").(string); ok {
		if area, ok := args.Get("area").(string); ok {
			ws := minus(wordsOrdered(name), wordSet(area))
			allGeneric := len(ws) > 0
			for _, w := range ws {
				if !generic[w] {
					allGeneric = false
				}
			}
			known := false
			for _, d := range h.Devices {
				if d.hasName(name) {
					known = true
				}
			}
			if allGeneric && !known {
				args.Del("name")
			}
		}
	}
	if area, ok := args.Get("area").(string); ok && endsWithAny(tool, areaTools...) && !truthy(args.Get("name")) {
		var cands []string
		for _, d := range h.Devices {
			if len(d.Areas) == 0 || d.Areas[0] != area || (len(domains) > 0 && !contains(domains, d.Domain)) {
				continue
			}
			for _, n := range d.Names {
				nw := wordsOrdered(n)
				if subset(set(nw...), saidSet) && len(nw) >= 2 {
					cands = append(cands, n)
				}
			}
		}
		if len(cands) == 1 {
			args.Set("name", cands[0])
		}
	}
	if strings.HasSuffix(tool, "HassClimateSetTemperature") {
		if t, ok := num(args.Get("temperature")); ok {
			if _, isBool := args.Get("temperature").(bool); !isBool {
				nm, _ := args.Get("name").(string)
				ar, _ := args.Get("area").(string)
				if cur, ok := h.setpoints[[2]string{norm(nm), norm(ar)}]; ok {
					down := reLower.Search(said)
					up := reRaise.Search(said) && !down
					explicit := reDigit.Search(said)
					changed := true
					switch {
					case t < 0 || (t <= 3 && down):
						t = cur - math.Abs(t)
					case t <= 3:
						t = cur + t
					case !explicit && down && t >= cur:
						t = cur - 1
					case !explicit && up && (t <= cur || t-cur > 2):
						t = cur + 1
					default:
						changed = false
					}
					if changed {
						args.Set("temperature", t)
					}
				}
			}
		}
	}
	if strings.HasSuffix(tool, "HassSetVolumeRelative") {
		if step, _ := args.Get("volume_step").(string); step == "up" || step == "down" {
			down, up := reVolDown.Search(said), reVolUp.Search(said)
			if down && !up {
				args.Set("volume_step", "down")
			} else if up && !down {
				args.Set("volume_step", "up")
			}
		}
	}
	parts := strings.Split(tool, "__")
	if strings.HasPrefix(parts[len(parts)-1], "HassVacuum") && truthy(args.Get("name")) {
		target, _ := args.Get("name").(string)
		for _, d := range h.Devices {
			if !d.hasName(target) {
				continue
			}
			if d.Domain != "vacuum" {
				if strings.Contains(tool, "__") {
					fn.Set("name", "intent__HassTurnOn")
				} else {
					fn.Set("name", "HassTurnOn")
				}
				tool = fn.Str("name")
				kept := NewObj()
				for _, k := range args.Keys() {
					if k == "name" || k == "area" {
						kept.Set(k, args.Get(k))
					}
				}
				kept.Set("domain", strList([]string{d.Domain}))
				args = kept
			}
			break
		}
	}
	if strings.HasSuffix(tool, "HassVacuumCleanArea") && cfg.vacuumStart {
		fn.Set("name", strings.ReplaceAll(tool, "HassVacuumCleanArea", "HassVacuumStart"))
		tool = fn.Str("name")
		if truthy(args.Get("name")) {
			args.Del("area")
		}
	}
	target, _ := args.Get("name").(string)
	if target != "" && h.unavailable[norm(target)] && endsWithAny(tool, areaTools...) {
		return nil, target + " (indisponible)"
	}
	isCover := contains(domains, "cover")
	if !isCover {
		for _, d := range h.Devices {
			if d.Domain == "cover" && d.hasName(target) && args.Has("name") {
				isCover = true
			}
		}
	}
	if g, present := rePct.FindIndex(said); g != nil && isCover && endsWithAny(tool, "HassTurnOn", "HassTurnOff") {
		if strings.Contains(tool, "__") {
			fn.Set("name", tool[:strings.LastIndex(tool, "__")]+"__HassSetPosition")
		} else {
			fn.Set("name", "HassSetPosition")
		}
		pos := 50
		if present[1] {
			pos, _ = strconv.Atoi(g[1])
		}
		args.Set("position", pos)
	}
	isLock := contains(domains, "lock")
	if !isLock {
		nm, _ := args.Get("name").(string)
		for _, d := range h.Devices {
			if d.Domain == "lock" && args.Has("name") && d.hasName(nm) {
				isLock = true
			}
		}
	}
	if isLock && strings.HasSuffix(tool, "HassTurnOn") && reUnlockWord.Search(said) {
		fn.Set("name", strings.ReplaceAll(tool, "HassTurnOn", "HassTurnOff"))
	} else if isLock && strings.HasSuffix(tool, "HassTurnOff") && reLockWord.Search(said) {
		fn.Set("name", strings.ReplaceAll(tool, "HassTurnOff", "HassTurnOn"))
	}
	if endsWithAny(tool, "HassTurnOn", "HassTurnOff") && !args.Has("name") {
		for _, d := range domains {
			if readOnly[d] {
				return nil, strings.Join(domains, ", ")
			}
		}
	}
	if h.SatArea != "" && endsWithAny(tool, areaTools...) && !truthy(args.Get("name")) && !truthy(args.Get("area")) {
		args.Set("area", h.SatArea)
	}
	isScript := strings.Contains(tool, "__") && parts[0] == "script"
	scriptName := ""
	if isScript {
		scriptName = tool[strings.Index(tool, "__")+2:]
	}
	if isScript && said != "" && !scriptFits(scriptName, said) {
		if len(scenesIn(h, saidSet)) == 0 {
			return nil, "le script " + scriptName + " (sans rapport avec la demande)"
		}
	}
	if said != "" && endsWithAny(tool, areaTools...) && !reExcept.Search(said) && !isScript {
		asked := mentionedAreas(said, h)
		if len(asked) == 0 && h.SatArea != "" && reSituation.Search(said) && !reCommand.Search(said) && !reQuestion.Search(said) {
			asked = []string{h.SatArea}
		}
		where, _ := args.Get("area").(string)
		name, _ := args.Get("name").(string)
		if where == "" && truthy(args.Get("name")) {
			where = h.deviceArea(name)
		}
		floor := where != "" && h.FloorAreas(where, domains) != nil
		spoken := wordSet(strings.NewReplacer("-", " ", "'", " ").Replace(said))
		named := false
		if truthy(args.Get("name")) {
			for _, w := range wordsOrdered(strings.ReplaceAll(name, "'", " ")) {
				if len(w) > 3 && spoken[w] {
					named = true
				}
			}
		}
		if len(asked) > 0 && where != "" && !floor && !contains(asked, where) && !named {
			label := name
			if label == "" {
				label = where
			}
			return nil, label + " (pas dans la pièce " + strings.Join(asked, " / ") + ")"
		}
	}
	if isScript {
		scenes := scenesIn(h, saidSet)
		scriptWords := wordSet(strings.ReplaceAll(scriptName, "_", " "))
		if len(scenes) > 0 && !subset(scriptWords, saidSet) {
			fn.Set("name", "intent__HassTurnOn")
			args = NewObj()
			args.Set("name", scenes[0])
			args.Set("domain", strList([]string{"scene"}))
		}
	}
	var excluded []string
	for _, m := range reExcl.FindAll(said) {
		for _, a := range mentionedAreas(m[1], h) {
			if !contains(excluded, a) {
				excluded = append(excluded, a)
			}
		}
	}
	if area, ok := args.Get("area").(string); ok && len(excluded) > 0 && contains(excluded, area) && !truthy(args.Get("name")) {
		return nil, ""
	}
	if area, ok := args.Get("area").(string); ok && !args.Has("name") {
		if areas := h.FloorAreas(area, domains); areas != nil {
			var calls []*Obj
			i := 0
			for _, a := range areas {
				if contains(excluded, a) {
					continue
				}
				c := DeepCopy(call).(*Obj)
				id, _ := call.Get("id").(string)
				if id == "" {
					id = "call"
				}
				c.Set("id", fmt.Sprintf("%s_%d", id, i))
				one := args.Copy()
				one.Set("area", a)
				c.ObjAt("function").Set("arguments", PyDumps(one))
				calls = append(calls, c)
				i++
			}
			return calls, ""
		}
	}
	fn.Set("arguments", PyDumps(args))
	return []*Obj{call}, ""
}

func scenesIn(h *House, saidSet map[string]bool) []string {
	var out []string
	for _, d := range h.Devices {
		if d.Domain != "scene" {
			continue
		}
		for _, n := range d.Names {
			if subset(wordSet(n), saidSet) {
				out = append(out, n)
			}
		}
	}
	return out
}

// salvage turns a tool call written as text into a real tool call.
var reFuncTag = mustRe(`<function=([A-Za-z0-9_.-]+)>`)

func salvage(msg *Obj, tools []any) {
	text, _ := msg.Get("content").(string)
	if truthy(msg.Get("tool_calls")) || text == "" {
		return
	}
	var names []string
	for _, t := range tools {
		if to, ok := t.(*Obj); ok {
			names = append(names, to.ObjAt("function").Str("name"))
		}
	}
	sort.SliceStable(names, func(i, j int) bool { return len(names[i]) > len(names[j]) })
	// "<function=schedule_command>" or "<function=intentHassTurnOn>" for "intent__schedule_command" and
	// "intent__HassTurnOn": the model dropped the prefix or the underscores.
	if m := reFuncTag.Find(text); m != nil && !contains(names, m[1]) {
		squash := func(s string) string { return strings.ToLower(strings.ReplaceAll(s, "_", "")) }
		var full []string
		for _, name := range names {
			if strings.HasSuffix(name, "__"+m[1]) || squash(name) == squash(m[1]) {
				full = append(full, name)
			}
		}
		if len(full) == 1 {
			text = strings.Replace(text, m[0], "<function="+full[0]+">", 1)
		}
	}
	for _, name := range names {
		if name == "" || !strings.Contains(text, name) {
			continue
		}
		if strings.TrimSpace(text) != name && !strings.Contains(text, "<parameter=") && !strings.Contains(text, "</function>") {
			continue
		}
		args := NewObj()
		for _, m := range reParam.FindAll(text) {
			if v, err := Decode([]byte(m[2])); err == nil {
				args.Set(m[1], v)
			} else {
				args.Set(m[1], m[2])
			}
		}
		fnObj := NewObj()
		fnObj.Set("name", name)
		fnObj.Set("arguments", PyDumps(args))
		tc := NewObj()
		tc.Set("id", "call_salvaged")
		tc.Set("type", "function")
		tc.Set("function", fnObj)
		msg.Set("tool_calls", []any{tc})
		msg.Set("content", "")
		return
	}
}

// isUnlock returns what a call unlocks, or "".
func isUnlock(tc *Obj, h *House) string {
	fn := tc.ObjAt("function")
	if fn == nil || !strings.HasSuffix(fn.Str("name"), "HassTurnOff") {
		return ""
	}
	args, ok := toolArgs(tc)
	if !ok {
		return ""
	}
	doms := domainsOf(args.Get("domain"))
	name, _ := args.Get("name").(string)
	lock := contains(doms, "lock")
	for _, d := range h.Devices {
		if d.Domain == "lock" && args.Has("name") && d.hasName(name) {
			lock = true
		}
	}
	if !lock {
		return ""
	}
	if name == "" {
		return "les serrures"
	}
	return name
}
