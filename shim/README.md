# ha-shim

Proxy entre Home Assistant et llama-server, qui corrige ce qu'un modèle de 9B rate avec les outils de Home
Assistant (la liste complète est en tête de `main.go`). Il peut aussi donner une personnalité aux réponses
(`personas/`), seulement quand le modèle formule sa réponse après une action, pour ne pas fausser le choix des
outils. Binaire statique de 7,6 Mo, sans dépendance, qui occupe
7 Mo de RAM au repos et 15 Mo au plus sous charge.

## Image Docker

`ghcr.io/nhprogamer/ha-shim:latest`, pour linux/amd64 et linux/arm64 (Raspberry Pi 4/5), publiée à chaque
modification de `shim/` sur `main`. Elle écoute sur 8081 et vise `http://llama:8080` par défaut :

```bash
docker run -d --name ha-shim -p 8081:8081 -e UPSTREAM=http://<ip-du-pc>:8080 ghcr.io/nhprogamer/ha-shim:latest
```

## Compiler

Go 1.24 ou plus récent, bibliothèque standard uniquement :

```bash
CGO_ENABLED=0 go build -trimpath -ldflags "-s -w" -o ha-shim .
```

Pour une autre machine : `GOOS=linux GOARCH=arm64` devant la même commande.

## Lancer

```bash
HOST=0.0.0.0 UPSTREAM=http://127.0.0.1:8080 ./ha-shim    # port 8081 -> llama-server sur 8080
```

Options (variables d'environnement, valeurs par défaut entre parenthèses) :

| Variable | Rôle |
|---|---|
| `HOST` (127.0.0.1), `PORT` (8081) | adresse d'écoute |
| `UPSTREAM` (http://127.0.0.1:8080) | llama-server |
| `RETRY` (1) | relance en imposant un outil quand le modèle annonce une action sans la faire |
| `FIX_ARGS` (1) | correction des noms, pièces, étages, « ma chambre », consignes, volets... |
| `MISSING` (1) | réponse directe pour un appareil ou une pièce inexistants |
| `CALC_FACTS` (1) | calculs et dates exacts donnés au modèle |
| `SMART_THINK` (1), `SMART_BUDGET` (1024) | réflexion seulement pour les questions de calcul |
| `CONFIRM_UNLOCK` (1) | confirmation avant tout déverrouillage |
| `VACUUM_START` (1) | nettoyage d'une pièce -> démarrage de l'aspirateur |
| `MAX_STEPS` (3), `MAX_TOKENS` (400) | limite d'appels d'outils par demande, tokens générés par étape |
| `STATE_ANSWERS` (1) | répond lui-même à « quelles lumières sont allumées (ici, à l'étage, dans la cuisine) ? » à partir des états du prompt |
| `CLEAN_SPEECH` (1) | retire emojis et markdown de la réponse, qui est lue à voix haute |
| `MAX_SENTENCES` (2), `MAX_SPEECH_CHARS` (200) | longueur maximale de la réponse prononcée (0 = sans limite) |
| `STRIP_PARAMS` (floor,device_class) | paramètres d'outils retirés |
| `CTX_PLACE` (system) | où placer le bloc `<contexte>` du prompt |
| `THINK` (0), `THINK_BUDGET` (-1) | réflexion partout (déconseillé) |
| `PERSONA_DIR` (`/personas` dans l'image) | dossier de personnalités : chaque `<nom>.txt` est proposé à Home Assistant comme modèle `<modèle>-<nom>` |
| `PERSONA_FILE` | personnalité appliquée à tous les modèles sans suffixe |
| `LOG` | fichier JSONL des requêtes, pour le banc de test |

## Tests

```bash
go test ./...
```

`testdata/golden.json` contient des requêtes du banc de test et les réponses de la première version du shim,
écrite en Python : analyse de la maison, appareils inexistants, calculs, relances, corrections d'appels. Le
portage en Go a donné les mêmes résultats sur 41 118 cas réels et, de bout en bout, des requêtes identiques à
l'octet près vers le modèle, avant que la version Python soit retirée (elle reste dans l'historique Git). Pour
un changement de comportement voulu, mettre à jour les cas concernés de ce fichier. La vraie mesure de qualité
reste le banc de test Home Assistant (`../bench`).

Deux points du code sont délicats :

- l'ordre des clés JSON est conservé (type `Obj`), car les schémas d'outils sont écrits dans le prompt dans cet
  ordre ; les arguments d'outils sont réécrits avec les séparateurs `", "` et `": "` ;
- `\b` et `\w` de Go ne connaissent que l'ASCII ; les lettres accentuées du texte et des motifs sont remplacées
  par `_` avant la recherche (voir `fold`), pour qu'un mot accentué reste un mot.

`unitab.go` est produit par `gen_unitab.py` (table des accents de Unicode, via Python).
