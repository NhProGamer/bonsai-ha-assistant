package main

import (
	"strings"
	"testing"
)

func TestTimerArgs(t *testing.T) {
	for _, c := range []struct{ tool, in, want string }{
		{"intent__HassTimerStatus", `{"name": "minuteur de 10 minutes"}`, `{"start_minutes": 10}`},
		{"intent__HassPauseTimer", `{"name": "le minuteur de 1 heure 30"}`, `{"start_hours": 1, "start_minutes": 30}`},
		{"intent__HassCancelTimer", `{"name": "minuteur de 45 secondes"}`, `{"start_seconds": 45}`},
		{"intent__HassIncreaseTimer", `{"minutes": 5, "name": "minuteur du rôti"}`, `{"minutes": 5, "name": "rôti"}`},
		{"intent__HassCancelTimer", `{"name": "minuteur pour les pâtes"}`, `{"name": "pâtes"}`},
		{"intent__HassCancelTimer", `{"name": "minuteur"}`, `{}`},
		{"intent__HassCancelTimer", `{"name": "Rôti"}`, `{"name": "Rôti"}`},
		{"intent__HassStartTimer", `{"hours": 1, "minutes": 30, "name": "Lance un minuteur de 1 heure 30"}`, `{"hours": 1, "minutes": 30}`},
		{"intent__HassStartTimer", `{"minutes": 10, "name": "Minuteur"}`, `{"minutes": 10}`},
		{"intent__HassStartTimer", `{"seconds": 45, "name": "Pâtes"}`, `{"seconds": 45, "name": "Pâtes"}`},
	} {
		v, _ := Decode([]byte(c.in))
		args := v.(*Obj)
		fixTimerArgs(c.tool, args)
		if got := PyDumps(args); got != c.want {
			t.Errorf("%s %s\n got %s\nwant %s", c.tool, c.in, got, c.want)
		}
	}
}

func TestDelayCalls(t *testing.T) {
	tools := []any{}
	for _, n := range []string{"intent__HassTurnOff", "intent__schedule_command"} {
		v, _ := Decode([]byte(`{"type": "function", "function": {"name": "` + n + `"}}`))
		tools = append(tools, v)
	}
	call := func(name, args string) *Obj {
		v, _ := Decode([]byte(`{"id": "c1", "type": "function", "function": {"name": "` + name + `", "arguments": ` + jsonString(args) + `}}`))
		return v.(*Obj)
	}
	h := NewHouse("")
	for _, c := range []struct{ said, want string }{
		{"Éteins le lampadaire dans 1 minute", `{"command": "Éteins le lampadaire", "minutes": 1}`},
		{"Dans une demi-heure, éteins le lampadaire", `{"command": "Éteins le lampadaire", "minutes": 30}`},
		{"Éteins le lampadaire dans un quart d'heure", `{"command": "Éteins le lampadaire", "minutes": 15}`},
		{"Éteins le lampadaire dans 1 heure 30", `{"command": "Éteins le lampadaire", "hours": 1, "minutes": 30}`},
		{"Éteins le lampadaire dans deux minutes", `{"command": "Éteins le lampadaire", "minutes": 2}`},
		{"Éteins la lumière dans la cuisine", ""},
	} {
		got, ok := delayCalls(c.said, []*Obj{call("intent__HassTurnOff", `{"name": "Lampadaire"}`)}, tools, h)
		if c.want == "" {
			if ok {
				t.Errorf("%q: should not be delayed", c.said)
			}
			continue
		}
		if !ok || len(got) != 1 || got[0].ObjAt("function").Str("name") != "intent__schedule_command" ||
			got[0].ObjAt("function").Str("arguments") != c.want {
			t.Errorf("%q: got %v %s", c.said, ok, Encode(got[0]))
		}
	}
	if _, ok := delayCalls("Éteins le lampadaire dans 1 minute", []*Obj{call("intent__HassTurnOff", `{}`)}, tools[:1], h); ok {
		t.Error("delayed without a schedule_command tool")
	}
}

func jsonString(s string) string { return string(Encode(s)) }

func TestTimerStatusAndSalvage(t *testing.T) {
	tools := []any{}
	for _, n := range []string{"intent__HassTimerStatus", "intent__schedule_command"} {
		v, _ := Decode([]byte(`{"type": "function", "function": {"name": "` + n + `"}}`))
		tools = append(tools, v)
	}
	body := func(turns ...string) *Obj {
		var ms []any
		for _, u := range turns {
			m := NewObj()
			m.Set("role", "user")
			m.Set("content", u)
			ms = append(ms, m)
		}
		b := NewObj()
		b.Set("messages", ms)
		return b
	}
	for _, c := range []struct {
		turns []string
		want  bool
	}{
		{[]string{"Mets un minuteur de 10 minutes", "Combien de temps reste-t-il ?"}, true},
		{[]string{"Où en est le minuteur ?"}, true},
		{[]string{"Combien de temps reste-t-il avant Noël ?"}, false},
		{[]string{"Allume la cuisine", "Combien de temps reste-t-il ?"}, false},
	} {
		msg := NewObj()
		msg.Set("content", "Je ne peux pas.")
		b := body(c.turns...)
		if got := timerStatusCall(b, c.turns[len(c.turns)-1], msg, tools); got != c.want {
			t.Errorf("%v: got %v", c.turns, got)
		}
	}
	alarm := NewObj()
	alarm.Set("content", "<tool_call>\n<function=intentHassTurnOn>\n<parameter=name>\nAlarme\n</parameter>\n</function>\n</tool_call>")
	v, _ := Decode([]byte(`{"type": "function", "function": {"name": "intent__HassTurnOn"}}`))
	salvage(alarm, append(tools, v))
	if c := toolCalls(alarm); len(c) != 1 || c[0].(*Obj).ObjAt("function").Str("name") != "intent__HassTurnOn" {
		t.Errorf("salvage without underscores: %s", Encode(alarm))
	}
	msg := NewObj()
	msg.Set("content", "<tool_call>\n<function=schedule_command>\n<parameter=command>\nFermer le volet cuisine\n</parameter>\n<parameter=minutes>\n30\n</parameter>\n</function>\n</tool_call>")
	salvage(msg, tools)
	calls := toolCalls(msg)
	if len(calls) != 1 || calls[0].(*Obj).ObjAt("function").Str("name") != "intent__schedule_command" ||
		calls[0].(*Obj).ObjAt("function").Str("arguments") != `{"command": "Fermer le volet cuisine", "minutes": 30}` {
		t.Errorf("salvage: %s", Encode(msg))
	}
}

func TestPlaybackRetry(t *testing.T) {
	v, _ := Decode([]byte(`{"messages": [{"role": "user", "content": "Pause"}], "tools": [
		{"type": "function", "function": {"name": "media_player__HassMediaPause"}},
		{"type": "function", "function": {"name": "intent__HassPauseTimer"}}]}`))
	body := v.(*Obj)
	msg := NewObj()
	msg.Set("content", "Je ne peux pas mettre en pause la maison.")
	again := playbackRetryBody(body, "Pause", msg)
	if again == nil || len(again.List("tools")) != 1 || again.Str("tool_choice") != "required" {
		t.Fatalf("got %s", Encode(again))
	}
	if playbackRetryBody(body, "Mets le minuteur en pause", msg) != nil {
		t.Error("retried a timer request")
	}
	if playbackRetryBody(body, "Pause la télé du salon et dis-moi l'heure", msg) != nil {
		t.Error("retried a longer request")
	}
}

func TestQuestionRetryReadsOnly(t *testing.T) {
	v, _ := Decode([]byte(`[
		{"type": "function", "function": {"name": "homeassistant__GetLiveContext"}},
		{"type": "function", "function": {"name": "climate__HassClimateSetTemperature"}},
		{"type": "function", "function": {"name": "script__previsions_meteo"}},
		{"type": "function", "function": {"name": "script__depart_maison"}}]`))
	var names []string
	for _, x := range readTools(v.([]any), "Il gèle cette nuit ?") {
		names = append(names, x.(*Obj).ObjAt("function").Str("name"))
	}
	if strings.Join(names, ",") != "homeassistant__GetLiveContext,script__previsions_meteo" {
		t.Errorf("read tools: %v", names)
	}
	for _, q := range []string{"Il fera combien demain ?", "Il va pleuvoir demain ?", "Je dois prendre un parapluie demain ?", "Il fera beau lundi ?"} {
		if !scriptFits("previsions_meteo", q) {
			t.Errorf("forecast script refused for %q", q)
		}
	}
	if reRealQuestion.Search("Le salon est plein de miettes") || !reRealQuestion.Search("Il gèle cette nuit ?") {
		t.Error("real question pattern")
	}
	if scriptFits("previsions_meteo", "Allume la lumière de la cuisine") {
		t.Error("forecast script fits a light command")
	}
}
