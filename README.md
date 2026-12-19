# Bonsai 9B comme assistant Home Assistant

Configuration testée sur Home Assistant 2026.12 (intégration native **llama.cpp**), RTX 3060.
Trois pièces : le serveur LLM, le shim (proxy correcteur) et le prompt. Le plus simple est Docker Compose
(serveur et shim d'un coup) ; l'installation sans Docker est décrite ensuite.

## Démarrage rapide avec Docker (recommandé)

Tout tourne sur le PC qui a la carte graphique : `llama-server` (notre fork de llama.cpp, avec le modèle
téléchargé depuis Hugging Face) et le shim, que Home Assistant appelle sur le port 8081.

```
Home Assistant ──► shim :8081 ──► llama-server :8080 (GPU) ──► modèle Bonsai 9B (Hugging Face, 2,2 Go)
```

### Prérequis

- Une carte NVIDIA RTX 30xx (l'image est compilée pour cette génération uniquement, sm_86), 4 Go de VRAM libres.
- Le pilote NVIDIA 570 ou plus récent (l'image utilise CUDA 12.8) : `nvidia-smi` doit répondre.
- Docker avec le plugin Compose, et le NVIDIA Container Toolkit, qui donne le GPU aux conteneurs. Sur
  Ubuntu ou Debian :
  ```bash
  curl -fsSL https://nvidia.github.io/libnvidia-container/gpgkey \
    | sudo gpg --dearmor -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg
  curl -fsSL https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list \
    | sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' \
    | sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list
  sudo apt-get update && sudo apt-get install -y nvidia-container-toolkit
  sudo nvidia-ctk runtime configure --runtime=docker && sudo systemctl restart docker
  docker run --rm --gpus all ubuntu nvidia-smi     # doit afficher la carte
  ```

### Lancer

```bash
git clone https://github.com/NhProGamer/bonsai-ha-assistant && cd bonsai-ha-assistant
docker compose up -d
```

Au premier démarrage, `llama-server` télécharge le modèle
([NhPro/Ternary-Bonsai-2-9B-MTP-GGUF](https://huggingface.co/NhPro/Ternary-Bonsai-2-9B-MTP-GGUF)) dans le
volume `models`, puis le charge sur le GPU ; le shim démarre quand le serveur est prêt. Suivre le démarrage :

```bash
docker compose logs -f llama     # attendre « model loaded » puis « listening on http://0.0.0.0:8080 »
docker compose ps                # llama doit être « healthy », shim « running »
```

### Vérifier

```bash
curl http://localhost:8081/v1/models
curl http://localhost:8081/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"Combien font 12 fois 7 ?"}]}'
```

La deuxième commande doit renvoyer une réponse avec 84. Ensuite, brancher Home Assistant sur
`http://<ip-du-pc>:8081/v1` (section 3 ci-dessous) ; c'est la seule adresse dont HA a besoin.

### Mettre à jour, arrêter

```bash
docker compose pull && docker compose up -d     # nouvelles images du fork et du shim
docker compose down                             # arrêter (le modèle reste dans le volume models)
```

### En cas de problème

- `could not select device driver "nvidia"` : le NVIDIA Container Toolkit n'est pas installé ou Docker n'a pas
  été redémarré après `nvidia-ctk runtime configure`.
- `no kernel image is available for execution on the device` : la carte n'est pas une RTX 30xx. Changer
  `CUDA_DOCKER_ARCH` dans `.github/workflows/docker-rtx3060.yml` du fork (89 pour une RTX 40xx) et reconstruire
  l'image, ou compiler llama.cpp soi-même (section 1).
- Le shim reste en attente (`Created`) : `llama` n'est pas encore « healthy » ; voir ses logs (téléchargement,
  manque de VRAM).
- Home Assistant sur une autre machine n'arrive pas à joindre le port 8081 : ouvrir ce port dans le pare-feu du PC.
- Pour régler une option du shim (`shim/README.md`), l'ajouter sous `environment:` du service `shim` dans
  `docker-compose.yml`, puis `docker compose up -d`.

## Installation sans Docker

### 1. Lancer le serveur LLM (sur le PC avec la 3060)

```bash
LLAMA_BIN=/chemin/llama.cpp/build/bin MODEL=/chemin/Ternary-Bonsai-2-9B-PTQ1_0-MTP-Q4_0-dh64k.gguf \
HOST=0.0.0.0 ./serve-ha.sh     # port 8080, 32k de contexte, KV q8_0, ~3,9 Go de VRAM
```

- Modèle : [NhPro/Ternary-Bonsai-2-9B-MTP-GGUF](https://huggingface.co/NhPro/Ternary-Bonsai-2-9B-MTP-GGUF)
  (Ternary Bonsai 2 9B PTQ1_0 + tête MTP + tête de draft 64k, 2,2 Go). Pour le refaire soi-même : `model/README.md`.
- Moteur : le fork llama.cpp de PrismML ([PrismML-Eng/llama.cpp](https://github.com/PrismML-Eng/llama.cpp)),
  seul à connaître le format PTQ1_0. Compiler `llama-server` avec CUDA.
  **Correctif nécessaire pour Home Assistant** : la conversion des schémas d'outils en grammaire transforme un
  `allOf` de valeurs simples en objet vide ; `HassSetPosition` (volets) et `HassFanSetSpeed` (ventilateurs)
  reçoivent alors toujours `{}`. Le correctif, et des optimisations CUDA pour RTX 30xx (237 t/s en décodage sur une
  3060 au lieu de 225), sont sur la branche
  [`rtx3060-fixes`](https://github.com/NhProGamer/llama.cpp/tree/rtx3060-fixes) du fork NhProGamer/llama.cpp :
  ```bash
  git clone -b rtx3060-fixes https://github.com/NhProGamer/llama.cpp && cd llama.cpp
  cmake -B build -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=86 && cmake --build build -j --target llama-server
  ```
- `--checkpoint-every-nt 512` est important : le modèle est hybride (couches récurrentes), llama-server ne peut
  reprendre son cache qu'à un checkpoint. Sans lui, chaque changement d'utilisateur ou d'état recalcule les
  8 500 tokens du prompt (5 s) ; avec, la latence p90 passe à 2,1 s.

### 2. Lancer le shim (indispensable)

Un binaire Go statique, sans dépendance (7 Mo de RAM au repos, 15 Mo au plus). Seul avec Docker (amd64 et
arm64, par exemple sur la machine de Home Assistant) :

```bash
docker run -d -p 8081:8081 -e UPSTREAM=http://<ip-du-pc>:8080 ghcr.io/nhprogamer/ha-shim:latest
```

Ou compilé (Go 1.24 ou plus récent) :

```bash
cd shim && CGO_ENABLED=0 go build -trimpath -ldflags "-s -w" -o ha-shim .
HOST=0.0.0.0 ./ha-shim           # port 8081 -> 8080
```

Options et détails : `shim/README.md`.

Ce qu'il corrige :
- noms et pièces : une seule valeur exacte au lieu de « Salon, séjour », noms partiels ou mal orthographiés, mauvais domaine ;
- un étage ou « toute la maison » donné comme pièce devient un appel par pièce ;
- un satellite vocal sans pièce précisée : la pièce du satellite est utilisée ;
- « ma chambre », « ma télé »… sont recalés sur la chambre de la personne qui parle ;
- consignes relatives (« monte le chauffage ») et pourcentages de volets ;
- le modèle annonce une action sans la faire, ou répond à une question sans lire les capteurs : la requête est relancée en imposant un outil ;
- alarme, capteurs, appareils indisponibles : refus clair au lieu d'un faux succès ;
- **déverrouiller une porte demande toujours une confirmation** (« Tu confirmes ? » → « oui ») ;
- **appareil ou pièce inexistants** (« la télé de la cuisine », « le four », « la cave ») : réponse directe
  « il n'y a pas de … », sans rien allumer d'autre à la place ;
- **calculs et dates** : opérations, pourcentages, °F/°C, « dans N jours », jours avant une fête, heures avant
  minuit sont calculés exactement par le shim ; la réflexion n'est activée que pour ces questions ;
- **demandes implicites** : relance quand le modèle propose au lieu d'agir ; un script sans rapport ou un appareil
  hors de la pièce visée (pièce citée, sinon celle du satellite) est bloqué et le modèle a une seconde chance ;
  « sauf X » est respecté ; « je gèle » ou « je n'entends rien » corrigent le sens d'un réglage raté ;
- les boucles d'appels qui échouent sont coupées, un JSON d'arguments cassé est redemandé ;
  les réponses sont limitées à 400 tokens ;
- le bloc `<contexte>` du prompt (qui parle, date, états) est placé en fin de prompt pour garder le cache.

Options : `RETRY`, `FIX_ARGS`, `CONFIRM_UNLOCK`, `MISSING`, `CALC_FACTS`, `SMART_THINK`, `VACUUM_START`, `MAX_STEPS`,
`MAX_TOKENS`, `THINK`/`THINK_BUDGET` (réflexion partout, déconseillée), `LOG`.

## 3. Configurer Home Assistant

1. Paramètres -> Appareils et services -> Ajouter -> **llama.cpp**. URL : `http://<ip-du-pc>:8081/v1`.
2. Dans l'agent de conversation créé -> Reconfigurer :
   - **Instructions** : coller `prompt-fr.txt`, **après avoir adapté les deux blocs marqués `À ADAPTER`**
     (qui dort dans quelle pièce, nom de son chevet, famille, télé par défaut).
     Le prompt est un template HA : il récupère tout seul la personne qui parle, la pièce du satellite,
     les étages et l'état actuel des appareils.
   - **API LLM** : Assist. Décocher **Paramètres recommandés**, puis **Température = 0**.
3. Paramètres -> Assistants vocaux : choisir cet agent.

   **Qui parle ?** Depuis l'appli ou le navigateur, HA donne au prompt le prénom du compte connecté : « ma
   chambre » est sa chambre. Un satellite vocal, lui, n'est lié à aucun compte : HA ne sait pas qui parle.
   Le prompt prend alors la pièce du satellite : un satellite dans la chambre de Léo fait de « ma chambre »
   la chambre de Léo (une chambre partagée donne la pièce, mais pas le chevet). Ailleurs (salon, cuisine),
   l'assistant demande « de quelle chambre ? », ou suppose la personne indiquée dans `par_defaut` en haut
   du prompt (pratique si vous vivez seul).
4. Chaque appareil exposé doit avoir une pièce. Les étages doivent être définis (Paramètres -> Zones).
   Exposer seulement ce qui est utile. **Attention** : si vous modifiez les alias par l'API, gardez le nom de
   l'entité dans la liste (valeur `null`), sinon l'appareil arrive sans nom chez le modèle.

## Personnalité (optionnel)

Le shim propose à Home Assistant une variante du modèle par personnalité : à côté de `bonsai-9b`, la liste des
modèles contient `bonsai-9b-glados`, qui fait parler l'assistant comme GLaDOS (réponse exacte d'abord, puis une
courte remarque sèche et passive-agressive : « 20,5 °C. Et pourtant, vous semblez toujours aussi froids malgré le
chauffage. »).

Pour la choisir depuis Home Assistant : Paramètres -> Appareils et services -> llama.cpp -> **Ajouter un agent de
conversation**, modèle `bonsai-9b-glados`, avec le même prompt et les mêmes réglages que l'agent normal (section 3).
L'agent « Bonsai 9b Glados » apparaît alors à côté de « Bonsai 9b » ; chaque assistant vocal (Paramètres ->
Assistants vocaux) utilise l'un ou l'autre.

La personnalité n'est pas dans le prompt de Home Assistant : une consigne de personnalité dans le prompt fait
choisir de mauvais outils au modèle (95,3 % -> 87,1 % sur le jeu de contrôle). Le shim l'ajoute seulement quand
le modèle formule sa réponse après une action : 94,1 %, soit un cas de différence. Latence médiane 1,3 s au lieu
de 0,8 s (réponses plus longues).

Ajouter sa propre personnalité : un fichier `<nom>.txt` dans `shim/personas/` (sur le modèle de `glados.txt`)
devient le modèle `bonsai-9b-<nom>`. Avec Docker, monter son dossier sur `/personas` (voir `docker-compose.yml`) ;
le shim compilé lit le dossier donné par `PERSONA_DIR`. Les fichiers sont relus à chaque requête : pas besoin de
redémarrer.

## Résultats

Maison simulée réaliste : 94 appareils, 18 pièces, 3 niveaux, famille de 4 (3 comptes), 6 satellites,
noms en double (« Plafonnier », « Volet », « Radiateur »). Chaque cas est vérifié sur l'état réel des
appareils, y compris l'absence de changement non demandé.

| Jeu | Ancienne livraison (v5 + shim v1) | Livraison précédente (v8 + shim v3) | **Actuelle (prompt v9 + shim v6)** |
|---|---|---|---|
| Réglage (232 cas) | 64,5 % | 91,8 % | **93,1 %** |
| Contrôle (85 cas) | 76,5 % | 90,6 % | **95,3 %** |
| Neuf n°2 (61 cas : implicite, inexistant, calcul, courant) | | 68,9 % | **95,1 %** (vu pendant le réglage) |
| Neuf n°3 (69 cas, même mélange) | | 69,6 % | **94,2 %** (84,1 % avant d'avoir vu ses échecs) |
| **Neuf n°4 (49 cas, jamais vu avant mesure)** | | 59,2 % | **81,6 %** propre, 83,7 % version finale |

Détail du jeu n°4, ancienne → nouvelle : implicite 8 → 10/14, inexistant 6 → 11/12, calcul 5 → 9/9,
commandes courantes 10 → 11/14 (aucun cas perdu).
Latence médiane 0,7 à 0,9 s, p90 2,4 s ; ~1,5 s pour une question de calcul (réflexion activée).

Réponses parlées (prompt v10 + shim actuel) : jamais d'emoji ni de markdown, 200 caractères au plus (médiane
40). Avant, des listes d'états et des calculs expliqués dépassaient 1 000 caractères. Scores inchangés : réglage
216/232, contrôle 81/85, neuf n°4 41/49. Satellite qui ne dit pas qui parle (10 cas) : 6 -> 8/10.

Réflexion pour tout : +1 point au mieux, latence x2,5 : non retenue.
Cache KV (32k de contexte) : f16 90,5 %, q8_0 90,9 %, q4_0 90,0 % : aucune différence mesurable. VRAM totale 3,9 Go.

Le banc de test (maison simulée, jeux de cas, évaluation) est dans `bench/` : voir `bench/README.md`.

## Météo et prévisions

Home Assistant ne donne au modèle que la météo actuelle (via `GetLiveContext`, si l'entité météo est exposée) :
aucun outil de prévisions. « Il va pleuvoir demain ? » obtenait donc « je n'ai pas accès à la météo », ou une
réponse inventée.

Pour les prévisions, ajouter le script [`examples/previsions_meteo.yaml`](examples/previsions_meteo.yaml) :
Paramètres > Automatisations et scènes > Scripts > Ajouter > Modifier en YAML, coller le contenu sous
`previsions_meteo:`, remplacer `weather.forecast_maison` par ton entité météo, enregistrer, puis l'exposer dans
Paramètres > Assistants vocaux > Exposer. Exposé, un script devient un outil dont HA renvoie la réponse au modèle :
il reçoit les 5 prochains jours avec le jour en clair (« aujourd'hui », « demain », « lundi 21 ») et le ciel en
français.

Jeu de 10 cas (`bench/cases_weather.py`) : 10/10. Météo actuelle, demain, pluie, parapluie, gel, week-end, et
une question ne touche jamais au chauffage.

## Minuteurs et commandes différées

Home Assistant ne donne les outils de minuteur qu'aux satellites qui savent faire sonner un minuteur (Voice PE,
satellites ESPHome) : depuis l'appli ou le navigateur, l'assistant répond qu'il ne peut pas en lancer.

Il faut l'image llama.cpp du fork à partir du commit `e8c69c910` : avant, llama.cpp n'autorisait aucun argument
pour « démarrer un minuteur » (schéma `anyOf` de Home Assistant) et chaque minuteur arrivait vide, refusé par HA.
Le shim complète : il retrouve « le minuteur de 10 minutes » ou « celui du rôti » (le modèle ne voit pas les
minuteurs en cours), répond à « combien de temps reste-t-il ? », et programme « éteins la lumière dans
10 minutes » au lieu de l'éteindre tout de suite.

Jeu de 20 cas (`bench/cases_timers.py`, vérifiés sur les minuteurs réels de HA) : 20/20. Lancer avec ou sans nom,
plusieurs à la fois, temps restant, annuler par nom ou par durée, ajouter ou retirer du temps, pause, reprise,
commandes différées.

## Limites connues

- Demandes implicites inédites : environ 70 % (« Emma veut lire » sans lampe dans sa chambre, « on va se coucher »
  quand le modèle choisit le mauvais script : il le dit au lieu d'agir, mais n'agit pas).
- Volume : « j'entends à peine » déclenche parfois « piste suivante » au lieu de monter le son.
- « Sortir le store banne » est parfois compris comme le rentrer ; un « volet du garage » peut être pris pour la porte de garage.
- « Éteins tout sauf X » sur toute la maison peut oublier un étage.
- Changer de source TV (Netflix, chaîne) n'est pas possible : HA ne fournit pas d'outil pour ça.
- Sur un satellite à minuteurs, « Pause » seul peut hésiter entre la musique et un minuteur : le shim redemande
  alors sans les outils de minuteur, ce qui prend environ 8 s au lieu de 1 s.
- Les mots-clés du shim (appareils, pièces inexistantes, mots de situation) sont en français.
