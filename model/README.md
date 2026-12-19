# Refaire le GGUF du modèle

Le fichier publié sur [NhPro/Ternary-Bonsai-2-9B-MTP-GGUF](https://huggingface.co/NhPro/Ternary-Bonsai-2-9B-MTP-GGUF)
se reconstruit à partir des deux GGUF de [prism-ml/Ternary-Bonsai-2-9B-gguf](https://huggingface.co/prism-ml/Ternary-Bonsai-2-9B-gguf).
Les scripts n'utilisent que la bibliothèque `gguf` (`pip install gguf numpy`).

```bash
# 1. Greffer la tête MTP (fournie seulement dans le fichier PQ2_0) sur le fichier PTQ1_0, plus petit et plus rapide.
python graft_mtp.py Ternary-Bonsai-2-9B-PTQ1_0.gguf Ternary-Bonsai-2-9B-PQ2_0.gguf bonsai-mtp-q8.gguf

# 2. Requantifier la tête MTP de Q8_0 en Q4_0 (moitié moins lue à chaque token deviné, acceptation 0,74 -> 0,73).
python requant_mtp.py bonsai-mtp-q8.gguf bonsai-mtp-q4.gguf Q4_0

# 3. Ajouter une tête de draft limitée aux 64 000 tokens les plus fréquents (style FR-Spec).
python add_draft_head.py bonsai-mtp-q4.gguf draft-counts.json 64000 Ternary-Bonsai-2-9B-PTQ1_0-MTP-Q4_0-dh64k.gguf
```

`draft-counts.json` : fréquences de tokens d'un corpus généré par le modèle lui-même sur des prompts généraux
(code, cuisine, histoire, science, en français et en anglais), distincts des prompts de benchmark.
Pour le régénérer, lancer un `llama-server` avec le modèle puis :

```bash
python gen_corpus.py http://127.0.0.1:8080 draft-counts.json
```

Le modèle principal vérifie chaque token proposé : ces étapes changent la vitesse, pas le texte généré
(en décodage glouton, aux écarts de calcul flottant près).
