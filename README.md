# Bonsai 9B comme assistant Home Assistant

Configuration testée sur Home Assistant 2026.12 (intégration native **llama.cpp**), RTX 3060.
Trois pièces : le serveur LLM, le shim (proxy correcteur) et le prompt.

## 1. Lancer le serveur LLM (sur le PC avec la 3060)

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
- Ou, sans rien compiler, l'image Docker de cette branche (CUDA 12.8, compilée pour RTX 30xx uniquement, sm_86 ;
  il faut le NVIDIA Container Toolkit) :
  ```bash
  docker run -d --gpus all -p 8080:8080 -v /chemin/modeles:/models -e LLAMA_MTP_CHAIN=1 \
    ghcr.io/nhprogamer/llama.cpp:rtx3060-server-cuda \
    -m /models/Ternary-Bonsai-2-9B-PTQ1_0-MTP-Q4_0-dh64k.gguf --host 0.0.0.0 --port 8080 \
    -ngl 99 -fa on -c 32768 -np 1 -ctk q8_0 -ctv q8_0 \
    --spec-type draft-mtp --spec-draft-n-min 0 --spec-draft-p-min 0 --spec-draft-n-max 2 -bs \
    --checkpoint-every-nt 512 --ctx-checkpoints 64 --reasoning off --alias bonsai-9b
  ```
  Ce sont les options de `serve-ha.sh`. Le `llama-server` de l'image, lancé sur une 3060, va aussi vite que la
  compilation locale ; la commande `docker run` elle-même n'a pas pu être essayée (pas de Docker sur la machine de test).
- `--checkpoint-every-nt 512` est important : le modèle est hybride (couches récurrentes), llama-server ne peut
  reprendre son cache qu'à un checkpoint. Sans lui, chaque changement d'utilisateur ou d'état recalcule les
  8 500 tokens du prompt (5 s) ; avec, la latence p90 passe à 2,1 s.

## 2. Lancer le shim (indispensable)

Version Go, recommandée (binaire statique, 7 Mo de RAM au repos, 15 Mo au plus) :

```bash
cd shim && CGO_ENABLED=0 go build -trimpath -ldflags "-s -w" -o ha-shim .
HOST=0.0.0.0 ./ha-shim           # port 8081 -> 8080
```

La version Python d'origine (`ha_shim.py`, 46 à 48 Mo de RAM) fait exactement la même chose et sert de référence :
`pip install aiohttp`, puis `HOST=0.0.0.0 python ha_shim.py`. Voir `shim/README.md` pour les options et la
vérification de parité entre les deux.

Ce qu'il corrige (détails en tête de `ha_shim.py`) :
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
3. Paramètres -> Assistants vocaux : choisir cet agent. Un compte HA par personne (le prénom du compte sert à « ma chambre »).
4. Chaque appareil exposé doit avoir une pièce. Les étages doivent être définis (Paramètres -> Zones).
   Exposer seulement ce qui est utile. **Attention** : si vous modifiez les alias par l'API, gardez le nom de
   l'entité dans la liste (valeur `null`), sinon l'appareil arrive sans nom chez le modèle.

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

Réflexion pour tout : +1 point au mieux, latence x2,5 : non retenue.
Cache KV (32k de contexte) : f16 90,5 %, q8_0 90,9 %, q4_0 90,0 % : aucune différence mesurable. VRAM totale 3,9 Go.

Le banc de test (maison simulée, jeux de cas, évaluation) est dans `bench/` : voir `bench/README.md`.

## Limites connues

- Demandes implicites inédites : environ 70 % (« Emma veut lire » sans lampe dans sa chambre, « on va se coucher »
  quand le modèle choisit le mauvais script : il le dit au lieu d'agir, mais n'agit pas).
- Volume : « j'entends à peine » déclenche parfois « piste suivante » au lieu de monter le son.
- « Sortir le store banne » est parfois compris comme le rentrer ; un « volet du garage » peut être pris pour la porte de garage.
- « Éteins tout sauf X » sur toute la maison peut oublier un étage.
- Changer de source TV (Netflix, chaîne) n'est pas possible : HA ne fournit pas d'outil pour ça.
- Les mots-clés du shim (appareils, pièces inexistantes, mots de situation) sont en français.
