// ha-shim is a small proxy between Home Assistant and llama-server that makes a small local model reliable as
// Home Assistant's conversation agent.
//
// What it does to each chat request (all on by default, see the environment variables in README.md):
//
//  1. Removes the "floor" and "device_class" arguments from the tool schemas. Small models fill them with
//     guesses and Home Assistant then finds no device.
//  2. Moves a <contexte>...</contexte> block of the system prompt (who speaks, from which room, current states)
//     to the end of the system prompt (CTX_PLACE=system) or into the last user message (CTX_PLACE=user). The
//     long tools and system part then stays identical between requests, so llama-server only processes the
//     changing end. With a hybrid model (Qwen 3.5 / Bonsai) a change inside the system prompt would mean
//     processing the whole 8k-token prompt again (about 5 s on an RTX 3060).
//  3. Recovers tool calls the model wrote as text instead of a real call.
//  4. RETRY: sends the request again with tool_choice "required" when the model claims an action without
//     calling a tool ("Je ferme le store"), or answers a question about the house, the date or the weather
//     without reading anything.
//  5. FIX_ARGS: matches "name" and "area" against the device list Home Assistant puts in the system prompt and
//     replaces them by one exact name and room (the model copies "Salon, séjour", partial names, typos, wrong
//     domains). A floor or "maison" given as a room becomes one call per room. A request from a voice
//     satellite with no room gets the satellite's room. Turning an alarm or a sensor on or off is refused
//     instead of faking a success. "ma chambre" is the speaker's own room.
//  6. MAX_STEPS: after N rounds of tool calls for one request the model must answer.
//  7. CONFIRM_UNLOCK: unlocking a door is only sent to Home Assistant after the user said yes to a
//     confirmation question, whatever the request looked like.
//  8. MISSING: a request about a device type or a room the house does not have ("la télé de la cuisine",
//     "le four", "la cave") is answered at once, so the model cannot act on a neighbouring device instead.
//  9. SMART_THINK turns reasoning on only for calculations and date questions; CALC_FACTS computes simple
//     arithmetic, conversions and date offsets and hands the exact results to the model (the prompt must
//     contain the line "Nous sommes le <jour> <n> <mois> <année>, il est HH:MM").
//     Guards: a script unrelated to the request, or a device outside the room the user named (or the
//     satellite's room for a situation such as "je gèle"), is refused; the model then gets one more try with
//     the reason. "sauf X" drops X. Climate and volume directions are corrected from the wording ("je gèle",
//     "je n'entends pas"). A vacuum tool aimed at another device becomes TurnOn; room cleaning becomes a plain
//     start (VACUUM_START). Tool arguments that are not valid JSON make the shim ask the model once more.
//  10. THINK turns the model's reasoning on everywhere, THINK_BUDGET caps it.
//  11. STATE_ANSWERS: "quelles lumières sont allumées (ici, à l'étage, dans la cuisine) ?" is answered from the
//     states in the prompt.
//  12. The final answer is read aloud: CLEAN_SPEECH removes emojis and markdown, and the answer is cut to
//     MAX_SENTENCES sentences and MAX_SPEECH_CHARS characters (lists of states, explained calculations and
//     general-knowledge essays went past 1,000 characters).
//
// Upstream is called without streaming and the answer is replayed to Home Assistant as a stream, so the
// corrections stay invisible to it.
//
// This is a port of the original Python shim; testdata/golden.json holds that version's answers.
package main

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"log"
	"net/http"
	"os"
	"path/filepath"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"
)

type config struct {
	upstream                                        string
	strip                                           []string
	retry, fixArgs, think, confirmUnlock, missing   bool
	smartThink, calcFacts, vacuumStart, cleanSpeech bool
	stateAnswers                                    bool
	maxSteps, thinkBudget, maxTokens, smartBudget   int
	maxSentences, maxSpeechChars                    int
	ctxPlace, logPath, persona, personaDir          string
}

var cfg config

func env(k, def string) string {
	if v, ok := os.LookupEnv(k); ok {
		return v
	}
	return def
}

func envInt(k string, def int) int {
	v, err := strconv.Atoi(env(k, strconv.Itoa(def)))
	if err != nil {
		log.Fatalf("%s must be an integer", k)
	}
	return v
}

func loadConfig() {
	var strip []string
	for _, p := range strings.Split(env("STRIP_PARAMS", "floor,device_class"), ",") {
		if p != "" {
			strip = append(strip, p)
		}
	}
	cfg = config{
		upstream:       strings.TrimRight(env("UPSTREAM", "http://127.0.0.1:8080"), "/"),
		strip:          strip,
		retry:          env("RETRY", "1") == "1",
		fixArgs:        env("FIX_ARGS", "1") == "1",
		maxSteps:       envInt("MAX_STEPS", 3),
		think:          env("THINK", "0") == "1",
		thinkBudget:    envInt("THINK_BUDGET", -1),
		ctxPlace:       env("CTX_PLACE", "system"),
		maxTokens:      envInt("MAX_TOKENS", 400),
		confirmUnlock:  env("CONFIRM_UNLOCK", "1") == "1",
		missing:        env("MISSING", "1") == "1",
		smartThink:     env("SMART_THINK", "1") == "1",
		smartBudget:    envInt("SMART_BUDGET", 1024),
		calcFacts:      env("CALC_FACTS", "1") == "1",
		vacuumStart:    env("VACUUM_START", "1") == "1",
		cleanSpeech:    env("CLEAN_SPEECH", "1") == "1",
		stateAnswers:   env("STATE_ANSWERS", "1") == "1",
		maxSentences:   envInt("MAX_SENTENCES", 2),
		maxSpeechChars: envInt("MAX_SPEECH_CHARS", 200),
		logPath:        os.Getenv("LOG"),
		persona:        loadPersona(),
		personaDir:     os.Getenv("PERSONA_DIR"),
	}
}

// loadPersona reads PERSONA_FILE: a speaking style for every spoken answer (see complete).
func loadPersona() string {
	path := os.Getenv("PERSONA_FILE")
	if path == "" {
		return ""
	}
	b, err := os.ReadFile(path)
	if err != nil {
		log.Fatalf("PERSONA_FILE: %v", err)
	}
	return strings.TrimSpace(string(b))
}

// personas lists the styles of PERSONA_DIR: each <name>.txt is offered to Home Assistant as the model
// "<model>-<name>", so that each conversation agent can pick its own.
func personas() map[string]string {
	out := map[string]string{}
	if cfg.personaDir == "" {
		return out
	}
	entries, err := os.ReadDir(cfg.personaDir)
	if err != nil {
		log.Printf("PERSONA_DIR: %v", err)
		return out
	}
	for _, e := range entries {
		name, ok := strings.CutSuffix(e.Name(), ".txt")
		if !ok || e.IsDir() || name == "" {
			continue
		}
		b, err := os.ReadFile(filepath.Join(cfg.personaDir, e.Name()))
		if err != nil {
			log.Printf("PERSONA_DIR: %v", err)
			continue
		}
		out[name] = strings.TrimSpace(string(b))
	}
	return out
}

// personaFor splits a requested model name into the upstream model and the style to use.
func personaFor(model string) (string, string) {
	for name, text := range personas() {
		if base, ok := strings.CutSuffix(model, "-"+name); ok && base != "" {
			return base, text
		}
	}
	return model, cfg.persona
}

// withPersonaModels adds one "<model>-<name>" entry per style to llama-server's model list.
func withPersonaModels(raw []byte) []byte {
	styles := personas()
	if len(styles) == 0 {
		return raw
	}
	v, err := Decode(raw)
	list, ok := v.(*Obj)
	if err != nil || !ok {
		return raw
	}
	names := make([]string, 0, len(styles))
	for n := range styles {
		names = append(names, n)
	}
	sort.Strings(names)
	for _, key := range []string{"data", "models"} {
		var out []any
		for _, m := range list.List(key) {
			mo, ok := m.(*Obj)
			if !ok {
				continue
			}
			out = append(out, mo)
			for _, n := range names {
				c := DeepCopy(mo).(*Obj)
				for _, f := range []string{"id", "name", "model"} {
					if id, ok := c.Get(f).(string); ok && id != "" {
						c.Set(f, id+"-"+n)
					}
				}
				out = append(out, c)
			}
		}
		if list.Has(key) {
			list.Set(key, out)
		}
	}
	return Encode(list)
}

func messages(body *Obj) []any { return body.List("messages") }

func msgAt(body *Obj, i int) *Obj {
	ms := messages(body)
	if i < 0 || i >= len(ms) {
		return nil
	}
	m, _ := ms[i].(*Obj)
	return m
}

func contentText(v any) string {
	switch t := v.(type) {
	case string:
		return t
	case []any:
		var b strings.Builder
		for _, p := range t {
			if po, ok := p.(*Obj); ok {
				b.WriteString(po.Str("text"))
			}
		}
		return b.String()
	}
	return ""
}

func afterDemande(s string) string {
	if i := strings.Index(s, "[Demande]\n"); i >= 0 {
		return s[i+len("[Demande]\n"):]
	}
	return s
}

// turnUser is the latest user message, also while tool results follow it.
func turnUser(body *Obj) string {
	ms := messages(body)
	for i := len(ms) - 1; i >= 0; i-- {
		if m, ok := ms[i].(*Obj); ok && m.Str("role") == "user" {
			return afterDemande(contentText(m.Get("content")))
		}
	}
	return ""
}

// lastUser is the user message only when it is the last one (a new request, not a tool step).
func lastUser(body *Obj) string {
	m := msgAt(body, len(messages(body))-1)
	if m == nil || m.Str("role") != "user" {
		return ""
	}
	return afterDemande(contentText(m.Get("content")))
}

// withNote appends a note to the system message: the chat template only accepts one system message, first.
func withNote(body *Obj, note string) *Obj {
	ms := messages(body)
	out := make([]any, 0, len(ms)+1)
	for _, m := range ms {
		if mo, ok := m.(*Obj); ok {
			out = append(out, mo.Copy())
		} else {
			out = append(out, m)
		}
	}
	first, _ := firstObj(out)
	if first != nil && first.Str("role") == "system" {
		if s, ok := first.Get("content").(string); ok {
			first.Set("content", strings.TrimRight(s, " \t\n\r\v\f")+"\n\n"+note)
			nb := body.Copy()
			nb.Set("messages", out)
			return nb
		}
	}
	sys := NewObj()
	sys.Set("role", "system")
	sys.Set("content", note)
	out = append([]any{sys}, out...)
	nb := body.Copy()
	nb.Set("messages", out)
	return nb
}

func firstObj(list []any) (*Obj, bool) {
	if len(list) == 0 {
		return nil, false
	}
	o, ok := list[0].(*Obj)
	return o, ok
}

func toolCalls(msg *Obj) []any { return msg.List("tool_calls") }

func badArgs(calls []any) bool {
	for _, c := range calls {
		tc, _ := c.(*Obj)
		raw := tc.ObjAt("function").Get("arguments")
		switch t := raw.(type) {
		case nil:
			continue
		case string:
			if t == "" {
				continue
			}
			v, err := Decode([]byte(t))
			if err != nil {
				return true
			}
			if _, ok := v.(*Obj); !ok {
				return true
			}
		case *Obj:
		default:
			return true
		}
	}
	return false
}

func needsRetry(body, msg *Obj, h *House) bool {
	if !cfg.retry || !truthy(body.Get("tools")) || truthy(body.Get("tool_choice")) || truthy(msg.Get("tool_calls")) {
		return false
	}
	text := lastUser(body)
	answer, _ := msg.Get("content").(string)
	if text == "" {
		return false
	}
	if reClaim.Search(answer) {
		return true
	}
	hasQ := strings.Contains(answer, "?")
	refused := reRefusal.Search(answer)
	if reCommand.Search(text) && !hasQ && !refused {
		return true
	}
	if !reQuestion.Search(text) && !reCommand.Search(text) && reSituation.Search(text) &&
		(!hasQ || reProposal.Search(answer)) && !refused {
		return true
	}
	if reQuestion.Search(text) && !hasQ && !refused {
		ws := stems(text)
		for w := range ws {
			if h.vocab[w] {
				return true
			}
			for _, t := range timeWords {
				if len(t) > 5 {
					t = t[:5]
				}
				if strings.HasPrefix(w, t) {
					return true
				}
			}
		}
	}
	return false
}

var (
	// A real question: "Le salon est plein de miettes" matches reQuestion ("le ... est") but asks for the vacuum.
	reRealQuestion = mustRe(`(?i)\?|^\W*(quel|quelle|quels|quelles|combien|est-ce|qu'est|o[uù] |quand|comment|pourquoi)\b`)
	reListWord     = mustRe(`(?i)\bliste|courses|t[âa]ches`)
)

// readTools keeps the tools that only read: the live context, the date, timers, the lists when the request
// names one, and the scripts that fit the request (a weather forecast script, for one). With more tools the
// model wandered off to the shopping list or a media search.
func readTools(tools []any, said string) []any {
	var kept []any
	for _, t := range tools {
		to, ok := t.(*Obj)
		if !ok {
			continue
		}
		name := to.ObjAt("function").Str("name")
		if endsWithAny(name, "GetLiveContext", "GetDateTime", "HassTimerStatus") ||
			(strings.HasSuffix(name, "get_items") && reListWord.Search(said)) ||
			(strings.HasPrefix(name, "script__") && scriptFits(strings.TrimPrefix(name, "script__"), said)) {
			kept = append(kept, t)
		}
	}
	return kept
}

// moveContext moves the <contexte> block (states, time) to the end of the system message so the long,
// stable part of the prompt stays in llama-server's prompt cache.
func moveContext(body *Obj) {
	first := msgAt(body, 0)
	if first == nil || first.Str("role") != "system" {
		return
	}
	text, ok := first.Get("content").(string)
	if !ok {
		return
	}
	blocks := reCtx.FindAll(text)
	if len(blocks) == 0 {
		return
	}
	var parts []string
	for _, b := range blocks {
		parts = append(parts, strings.TrimSpace(b[1]))
	}
	ctx := strings.Join(parts, "\n")
	first.Set("content", strings.TrimRight(reCtx.re.ReplaceAllLiteralString(text, ""), " \t\n\r\v\f"))
	ms := messages(body)
	last := -1
	for i, m := range ms {
		if mo, ok := m.(*Obj); ok && mo.Str("role") == "user" {
			last = i
		}
	}
	if cfg.ctxPlace == "user" && last > 0 {
		if s, ok := msgAt(body, last).Get("content").(string); ok {
			msgAt(body, last).Set("content", "[Contexte]\n"+ctx+"\n\n[Demande]\n"+s)
			return
		}
	}
	first.Set("content", first.Str("content")+"\n\n"+ctx)
}

func prepare(body *Obj) {
	moveContext(body)
	for _, t := range body.List("tools") {
		to, _ := t.(*Obj)
		params := to.ObjAt("function").ObjAt("parameters")
		if params == nil {
			continue
		}
		for _, name := range cfg.strip {
			if props := params.ObjAt("properties"); props != nil {
				props.Del(name)
			}
			if req := params.List("required"); req != nil {
				for i, r := range req {
					if r == name {
						params.Set("required", append(req[:i:i], req[i+1:]...))
						break
					}
				}
			}
		}
	}
	ms := messages(body)
	last := -1
	for i, m := range ms {
		if mo, ok := m.(*Obj); ok && mo.Str("role") == "user" {
			last = i
		}
	}
	steps := 0
	for _, m := range ms[last+1:] {
		if mo, ok := m.(*Obj); ok && mo.Str("role") == "assistant" && truthy(mo.Get("tool_calls")) {
			steps++
		}
	}
	if cfg.maxSteps != 0 && steps >= cfg.maxSteps && truthy(body.Get("tools")) {
		body.Set("tool_choice", "none")
	}
	kw := body.ObjAt("chat_template_kwargs")
	if !body.Has("chat_template_kwargs") {
		kw = NewObj()
		body.Set("chat_template_kwargs", kw)
	}
	if kw != nil {
		kw.Set("enable_thinking", cfg.think)
	}
	cur, _ := num(body.Get("max_tokens"))
	if cfg.maxTokens != 0 && !cfg.think {
		mt := float64(cfg.maxTokens)
		if cur != 0 && cur < mt {
			body.Set("max_tokens", body.Get("max_tokens"))
		} else {
			body.Set("max_tokens", cfg.maxTokens)
		}
	}
	if cfg.think {
		if cfg.thinkBudget >= 0 {
			body.Set("reasoning_budget_tokens", cfg.thinkBudget)
		}
		if cur < 4096 {
			body.Set("max_tokens", 4096)
		}
	}
}

func asStream(resp *Obj, model string) []byte {
	choice, _ := firstObj(resp.List("choices"))
	msg := choice.ObjAt("message")
	created := resp.Get("created")
	if created == nil {
		created = int(time.Now().Unix())
	}
	id := resp.Get("id")
	if id == nil {
		id = "shim"
	}
	mdl := resp.Get("model")
	if mdl == nil {
		mdl = model
	}
	chunk := func(delta *Obj, finish any) *Obj {
		c := NewObj()
		c.Set("id", id)
		c.Set("object", "chat.completion.chunk")
		c.Set("created", created)
		c.Set("model", mdl)
		ch := NewObj()
		ch.Set("index", 0)
		ch.Set("delta", delta)
		ch.Set("finish_reason", finish)
		c.Set("choices", []any{ch})
		return c
	}
	var out bytes.Buffer
	write := func(c *Obj) {
		out.WriteString("data: ")
		out.Write(Encode(c))
		out.WriteString("\n\n")
	}
	first := NewObj()
	first.Set("role", "assistant")
	content, _ := msg.Get("content").(string)
	first.Set("content", content)
	write(chunk(first, nil))
	for i, c := range toolCalls(msg) {
		tc, _ := c.(*Obj)
		fn := tc.ObjAt("function")
		args, _ := fn.Get("arguments").(string)
		if args == "" {
			args = "{}"
		}
		f := NewObj()
		f.Set("name", fn.Get("name"))
		f.Set("arguments", args)
		d := NewObj()
		d.Set("index", i)
		tid, _ := tc.Get("id").(string)
		if tid == "" {
			tid = fmt.Sprintf("call_%d", i)
		}
		d.Set("id", tid)
		d.Set("type", "function")
		d.Set("function", f)
		delta := NewObj()
		delta.Set("tool_calls", []any{d})
		write(chunk(delta, nil))
	}
	fin := any("stop")
	if truthy(msg.Get("tool_calls")) {
		fin = "tool_calls"
	} else if f, _ := choice.Get("finish_reason").(string); f != "" {
		fin = f
	}
	last := chunk(NewObj(), fin)
	if truthy(resp.Get("usage")) {
		last.Set("usage", resp.Get("usage"))
	}
	write(last)
	out.WriteString("data: [DONE]\n\n")
	return out.Bytes()
}

var client = &http.Client{Timeout: 600 * time.Second}

func call(body *Obj) (*Obj, error) {
	r, err := client.Post(cfg.upstream+"/v1/chat/completions", "application/json", bytes.NewReader(Encode(body)))
	if err != nil {
		return nil, err
	}
	defer r.Body.Close()
	raw, err := io.ReadAll(r.Body)
	if err != nil {
		return nil, err
	}
	v, err := Decode(raw)
	if err != nil {
		return nil, fmt.Errorf("upstream %d: %s", r.StatusCode, bytes.TrimSpace(raw))
	}
	o, ok := v.(*Obj)
	if !ok {
		return nil, fmt.Errorf("upstream %d: not a JSON object", r.StatusCode)
	}
	return o, nil
}

func withChoice(resp *Obj) (*Obj, bool) {
	if !resp.Has("choices") {
		return nil, false
	}
	c, _ := firstObj(resp.List("choices"))
	if c == nil {
		return nil, false
	}
	return c.ObjAt("message"), true
}

func unlockConfirmed(body *Obj) bool {
	var conv []*Obj
	for _, m := range messages(body) {
		if mo, ok := m.(*Obj); ok && (mo.Str("role") == "user" || mo.Str("role") == "assistant") {
			conv = append(conv, mo)
		}
	}
	if len(conv) < 2 || conv[len(conv)-1].Str("role") != "user" {
		return false
	}
	prev := contentText(conv[len(conv)-2].Get("content"))
	return strings.Contains(strings.ToLower(prev), "confirm") && reYes.Search(lastUser(body))
}

func canned(text string) *Obj {
	msg := NewObj()
	msg.Set("role", "assistant")
	msg.Set("content", text)
	ch := NewObj()
	ch.Set("index", 0)
	ch.Set("finish_reason", "stop")
	ch.Set("message", msg)
	r := NewObj()
	r.Set("id", "shim")
	r.Set("object", "chat.completion")
	r.Set("created", int(time.Now().Unix()))
	r.Set("choices", []any{ch})
	return r
}

func setChoice(resp *Obj, k string, v any) {
	c, _ := firstObj(resp.List("choices"))
	c.Set(k, v)
}

func copyWith(body *Obj, kv ...any) *Obj {
	nb := body.Copy()
	for i := 0; i+1 < len(kv); i += 2 {
		nb.Set(kv[i].(string), kv[i+1])
	}
	return nb
}

func appendNote(notes *Obj, k string, v any) {
	l, _ := notes.Get(k).([]any)
	notes.Set(k, append(l, v))
}

func complete(body *Obj, h *House, notes *Obj, second bool, persona string) (*Obj, error) {
	// The persona only reaches the step that words the answer after a tool result: put in the system prompt,
	// it made the 9B model pick wrong tools (95.3 % -> 87.1 % on the holdout set).
	if persona != "" {
		if last := msgAt(body, len(messages(body))-1); last != nil && last.Str("role") == "tool" {
			notes.Set("persona", true)
			body = withNote(body, persona)
		}
	}
	said := lastUser(body)
	if cfg.missing && said != "" && truthy(body.Get("tools")) {
		if why := missing(said, h); why != "" {
			notes.Set("missing", why)
			return canned(why), nil
		}
	}
	if cfg.stateAnswers && said != "" && !second {
		sys := ""
		if m := msgAt(body, 0); m != nil {
			sys, _ = m.Get("content").(string)
		}
		if answer := lightsAnswer(said, sys, h); answer != "" {
			notes.Set("state_answer", answer)
			return canned(answer), nil
		}
	}
	asked := turnUser(body)
	if cfg.calcFacts && asked != "" {
		sys := ""
		if m := msgAt(body, 0); m != nil {
			sys, _ = m.Get("content").(string)
		}
		if facts := calcFacts(asked, houseNow(sys)); len(facts) > 0 {
			notes.Set("facts", strList(facts))
			body = withNote(body, "Résultats exacts calculés pour la dernière demande (utilise-les tels quels, "+
				"sans recalculer) :\n- "+strings.Join(facts, "\n- "))
		}
	}
	if cfg.smartThink && !cfg.think && asked != "" && reCalc.Search(asked) && reQuestionOnly.Search(asked) {
		notes.Set("think", true)
		kw := NewObj()
		if old := body.ObjAt("chat_template_kwargs"); old != nil {
			kw = old.Copy()
		}
		kw.Set("enable_thinking", true)
		body = copyWith(body, "chat_template_kwargs", kw, "reasoning_budget_tokens", cfg.smartBudget,
			"max_tokens", cfg.smartBudget+400)
	}
	resp, err := call(body)
	if err != nil {
		return nil, err
	}
	msg, ok := withChoice(resp)
	if !ok {
		return resp, nil
	}
	if body.Get("tool_choice") == "none" {
		msg.Set("tool_calls", nil)
		content, _ := msg.Get("content").(string)
		text := strings.TrimSpace(reToolText.re.ReplaceAllLiteralString(content, ""))
		if text == "" {
			text = "Je n'ai pas réussi à faire cette action."
		}
		msg.Set("content", text)
		setChoice(resp, "finish_reason", "stop")
		return resp, nil
	}
	tools := body.List("tools")
	salvage(msg, tools)
	if needsRetry(body, msg, h) {
		notes.Set("retried", msg.Get("content"))
		again := copyWith(body, "tool_choice", "required")
		// Forced to call a tool, a question ("Il gèle cette nuit ?") could end in an action: lower the heating.
		// A question only gets the tools that read, and keeps its first answer if it reads nothing.
		asking := reRealQuestion.Search(said) && !reCommand.Search(said)
		if asking {
			again = copyWith(again, "tools", readTools(tools, said))
		}
		first, firstMsg := resp, msg
		resp, err = call(again)
		if err != nil {
			return nil, err
		}
		if msg, ok = withChoice(resp); !ok {
			return resp, nil
		}
		salvage(msg, tools)
		if asking && !truthy(msg.Get("tool_calls")) {
			resp, msg = first, firstMsg
		}
	}
	if again := playbackRetryBody(body, said, msg); again != nil {
		notes.Set("playback_retry", true)
		if r, err := call(again); err == nil {
			if m, ok := withChoice(r); ok && truthy(m.Get("tool_calls")) {
				resp, msg = r, m
			}
		}
	}
	if timerStatusCall(body, said, msg, tools) {
		notes.Set("timer_status", true)
		setChoice(resp, "finish_reason", "tool_calls")
	}
	if badArgs(toolCalls(msg)) {
		notes.Set("bad_json", true)
		again, err := call(body)
		if err != nil {
			return nil, err
		}
		if m, ok := withChoice(again); ok {
			resp, msg = again, m
			salvage(msg, tools)
		}
		if badArgs(toolCalls(msg)) {
			var good []any
			for _, tc := range toolCalls(msg) {
				if !badArgs([]any{tc}) {
					good = append(good, tc)
				}
			}
			if len(good) == 0 {
				msg.Set("tool_calls", nil)
				if c, _ := msg.Get("content").(string); strings.TrimSpace(c) == "" {
					msg.Set("content", "Je n'ai pas compris la demande, peux-tu reformuler ?")
				}
			} else {
				msg.Set("tool_calls", good)
			}
		}
	}
	if !cfg.fixArgs || !truthy(msg.Get("tool_calls")) {
		return resp, nil
	}
	saidFix := ""
	ms := messages(body)
	for i := len(ms) - 1; i >= 0; i-- {
		if m, ok := ms[i].(*Obj); ok && m.Str("role") == "user" {
			if s, ok := m.Get("content").(string); ok {
				saidFix = afterDemande(s)
				break
			}
		}
	}
	var kept []*Obj
	var refused []string
	for _, c := range toolCalls(msg) {
		tc, _ := c.(*Obj)
		raw := tc.ObjAt("function").Get("arguments")
		calls, ref := fixCall(tc, h, saidFix)
		if ref != "" {
			refused = append(refused, ref)
		}
		for _, k := range calls {
			if now := k.ObjAt("function").Get("arguments"); now != raw {
				appendNote(notes, "fixed", []any{raw, now})
			}
		}
		kept = append(kept, calls...)
	}
	if later, ok := delayCalls(saidFix, kept, tools, h); ok {
		notes.Set("delayed", true)
		kept = later
	}
	if cfg.confirmUnlock && !unlockConfirmed(body) {
		var locks []string
		for _, tc := range kept {
			if l := isUnlock(tc, h); l != "" {
				locks = append(locks, l)
			}
		}
		if len(locks) > 0 {
			notes.Set("confirm", strList(locks))
			m := NewObj()
			m.Set("role", "assistant")
			m.Set("tool_calls", nil)
			m.Set("content", "Tu confirmes que je déverrouille "+strings.Join(locks, " et ")+" ?")
			setChoice(resp, "message", m)
			setChoice(resp, "finish_reason", "stop")
			return resp, nil
		}
	}
	if len(kept) == 0 {
		msg.Set("tool_calls", nil)
	} else {
		list := make([]any, len(kept))
		for i, k := range kept {
			list[i] = k
		}
		msg.Set("tool_calls", list)
	}
	if len(kept) == 0 && len(refused) == 0 {
		return call(copyWith(withNote(body, "Aucune action n'est nécessaire pour cette demande. "+
			"Réponds à l'utilisateur en une phrase."), "tool_choice", "none"))
	}
	var guard []string
	for _, r := range refused {
		if strings.Contains(r, "sans rapport") || strings.Contains(r, "pas dans la pièce") {
			guard = append(guard, r)
		}
	}
	if len(refused) > 0 && len(kept) == 0 && len(guard) > 0 && !second {
		notes.Set("second_try", strList(guard))
		note := "Ton appel précédent a été refusé : " + strings.Join(guard, ", ") + ". Choisis un appareil de la " +
			"liste qui se trouve dans la bonne pièce et appelle l'outil. S'il n'y en a aucun, dis-le " +
			"simplement, sans rien faire d'autre."
		return complete(withNote(body, note), h, notes, true, persona)
	}
	if len(refused) > 0 && len(kept) == 0 {
		notes.Set("refused", strList(refused))
		note := "Action refusée par la maison, ne l'annonce pas comme faite : " + strings.Join(refused, ", ") +
			". Dis-le à l'utilisateur en une phrase."
		resp, err = call(copyWith(withNote(body, note), "tool_choice", "none"))
		if err != nil {
			return nil, err
		}
		if m, ok := withChoice(resp); ok {
			m.Set("tool_calls", nil)
			// Even without tools the model may write a call as text. It runs if the guards accept it now,
			// otherwise it must not be read aloud.
			salvage(m, tools)
			if calls := toolCalls(m); len(calls) > 0 {
				m.Set("tool_calls", nil)
				m.Set("content", "")
				var again []*Obj
				ok := true
				for _, c := range calls {
					fixed, ref := fixCall(c.(*Obj), h, saidFix)
					ok = ok && ref == ""
					again = append(again, fixed...)
				}
				if later, delayed := delayCalls(saidFix, again, tools, h); delayed {
					again = later
				}
				if ok && len(again) > 0 && !(cfg.confirmUnlock && anyUnlock(again, h)) {
					notes.Set("salvaged_after_refusal", true)
					list := make([]any, len(again))
					for i, k := range again {
						list[i] = k
					}
					m.Set("tool_calls", list)
					setChoice(resp, "finish_reason", "tool_calls")
					return resp, nil
				}
			}
			c, _ := m.Get("content").(string)
			if reClaim.Search(c) || strings.TrimSpace(c) == "" || reToolMarkup.Search(c) {
				m.Set("content", "Je n'ai pas pu le faire : "+strings.Join(refused, ", ")+".")
			}
		}
	}
	return resp, nil
}

var logMu sync.Mutex

func writeLog(t0 time.Time, body, notes, resp *Obj) {
	if cfg.logPath == "" {
		return
	}
	entry := NewObj()
	entry.Set("t", float64(t0.UnixNano())/1e9)
	entry.Set("dt", float64(time.Since(t0).Milliseconds())/1000)
	entry.Set("request", body)
	for _, k := range notes.Keys() {
		entry.Set(k, notes.Get(k))
	}
	r := NewObj()
	var calls []any
	if msg, ok := withChoice(resp); ok && msg != nil {
		r.Set("content", msg.Get("content"))
		r.Set("reasoning", msg.Get("reasoning_content"))
		for _, c := range toolCalls(msg) {
			calls = append(calls, c.(*Obj).Get("function"))
		}
	} else {
		r.Set("content", nil)
		r.Set("reasoning", nil)
	}
	if calls == nil {
		calls = []any{}
	}
	r.Set("tool_calls", calls)
	entry.Set("response", r)
	entry.Set("usage", resp.Get("usage"))
	line := append([]byte(PyDumps(entry)), '\n')
	logMu.Lock()
	defer logMu.Unlock()
	f, err := os.OpenFile(cfg.logPath, os.O_APPEND|os.O_CREATE|os.O_WRONLY, 0o644)
	if err != nil {
		log.Printf("log: %v", err)
		return
	}
	f.Write(line)
	f.Close()
}

func jsonError(w http.ResponseWriter, status int, err error) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	b, _ := json.Marshal(map[string]any{"error": map[string]any{"message": err.Error()}})
	w.Write(b)
}

func handle(w http.ResponseWriter, req *http.Request) {
	raw, err := io.ReadAll(io.LimitReader(req.Body, 64<<20))
	if err != nil {
		jsonError(w, http.StatusBadRequest, err)
		return
	}
	if !(req.Method == http.MethodPost && strings.HasSuffix(req.URL.Path, "/chat/completions") && len(raw) > 0) {
		proxy(w, req, raw)
		return
	}
	v, err := Decode(raw)
	body, ok := v.(*Obj)
	if err != nil || !ok {
		jsonError(w, http.StatusBadRequest, fmt.Errorf("body is not a JSON object"))
		return
	}
	system := ""
	if m := msgAt(body, 0); m != nil && m.Str("role") == "system" {
		system = contentText(m.Get("content"))
	}
	h := NewHouse(system)
	model, persona := personaFor(body.Str("model"))
	if model != body.Str("model") {
		body.Set("model", model)
	}
	prepare(body)
	stream := truthy(body.Get("stream"))
	body.Del("stream")
	body.Del("stream_options")
	notes := NewObj()
	t0 := time.Now()
	resp, err := complete(body, h, notes, false, persona)
	if err != nil {
		log.Printf("upstream: %v", err)
		jsonError(w, http.StatusBadGateway, err)
		return
	}
	finishSpeech(resp)
	writeLog(t0, body, notes, resp)
	if _, ok := withChoice(resp); !ok {
		w.Header().Set("Content-Type", "application/json")
		w.WriteHeader(http.StatusInternalServerError)
		w.Write(Encode(resp))
		return
	}
	if !stream {
		w.Header().Set("Content-Type", "application/json")
		w.Write(Encode(resp))
		return
	}
	w.Header().Set("Content-Type", "text/event-stream")
	w.Write(asStream(resp, body.Str("model")))
}

// proxy forwards any other request (model list, health...) unchanged.
func proxy(w http.ResponseWriter, req *http.Request, raw []byte) {
	var rd io.Reader
	if len(raw) > 0 {
		rd = bytes.NewReader(raw)
	}
	out, err := http.NewRequest(req.Method, cfg.upstream+req.URL.RequestURI(), rd)
	if err != nil {
		jsonError(w, http.StatusBadRequest, err)
		return
	}
	out.Header.Set("Content-Type", "application/json")
	r, err := client.Do(out)
	if err != nil {
		jsonError(w, http.StatusBadGateway, err)
		return
	}
	defer r.Body.Close()
	if ct := r.Header.Get("Content-Type"); ct != "" {
		w.Header().Set("Content-Type", ct)
	}
	if req.Method == http.MethodGet && strings.HasSuffix(req.URL.Path, "/models") && r.StatusCode == http.StatusOK {
		body, err := io.ReadAll(r.Body)
		if err != nil {
			jsonError(w, http.StatusBadGateway, err)
			return
		}
		w.Header().Del("Content-Length")
		w.WriteHeader(r.StatusCode)
		w.Write(withPersonaModels(body))
		return
	}
	w.WriteHeader(r.StatusCode)
	io.Copy(w, r.Body)
}

func main() {
	loadConfig()
	addr := env("HOST", "127.0.0.1") + ":" + env("PORT", "8081")
	srv := &http.Server{Addr: addr, Handler: http.HandlerFunc(handle), ReadHeaderTimeout: 30 * time.Second}
	log.Printf("ha-shim listening on %s, upstream %s", addr, cfg.upstream)
	log.Fatal(srv.ListenAndServe())
}
