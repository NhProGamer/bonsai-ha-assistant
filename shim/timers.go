package main

import (
	"strconv"
	"strings"
)

// Timers: Home Assistant finds a timer by its exact name or by the duration it was started with. The model
// does not see the timers, so it wrote names such as "minuteur de 10 minutes" or "minuteur du rôti" for
// the timers "Minuteur" (10 min) and "Rôti", and Home Assistant answered "timer not found".

var (
	reTimerTool     = mustRe(`Timer|Timers$`)
	reTimerDuration = mustRe(`(?i)(\d+)\s*(heures?|h|minutes?|min|mn|secondes?|sec|s)\b(?:\s*(?:et\s*)?(\d+)\s*(minutes?|min|mn|secondes?|sec|s)?\b)?`)
	reTimerOf       = mustRe(`(?i)^(?:le |un |mon )?(?:minuteur|timer|compte à rebours)\s+(?:pour (?:le |la |les |l')?|du |de la |des |de l'|de |d')(.+)$`)
	reTimerWord     = mustRe(`(?i)\b(minuteur|timer|compte à rebours)\b`)
)

func isTimerTool(tool string) bool { return reTimerTool.Search(tool) }

// fixTimerArgs rewrites the name of a timer tool call into what Home Assistant matches.
func fixTimerArgs(tool string, args *Obj) {
	name, ok := args.Get("name").(string)
	if !ok {
		return
	}
	name = strings.TrimSpace(name)
	if !reTimerWord.Search(name) {
		return
	}
	start := strings.HasSuffix(tool, "StartTimer")
	// "minuteur de 10 minutes": the duration the timer was started with
	if m := reTimerDuration.Find(name); m != nil && !reTimerOf.Search(strings.Replace(name, m[0], "", 1)) {
		args.Del("name")
		if start {
			return
		}
		secs := timerSeconds(m)
		for _, f := range []struct {
			key  string
			unit int
		}{{"start_hours", 3600}, {"start_minutes", 60}, {"start_seconds", 1}} {
			if secs >= f.unit {
				args.Set(f.key, secs/f.unit)
				secs %= f.unit
			}
		}
		return
	}
	// "minuteur du rôti", "minuteur pour les pâtes": the timer's own name
	if m := reTimerOf.Find(name); m != nil && reTimerDuration.Find(m[1]) == nil {
		args.Set("name", strings.TrimSpace(m[1]))
		return
	}
	// "minuteur", "le minuteur", "Lance un minuteur de 1 heure 30": no name
	args.Del("name")
}

func timerSeconds(m []string) int {
	unit := func(u string) int {
		switch u = strings.ToLower(u); {
		case strings.HasPrefix(u, "h"):
			return 3600
		case strings.HasPrefix(u, "m"):
			return 60
		}
		return 1
	}
	n, _ := strconv.Atoi(m[1])
	secs := n * unit(m[2])
	if m[3] != "" {
		k, _ := strconv.Atoi(m[3])
		switch {
		case m[4] != "":
			secs += k * unit(m[4])
		case unit(m[2]) == 3600:
			secs += k * 60 // "1 heure 30"
		case unit(m[2]) == 60:
			secs += k // "2 minutes 30"
		}
	}
	return secs
}

// Delayed commands: "Éteins le lampadaire dans 1 minute" made the model turn the lamp off at once. Home
// Assistant offers schedule_command for this; a control call made for a request with a delay becomes one.

var (
	reDelay = mustRe(`(?i)\s*\bdans (\d+|une?|deux|trois|quatre|cinq|six|dix|quinze|vingt|trente|une demi|un quart d)` +
		`(?:[ -]|'|’)?(heures?|h|minutes?|min|mn|secondes?|sec|s)\b(?:\s*(?:et\s*)?(\d+)\s*(minutes?|min|mn|secondes?|sec|s)?\b)?`)
	delayWords = map[string]int{"un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6,
		"dix": 10, "quinze": 15, "vingt": 20, "trente": 30}
	// Calls that read or manage timers and lists are left alone.
	reNotDelayable = mustRe(`Timer|Timers$|schedule_command|GetLiveContext|GetDateTime|todo__|search_media|test_function`)
)

// delayCalls turns the control calls made for a delayed request into one schedule_command call. It returns
// the calls unchanged when the request has no delay or Home Assistant offers no schedule_command tool.
func delayCalls(said string, calls []*Obj, tools []any, h *House) ([]*Obj, bool) {
	scheduler := ""
	for _, t := range tools {
		if to, ok := t.(*Obj); ok {
			if name := to.ObjAt("function").Str("name"); strings.HasSuffix(name, "schedule_command") {
				scheduler = name
			}
		}
	}
	m := reDelay.Find(said)
	if scheduler == "" || m == nil {
		return calls, false
	}
	var keep []*Obj
	delayed := false
	for _, c := range calls {
		tool := c.ObjAt("function").Str("name")
		// Unlocking keeps its confirmation question instead of running later unasked.
		if reNotDelayable.Search(tool) || isUnlock(c, h) != "" {
			keep = append(keep, c)
			continue
		}
		delayed = true
	}
	if !delayed {
		return calls, false
	}
	secs := delaySeconds(m)
	if secs <= 0 {
		return calls, false
	}
	command := strings.TrimSpace(strings.Replace(said, m[0], "", 1))
	command = strings.Trim(command, " ,;:.!?")
	if r := []rune(command); len(r) > 0 {
		command = strings.ToUpper(string(r[0])) + string(r[1:])
	}
	args := NewObj()
	args.Set("command", command)
	for _, f := range []struct {
		key  string
		unit int
	}{{"hours", 3600}, {"minutes", 60}, {"seconds", 1}} {
		if secs >= f.unit {
			args.Set(f.key, secs/f.unit)
			secs %= f.unit
		}
	}
	fn := NewObj()
	fn.Set("name", scheduler)
	fn.Set("arguments", PyDumps(args))
	sc := NewObj()
	sc.Set("id", "schedule")
	sc.Set("type", "function")
	sc.Set("function", fn)
	return append(keep, sc), true
}

func delaySeconds(m []string) int {
	switch q := strings.ToLower(m[1]); q {
	case "une demi":
		return 1800
	case "un quart d":
		return 900
	default:
		n, ok := delayWords[q]
		if !ok {
			n, _ = strconv.Atoi(q)
		}
		return timerSeconds([]string{m[0], strconv.Itoa(n), m[2], m[3], m[4]})
	}
}

// "Combien de temps reste-t-il ?" after starting a timer: the model answered that it had no tool to read
// timers. When the conversation is about a timer, the question gets the timer status tool.

var (
	reTimerLeft = mustRe(`(?i)\b(combien de temps|il reste combien|reste-t-il|reste combien|temps restant|o[uù] en (est|sont))\b`)
	reNotTimerQ = mustRe(`(?i)\b(avant|jusqu'[àa]u?)\b`)
)

// timerStatusCall gives msg a timer status call when it should have one; it reports whether it did.
func timerStatusCall(body *Obj, said string, msg *Obj, tools []any) bool {
	if truthy(msg.Get("tool_calls")) || !reTimerLeft.Search(said) || reNotTimerQ.Search(said) {
		return false
	}
	status := ""
	for _, t := range tools {
		if to, ok := t.(*Obj); ok {
			if name := to.ObjAt("function").Str("name"); strings.HasSuffix(name, "HassTimerStatus") {
				status = name
			}
		}
	}
	if status == "" {
		return false
	}
	about := false
	for _, m := range messages(body) {
		if mo, ok := m.(*Obj); ok && mo.Str("role") == "user" {
			if s, ok := mo.Get("content").(string); ok && reTimerWord.Search(s) {
				about = true
			}
		}
	}
	if !about {
		return false
	}
	fn := NewObj()
	fn.Set("name", status)
	fn.Set("arguments", "{}")
	tc := NewObj()
	tc.Set("id", "call_timer_status")
	tc.Set("type", "function")
	tc.Set("function", fn)
	msg.Set("tool_calls", []any{tc})
	msg.Set("content", "")
	return true
}

// "Pause" on a satellite that rings timers: with the timer tools next to the media ones, the model made no
// call at all ("Je ne peux pas mettre en pause la maison"). A bare playback command that does not mention a
// timer is asked again without the timer tools.

var reBarePlayback = mustRe(`(?i)^\W*(?:(?:mets?|fais) (?:en |la )?pause|pause|reprends?(?: la lecture)?|relance(?: la lecture)?|` +
	`remets?(?: la musique| le son)?|lecture|play|stop|arr[êe]te(?: la musique| tout)?|continue)\W*$`)

// playbackRetryBody returns the request to send again, or nil.
func playbackRetryBody(body *Obj, said string, msg *Obj) *Obj {
	if truthy(msg.Get("tool_calls")) || !reBarePlayback.Search(said) {
		return nil
	}
	for _, m := range messages(body) {
		if mo, ok := m.(*Obj); ok && mo.Str("role") == "user" {
			if s, ok := mo.Get("content").(string); ok && reTimerWord.Search(s) {
				return nil
			}
		}
	}
	var kept []any
	dropped := false
	for _, t := range body.List("tools") {
		if to, ok := t.(*Obj); ok && isTimerTool(to.ObjAt("function").Str("name")) {
			dropped = true
			continue
		}
		kept = append(kept, t)
	}
	if !dropped {
		return nil
	}
	return copyWith(body, "tools", kept, "tool_choice", "required")
}
