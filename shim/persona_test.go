package main

import (
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func withPersonaDir(t *testing.T) {
	t.Helper()
	loadConfig()
	dir := t.TempDir()
	os.WriteFile(filepath.Join(dir, "glados.txt"), []byte("Parle comme GLaDOS.\n"), 0o644)
	os.WriteFile(filepath.Join(dir, "notes.md"), []byte("ignored"), 0o644)
	cfg.personaDir = dir
}

func TestPersonaFor(t *testing.T) {
	withPersonaDir(t)
	for _, c := range []struct{ model, base, persona string }{
		{"bonsai-9b-glados", "bonsai-9b", "Parle comme GLaDOS."},
		{"bonsai-9b", "bonsai-9b", ""},
		{"glados", "glados", ""},
		{"bonsai-9b-notes", "bonsai-9b-notes", ""},
	} {
		if base, persona := personaFor(c.model); base != c.base || persona != c.persona {
			t.Errorf("personaFor(%q) = %q, %q; want %q, %q", c.model, base, persona, c.base, c.persona)
		}
	}
}

func TestPersonaModels(t *testing.T) {
	withPersonaDir(t)
	raw := `{"models":[{"name":"bonsai-9b","model":"bonsai-9b"}],"object":"list","data":[{"id":"bonsai-9b","object":"model"}]}`
	var got struct {
		Models []struct{ Name, Model string }
		Data   []struct{ ID string }
	}
	if err := json.Unmarshal(withPersonaModels([]byte(raw)), &got); err != nil {
		t.Fatal(err)
	}
	if len(got.Data) != 2 || got.Data[0].ID != "bonsai-9b" || got.Data[1].ID != "bonsai-9b-glados" {
		t.Errorf("data = %+v", got.Data)
	}
	if len(got.Models) != 2 || got.Models[1].Name != "bonsai-9b-glados" || got.Models[1].Model != "bonsai-9b-glados" {
		t.Errorf("models = %+v", got.Models)
	}
}

// The style reaches llama-server only when the model words its answer after a tool result, under the
// upstream model name.
func TestPersonaRequest(t *testing.T) {
	withPersonaDir(t)
	var seen []*Obj
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		raw, _ := io.ReadAll(r.Body)
		v, _ := Decode(raw)
		seen = append(seen, v.(*Obj))
		io.WriteString(w, `{"choices":[{"index":0,"finish_reason":"stop","message":{"role":"assistant","content":"C'est fait."}}]}`)
	}))
	defer upstream.Close()
	cfg.upstream = upstream.URL
	send := func(last string) *Obj {
		body := `{"model":"bonsai-9b-glados","messages":[{"role":"system","content":"Tu es l'assistant."},` +
			`{"role":"user","content":"Allume la cuisine"}` + last + `]}`
		rec := httptest.NewRecorder()
		handle(rec, httptest.NewRequest(http.MethodPost, "/v1/chat/completions", strings.NewReader(body)))
		if rec.Code != http.StatusOK {
			t.Fatalf("status %d: %s", rec.Code, rec.Body)
		}
		return seen[len(seen)-1]
	}
	first := send("")
	if first.Str("model") != "bonsai-9b" || strings.Contains(msgAt(first, 0).Str("content"), "GLaDOS") {
		t.Errorf("tool step: model %q, system %q", first.Str("model"), msgAt(first, 0).Str("content"))
	}
	after := send(`,{"role":"assistant","content":"","tool_calls":[{"id":"c1","type":"function","function":{"name":"HassTurnOn","arguments":"{}"}}]},{"role":"tool","tool_call_id":"c1","content":"ok"}`)
	if after.Str("model") != "bonsai-9b" || !strings.HasSuffix(msgAt(after, 0).Str("content"), "Parle comme GLaDOS.") {
		t.Errorf("answer step: model %q, system %q", after.Str("model"), msgAt(after, 0).Str("content"))
	}
}
