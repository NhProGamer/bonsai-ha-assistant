# Banc de test Home Assistant

Une maison simulée réaliste dans un vrai Home Assistant, et des jeux de commandes vocales en français dont le
résultat est vérifié sur l'état réel des appareils (y compris l'absence de changement non demandé).

- `custom_components/sim` : intégration HA qui crée les appareils décrits dans `config/sim_house.json`
  (lumières, volets, radiateurs, clim, serrures, médias, aspirateur, vannes, capteurs…) et un service `sim.reset`.
- `make_spec.py` : génère `config/sim_house.json` (94 appareils, 18 pièces, 3 niveaux, 6 satellites vocaux).
- `setup.py` : crée dans HA les étages, pièces, alias, l'exposition à Assist, les comptes Thomas / Julie / Léo.
- `cases.py` (232 cas de réglage), `cases_holdout.py` (85 de contrôle), `cases_fresh2/3/4.py` (jeux neufs :
  implicite, appareils inexistants, calculs, commandes courantes).
- `cases_weather.py` (10 cas) : météo actuelle et prévisions, avec le script `previsions_meteo` de
  `examples/` (déjà dans `config/configuration.yaml`).
- `cases_timers.py` (20 cas) : minuteurs et commandes différées depuis un satellite ; les satellites simulés
  font sonner les minuteurs (comme un Voice PE) et `sensor.sim_timers` liste les minuteurs actifs.
- `cases_anon.py` (10 cas) : requêtes d'un satellite qui ne dit pas qui parle (compte hors famille), pour
  « ma chambre » / « mon volet » selon la pièce du satellite.
- `run_eval.py` : joue les cas via l'API conversation de HA (par utilisateur, par satellite, en multi-tours).
- `run.sh` : relance le shim, règle le prompt et la température de l'agent, lance l'évaluation.
- `fails.py LABEL` : liste les échecs d'un run.

## Mise en place

1. Installer Home Assistant (2026.12 testé) dans un venv, puis `ln -s $PWD/custom_components config/custom_components`
   et lancer `hass -c config`. Faire l'onboarding, puis créer un jeton longue durée (profil -> Sécurité).
2. Mettre ce jeton dans `.secrets/token.txt` (ou `HA_TOKEN`). `.secrets/` n'est jamais commité.
3. `python make_spec.py`, redémarrer HA, ajouter l'intégration « Simulated house », puis `python setup.py`.
4. Ajouter l'intégration **llama.cpp** pointant sur le shim (`http://127.0.0.1:8081/v1`) avec l'API Assist.
5. Lancer le serveur LLM (`../serve-ha.sh`), puis par exemple :

```bash
PYTHON=/chemin/venv/bin/python ./run.sh essai ../prompt-fr.txt 0                 # 232 cas
PYTHON=/chemin/venv/bin/python ./run.sh essai-h ../prompt-fr.txt 0 --set holdout # 85 cas
```

Variables : `HA_URL`, `HA_TOKEN` / `HA_TOKEN_FILE`, `BENCH_RESULTS`, `SHIM` (autre version du shim), `SHIM_LOG`,
`SIM_PASSWORD` (préfixe du mot de passe des comptes de test), `HA_ENTRY` / `HA_SUBENTRY` (sinon trouvés tout seuls).
Ne lancez jamais deux évaluations en même temps : elles remettent à zéro la même maison.
