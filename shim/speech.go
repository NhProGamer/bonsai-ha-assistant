package main

import (
	"strings"
	"unicode"
	"unicode/utf8"
)

// Spoken answers: the model sometimes adds emojis or markdown, or recites the states it was given. Text-to-
// speech reads all of it, so the final answer is cleaned and cut here rather than asked for in the prompt.

var (
	// A tool call the model wrote as text: never read aloud.
	reToolBlock   = mustRe(`(?s)<tool_call>.*?(</tool_call>|$)|<function=[^>]*>.*?(</function>|$)`)
	reToolMarkup  = mustRe(`</?(tool_call|function|parameter)[^>]*>`)
	reSentenceEnd = mustRe(`[.!?…]+["»)]?\s+`)
	reMarkdown    = mustRe(`(?m)^\s*(#+|[-*•]|\d+[.)])\s+`)
	reSpaces      = mustRe(`\s+`)
)

func isEmoji(r rune) bool {
	switch {
	case r >= 0x1F000 && r <= 0x1FAFF, // pictographs, emoticons, transport, flags, supplemental symbols
		r >= 0x2600 && r <= 0x27BF, // miscellaneous symbols, dingbats
		r >= 0x2B00 && r <= 0x2BFF, // arrows and stars used as emojis
		r == 0x200D, r == 0x20E3,   // joiner, keycap
		r >= 0xFE00 && r <= 0xFE0F, // variation selectors
		r == 0x2122, r == 0x2139, r == 0x3030, r == 0x303D:
		return true
	}
	return false
}

// anyUnlock reports whether one of the calls unlocks a door.
func anyUnlock(calls []*Obj, h *House) bool {
	for _, c := range calls {
		if isUnlock(c, h) != "" {
			return true
		}
	}
	return false
}

// cleanSpeech removes emojis, markdown and tool call markup and puts the answer on one line.
func cleanSpeech(s string) string {
	s = reToolBlock.re.ReplaceAllString(s, "")
	s = reToolMarkup.re.ReplaceAllString(s, "")
	s = reMarkdown.re.ReplaceAllString(s, "")
	s = strings.NewReplacer("**", "", "__", "", "`", "", "*", "").Replace(s)
	var b strings.Builder
	for _, r := range s {
		if !isEmoji(r) {
			b.WriteRune(r)
		}
	}
	lines := strings.Split(b.String(), "\n")
	var kept []string
	for _, l := range lines {
		l = strings.TrimSpace(l)
		if l == "" {
			continue
		}
		// A list item without final punctuation becomes a clause of one sentence.
		if n := len(kept); n > 0 {
			if last, _ := utf8.DecodeLastRuneInString(kept[n-1]); !strings.ContainsRune(".!?…:,;", last) {
				kept[n-1] += ","
			}
		}
		kept = append(kept, l)
	}
	return strings.TrimSpace(reSpaces.re.ReplaceAllString(strings.Join(kept, " "), " "))
}

// shortenSpeech keeps the first maxSentences sentences and at most maxChars characters, cut at a word. A
// long answer that asks a question ("Plafonnier salon : allumé, ... Quel plafonnier ? Précisez la pièce.")
// keeps only the question, which is what the user must hear.
func shortenSpeech(s string, maxSentences, maxChars int) string {
	ends := reSentenceEnd.re.FindAllStringIndex(s, -1)
	tooLong := (maxSentences > 0 && len(ends) >= maxSentences && ends[maxSentences-1][1] < len(s)) ||
		(maxChars > 0 && utf8.RuneCountInString(s) > maxChars)
	if q := strings.IndexByte(s, '?'); tooLong && q >= 0 {
		end := q + 1
		start := 0
		for _, e := range ends {
			if e[1] <= q {
				start = e[1]
			}
		}
		// A list joined into one sentence has no full stop before the question: start after the last comma.
		if maxChars > 0 && utf8.RuneCountInString(s[start:end]) > maxChars {
			if i := strings.LastIndex(s[start:q], ", "); i >= 0 {
				start += i + 2
			}
		}
		if q := strings.TrimSpace(s[start:end]); q != "" && (maxChars <= 0 || utf8.RuneCountInString(q) <= maxChars) {
			r := []rune(q)
			return strings.ToUpper(string(r[0])) + string(r[1:])
		}
	}
	if maxSentences > 0 {
		ends := reSentenceEnd.re.FindAllStringIndex(s, -1)
		if len(ends) >= maxSentences && ends[maxSentences-1][1] < len(s) {
			s = strings.TrimSpace(s[:ends[maxSentences-1][1]])
		}
	}
	if maxChars > 0 && utf8.RuneCountInString(s) > maxChars {
		cut := string([]rune(s)[:maxChars])
		if i := strings.LastIndexAny(cut, ".!?…"); i > maxChars/2 {
			cut = cut[:i+1]
		} else {
			if i := strings.LastIndexFunc(cut, unicode.IsSpace); i > 0 {
				cut = cut[:i]
			}
			cut = strings.TrimRight(cut, " ,;:-–") + "…"
		}
		s = cut
	}
	return s
}

// finishSpeech applies cleanSpeech and shortenSpeech to an answer without tool calls.
func finishSpeech(resp *Obj) {
	msg, ok := withChoice(resp)
	if !ok || msg == nil || truthy(msg.Get("tool_calls")) {
		return
	}
	text, ok := msg.Get("content").(string)
	if !ok || text == "" {
		return
	}
	if cfg.cleanSpeech {
		text = cleanSpeech(text)
		if text == "" {
			text = "Je n'ai pas compris la demande, peux-tu reformuler ?"
		}
	}
	text = shortenSpeech(text, cfg.maxSentences, cfg.maxSpeechChars)
	msg.Set("content", text)
}
