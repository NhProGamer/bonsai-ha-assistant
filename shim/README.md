# ha-shim (Go)

Portage en Go de `../ha_shim.py`, même comportement et mêmes options, sans dépendance : un binaire statique de
7,6 Mo qui occupe 7 Mo de RAM au repos et 15 Mo au plus sous charge, contre 46 à 48 Mo pour la version Python.

## Compiler

Go 1.24 ou plus récent, bibliothèque standard uniquement :

```bash
cd shim
CGO_ENABLED=0 go build -trimpath -ldflags "-s -w" -o ha-shim .
```

Pour une autre machine (Raspberry Pi 4/5, par exemple) : `GOOS=linux GOARCH=arm64` devant la même commande.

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
| `MAX_STEPS` (3), `MAX_TOKENS` (400) | limite d'appels d'outils par demande, longueur des réponses |
| `STRIP_PARAMS` (floor,device_class) | paramètres d'outils retirés |
| `CTX_PLACE` (system) | où placer le bloc `<contexte>` du prompt |
| `THINK` (0), `THINK_BUDGET` (-1) | réflexion partout (déconseillé) |
| `LOG` | fichier JSONL des requêtes, pour le banc de test |

## Parité avec la version Python

Les deux versions sont vérifiées l'une contre l'autre sur des requêtes réelles du banc de test (voir
`parity/README.md`) :

- fonctions pures : 41 118 cas (analyse de la maison, appareils inexistants, calculs, relances, corrections
  d'appels, score de similarité) et 380 calculs synthétiques, 0 différence ;
- de bout en bout, avec un faux llama-server : 1 530 requêtes, réponses à Home Assistant, requêtes au LLM
  (identiques à l'octet) et logs identiques.

Deux points du portage sont délicats :

- l'ordre des clés JSON est conservé (type `Obj`), car les schémas d'outils sont écrits dans le prompt dans cet
  ordre ; les arguments d'outils sont réécrits au format de `json.dumps` de Python ;
- `\b` et `\w` de Go ne connaissent que l'ASCII ; les lettres accentuées du texte et des motifs sont remplacées
  par `_` avant la recherche (voir `fold`), ce qui reproduit le comportement de Python sur les mots accentués.
