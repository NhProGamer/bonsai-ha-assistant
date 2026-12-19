package main

import (
	"sort"
	"strconv"
	"strings"
)

type Device struct {
	Names  []string
	Domain string
	Areas  []string
}

func (d *Device) area() string {
	if len(d.Areas) == 0 {
		return ""
	}
	return d.Areas[0]
}

func (d *Device) hasName(n string) bool { return contains(d.Names, n) }

type areaKey struct {
	words []string
	area  string
}

// House is what the system prompt says about the home: devices, floors, who speaks and from where.
type House struct {
	Devices     []*Device
	areaOrder   []string          // normalized area names, first-seen order
	areas       map[string]string // normalized name or alias -> area name
	floors      map[string][]string
	unavailable map[string]bool
	OwnRoom     string
	SatArea     string
	setpoints   map[[2]string]float64
	areaKeys    []areaKey
	vocab       map[string]bool
}

var (
	reDevLine  = mustRe(`^(- |  )(names|domain|areas): ?(.*)$`)
	reFloors   = mustRe(`[ÉE]tages ?:\n((?:- .+\n?)+)`)
	reFloorRow = mustRe(`^- (.+?) : (.+)`)
	reUnavail  = mustRe(`(?m)^\s*- (.+?) \(.+?\) : indisponible`)
	reOwnRoom  = mustRe(`Sa chambre est la pi[èe]ce « ([^»]+) »`)
	reSatRoom  = mustRe(`depuis la pi[èe]ce « ([^»]+) »`)
	reSetpoint = mustRe(`(?m)^- (.+?) \((.+?)\) : [^\n]*?consigne ([0-9.,]+) ?°C`)
	reBedroom  = mustRe(`^Chambre (?:de |d')([A-ZÉÈ]\w+)$`)
)

func NewHouse(system string) *House {
	h := &House{areas: map[string]string{}, floors: map[string][]string{}, unavailable: map[string]bool{},
		setpoints: map[[2]string]float64{}, vocab: map[string]bool{}}
	if start := strings.Index(system, "Static Context"); start >= 0 {
		var cur *Device
		for _, line := range strings.Split(system[start:], "\n") {
			m := reDevLine.Find(strings.TrimSuffix(line, "\r"))
			if m == nil {
				continue
			}
			if m[1] == "- " {
				cur = &Device{}
				h.Devices = append(h.Devices, cur)
			}
			if cur == nil {
				continue
			}
			val := strings.Trim(strings.TrimSpace(m[3]), `'"`)
			if m[2] == "domain" {
				cur.Domain = val
				continue
			}
			var list []string
			for _, v := range strings.Split(val, ", ") {
				if v = strings.TrimSpace(v); v != "" {
					list = append(list, v)
				}
			}
			if m[2] == "names" {
				cur.Names = list
			} else {
				cur.Areas = list
			}
		}
	}
	for _, d := range h.Devices {
		for _, a := range d.Areas {
			k := norm(a)
			if _, ok := h.areas[k]; !ok {
				h.areas[k] = d.Areas[0]
				h.areaOrder = append(h.areaOrder, k)
			}
		}
	}
	if m := reFloors.Find(system); m != nil {
		for _, line := range strings.Split(m[1], "\n") {
			if fm := reFloorRow.Find(line); fm != nil {
				var list []string
				for _, a := range strings.Split(fm[2], ",") {
					list = append(list, strings.TrimSpace(a))
				}
				h.floors[norm(fm[1])] = list
			}
		}
	}
	for _, m := range reUnavail.FindAll(system) {
		h.unavailable[norm(m[1])] = true
	}
	if m := reOwnRoom.Find(system); m != nil {
		h.OwnRoom = strings.TrimSpace(m[1])
	}
	if m := reSatRoom.Find(system); m != nil {
		h.SatArea = strings.TrimSpace(m[1])
	}
	for _, m := range reSetpoint.FindAll(system) {
		if v, err := strconv.ParseFloat(strings.ReplaceAll(m[3], ",", "."), 64); err == nil {
			h.setpoints[[2]string{norm(m[1]), norm(m[2])}] = v
		}
	}
	for _, d := range h.Devices {
		for _, a := range d.Areas {
			full := strings.Fields(norm(strings.NewReplacer("'", " ", "-", " ").Replace(a)))
			h.areaKeys = append(h.areaKeys, areaKey{full, d.Areas[0]})
			if m := reBedroom.Find(a); m != nil {
				h.areaKeys = append(h.areaKeys, areaKey{strings.Fields(norm(m[1])), d.Areas[0]})
			}
		}
	}
	for _, d := range h.Devices {
		for _, n := range append(append([]string{}, d.Names...), d.Areas...) {
			for s := range stems(n) {
				h.vocab[s] = true
			}
		}
	}
	return h
}

func (h *House) knownArea(normalized string) bool {
	_, ok := h.areas[normalized]
	return ok
}

// Area maps a room as the model wrote it to the exact area name.
func (h *House) Area(value string) string {
	for _, part := range append([]string{value}, strings.Split(value, ",")...) {
		if a, ok := h.areas[norm(part)]; ok {
			return a
		}
	}
	best, bestR := "", -1.0
	nv := norm(value)
	for _, k := range h.areaOrder {
		if r := ratio(nv, k); r > bestR {
			best, bestR = k, r
		}
	}
	if best != "" && bestR >= 0.8 {
		return h.areas[best]
	}
	return value
}

// FloorAreas expands a floor or "the whole house" into its areas; nil when value is not one.
func (h *House) FloorAreas(value string, domains []string) []string {
	key := norm(value)
	var areas []string
	switch {
	case key == "maison" || key == "toute maison" || key == "partout" || key == "tout":
		seen := map[string]bool{}
		for _, d := range h.Devices {
			if a := d.area(); a != "" && !seen[a] {
				seen[a] = true
				areas = append(areas, a)
			}
		}
		sort.Strings(areas)
	default:
		f, ok := h.floors[key]
		if !ok {
			return nil
		}
		areas = f
	}
	if len(domains) > 0 {
		var kept []string
		for _, a := range areas {
			for _, d := range h.Devices {
				if contains(domains, d.Domain) && d.area() == a {
					kept = append(kept, a)
					break
				}
			}
		}
		areas = kept
	}
	if areas == nil {
		areas = []string{}
	}
	return areas
}

type nameHit struct {
	name string
	dev  *Device
}

// Name returns the exact device name for what the model wrote, and the device when it is unique.
func (h *House) Name(value, area string, domains []string) (string, *Device) {
	var pool []*Device
	for _, d := range h.Devices {
		if len(domains) == 0 || contains(domains, d.Domain) {
			pool = append(pool, d)
		}
	}
	if len(pool) == 0 {
		pool = h.Devices
	}
	var local []*Device
	if area != "" {
		for _, d := range pool {
			if d.area() == area {
				local = append(local, d)
			}
		}
	}
	parts := []string{value}
	for _, p := range strings.Split(value, ",") {
		if strings.TrimSpace(p) != "" && p != value {
			parts = append(parts, p)
		}
	}
	exact := func(group []*Device) []nameHit {
		var hits []nameHit
		for _, d := range group {
			for _, n := range d.Names {
				for _, p := range parts {
					if norm(n) == norm(p) {
						hits = append(hits, nameHit{n, d})
					}
				}
			}
		}
		return hits
	}
	fuzzy := func(group []*Device) *nameHit {
		type ranked struct {
			s float64
			n string
			d *Device
		}
		var rs []ranked
		for _, d := range group {
			for _, n := range d.Names {
				best := -1.0
				for _, p := range parts {
					if s := score(p, n); s > best {
						best = s
					}
				}
				rs = append(rs, ranked{best, n, d})
			}
		}
		sort.SliceStable(rs, func(i, j int) bool { return rs[i].s > rs[j].s })
		if len(rs) > 0 && rs[0].s >= 0.75 && (len(rs) == 1 || rs[0].s-rs[1].s >= 0.05 || rs[1].d == rs[0].d) {
			return &nameHit{rs[0].n, rs[0].d}
		}
		return nil
	}
	if len(local) > 0 {
		if hits := exact(local); len(hits) > 0 {
			return hits[0].name, hits[0].dev
		}
		if hit := fuzzy(local); hit != nil {
			return hit.name, hit.dev
		}
	}
	for _, group := range [][]*Device{pool, h.Devices} {
		if hits := exact(group); len(hits) > 0 {
			for _, x := range hits[1:] {
				if x.dev != hits[0].dev {
					return hits[0].name, nil
				}
			}
			return hits[0].name, hits[0].dev
		}
	}
	if hit := fuzzy(pool); hit != nil {
		return hit.name, hit.dev
	}
	return value, nil
}

func (h *House) deviceArea(name string) string {
	for _, d := range h.Devices {
		if d.hasName(name) && len(d.Areas) > 0 {
			return d.Areas[0]
		}
	}
	return ""
}

// mentionedAreas lists the areas the text names, plus the speaker's room for "ma chambre", "mon volet"...
func mentionedAreas(text string, h *House) []string {
	ws := strings.Fields(norm(strings.NewReplacer("-", " ", "'", " ").Replace(text)))
	var found []string
	for _, k := range h.areaKeys {
		n := len(k.words)
		hit := false
		for i := 0; i+n <= len(ws) && !hit; i++ {
			hit = true
			for j := 0; j < n; j++ {
				if ws[i+j] != k.words[j] {
					hit = false
					break
				}
			}
		}
		if n == 0 {
			hit = true
			if len(ws) < 0 {
				hit = false
			}
		}
		if hit && !contains(found, k.area) {
			found = append(found, k.area)
		}
	}
	if h.OwnRoom != "" && rePossessive.Search(text) && !contains(found, h.OwnRoom) {
		found = append(found, h.OwnRoom)
	}
	return found
}

// missing returns a sentence when the request names a device or room the house does not have.
func missing(text string, h *House) string {
	if len(h.Devices) == 0 {
		return ""
	}
	clean := norm(strings.NewReplacer("-", " ", "'", " ").Replace(text))
	t := " " + clean + " "
	var all []string
	for _, d := range h.Devices {
		for _, n := range append(append([]string{}, d.Names...), d.Areas...) {
			all = append(all, norm(strings.ReplaceAll(n, "-", " ")))
		}
	}
	names := strings.Join(all, " | ")
	for _, w := range appliances {
		if strings.Contains(t, " "+w+" ") && !strings.Contains(names, w) {
			label := w
			if strings.Contains(w, " ") {
				label = strings.ReplaceAll(w, " ", "-")
			}
			return "Il n'y a pas de " + label + " connecté dans la maison."
		}
	}
	areaWords := map[string]bool{}
	for k := range h.areas {
		for _, w := range strings.Fields(k) {
			areaWords[w] = true
		}
	}
	for _, p := range places {
		if !strings.Contains(t, " "+p+" ") {
			continue
		}
		all := true
		for _, w := range strings.Fields(p) {
			if !areaWords[w] {
				all = false
			}
		}
		if !all {
			return "Il n'y a pas de pièce « " + p + " » dans la maison."
		}
	}
	areas := mentionedAreas(text, h)
	if len(areas) == 0 {
		return ""
	}
	for _, w := range strings.Fields(clean) {
		nn, ok := nouns[w]
		if !ok {
			continue
		}
		found := false
		for _, d := range h.Devices {
			if d.Domain != nn.domain || len(d.Areas) == 0 || !contains(areas, d.Areas[0]) {
				continue
			}
			if nn.needed == "" {
				found = true
				break
			}
			for _, n := range d.Names {
				if strings.Contains(norm(n), nn.needed) {
					found = true
					break
				}
			}
			if found {
				break
			}
		}
		if !found {
			quoted := make([]string, len(areas))
			for i, a := range areas {
				quoted[i] = "« " + a + " »"
			}
			var label string
			if nn.needed == "" {
				label = map[string]string{"light": "lumière", "cover": "volet", "climate": "chauffage", "fan": "ventilateur",
					"media_player": "enceinte ni de télé"}[nn.domain]
			} else {
				label = w
				if l, ok := map[string]string{"tele": "télé", "television": "télévision", "tv": "télé"}[w]; ok {
					label = l
				}
			}
			return "Il n'y a pas de " + label + " dans la pièce " + strings.Join(quoted, " ni ") + "."
		}
	}
	return ""
}
