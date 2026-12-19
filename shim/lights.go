package main

import (
	"fmt"
	"strings"
)

// "Quelles lumières sont allumées ?" is answered from the states in the prompt. The 9B model listed covers
// as lights, invented rooms and looped until the token limit (over 1,000 characters read aloud).

var (
	reLightsQuestion = mustRe(`(?i)\b(quel(le)?s?|est-ce qu|y a-t-il|il y a|reste-t-il|combien)\b.*\b(lumi[eè]res?|lampes?)\b.*\ballum[ée]`)
	reLitLine        = mustRe(`(?m)^\s*- (.+?) \((.+?)\) : allum[ée]`)
)

// lightsAnswer returns the spoken answer to a question about which lights are on, or "" for anything else.
func lightsAnswer(text, prompt string, h *House) string {
	if !reLightsQuestion.Search(text) || !reQuestionOnly.Search(text) || reCommand.Search(text) {
		return ""
	}
	scope, areas := lightsScope(text, h)
	type lit struct{ name, area string }
	var on []lit
	for _, m := range reLitLine.FindAll(prompt) {
		name, area := strings.TrimSpace(m[1]), strings.TrimSpace(m[2])
		if areas != nil && !contains(areas, area) {
			continue
		}
		for _, d := range h.Devices {
			if d.Domain == "light" && d.hasName(name) && d.area() == area {
				on = append(on, lit{name, area})
				break
			}
		}
	}
	if len(on) == 0 {
		return fmt.Sprintf("Aucune lumière n'est allumée%s.", scope)
	}
	// Grouped by room, in the order of the prompt: "Plafonnier et LED gaming (chambre de Léo)".
	var order []string
	byArea := map[string][]string{}
	for _, l := range on {
		if _, ok := byArea[l.area]; !ok {
			order = append(order, l.area)
		}
		byArea[l.area] = append(byArea[l.area], l.name)
	}
	const most = 5
	var parts []string
	shown := 0
	for _, a := range order {
		names := byArea[a]
		if shown+len(names) > most {
			names = names[:max(0, most-shown)]
		}
		if len(names) == 0 {
			break
		}
		shown += len(names)
		part := joinFr(names)
		if areas == nil || len(areas) > 1 {
			part += " (" + lowerFirst(a) + ")"
		}
		parts = append(parts, part)
	}
	head := "Une seule lumière allumée"
	if len(on) > 1 {
		head = fmt.Sprintf("%d lumières allumées", len(on))
	}
	out := head + scope + " : " + strings.Join(parts, ", ")
	if rest := len(on) - shown; rest > 0 {
		out += fmt.Sprintf(" et %d autre%s", rest, map[bool]string{true: "s"}[rest > 1])
	}
	return out + "."
}

// lightsScope finds where the question looks: a floor, rooms, "ici" (the satellite's room) or the house.
func lightsScope(text string, h *House) (string, []string) {
	padded := " " + norm(text) + " "
	for key, areas := range h.floors {
		if strings.Contains(padded, " "+key+" ") {
			switch key {
			case "etage":
				return " à l'étage", areas
			case "rez chaussee":
				return " au rez-de-chaussée", areas
			case "exterieur":
				return " à l'extérieur", areas
			}
			return " (" + key + ")", areas
		}
	}
	if areas := mentionedAreas(text, h); len(areas) > 0 {
		return " (" + lowerFirst(strings.Join(areas, ", ")) + ")", areas
	}
	if h.SatArea != "" && strings.Contains(padded, " ici ") {
		return " ici", []string{h.SatArea}
	}
	return "", nil
}

func joinFr(names []string) string {
	if len(names) == 1 {
		return names[0]
	}
	return strings.Join(names[:len(names)-1], ", ") + " et " + names[len(names)-1]
}

func lowerFirst(s string) string {
	r := []rune(s)
	if len(r) > 1 && !(r[1] >= 'A' && r[1] <= 'Z') {
		r[0] = []rune(strings.ToLower(string(r[0])))[0]
	}
	return string(r)
}
