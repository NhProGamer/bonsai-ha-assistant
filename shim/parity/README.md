# Parité Go / Python

Outils qui vérifient que `ha-shim` (Go) se comporte exactement comme `ha_shim.py`, à partir d'un log de
requêtes réelles (`LOG=...` du shim). Python : un interpréteur avec `aiohttp`.

1. Fonctions pures (maison, appareils inexistants, calculs, relances, corrections d'appels, score) :

   ```
   python export.py llm_log.jsonl cases.json      # résultats de référence de ha_shim.py
   python synth.py                                # calculs synthétiques -> synth.json
   cd .. && DIFF_CASES=parity/cases.json DIFF_CALC=parity/synth.json go test -v .
   ```

2. De bout en bout, avec un faux llama-server qui rejoue les réponses du log :

   ```
   python inputs.py llm_log.jsonl                 # requêtes façon HA + table de réponses
   python mock.py table.json &                    # ports 18090 (Python) et 18091 (Go)
   UPSTREAM=http://127.0.0.1:18090 PORT=18081 LOG=$PWD/log-py.jsonl python ../../ha_shim.py &
   UPSTREAM=http://127.0.0.1:18091 PORT=18082 LOG=$PWD/log-go.jsonl ../ha-shim &
   python drive.py http://127.0.0.1:18081 out-py.jsonl
   python drive.py http://127.0.0.1:18082 out-go.jsonl
   python compare.py                              # réponses à HA, requêtes au LLM, logs
   cmp upstream-18090.jsonl upstream-18091.jsonl  # requêtes au LLM identiques à l'octet
   ```

Les fichiers produits (`*.json`, `*.jsonl`) contiennent des prompts de la maison de test et ne sont pas suivis
par Git.
