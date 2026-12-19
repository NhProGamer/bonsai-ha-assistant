#!/usr/bin/env python3
"""Generate a token-frequency corpus from a running llama-server (chat, greedy+sampled), disjoint from bench prompts."""
import json, sys, urllib.request, collections, concurrent.futures as cf
URL = sys.argv[1]; OUT = sys.argv[2]
P = [
 "Explain the difference between TCP and UDP with examples of when to use each.",
 "Write a SQL query to find the top 5 customers by total order value, then explain it.",
 "Écris une recette de ratatouille détaillée pour quatre personnes.",
 "What are the main causes of inflation? Give a balanced economic explanation.",
 "Write a JavaScript debounce function and a test for it.",
 "Explique le théorème de Pythagore à un élève de 12 ans avec un exemple.",
 "Give me a 5-day travel itinerary for Japan focusing on Kyoto and Osaka.",
 "Implement a thread-safe LRU cache in C++ and discuss its complexity.",
 "Summarize the plot of Hamlet and its main themes.",
 "How do vaccines train the immune system? Explain at a high school level.",
 "Write a Go HTTP server with two JSON endpoints and graceful shutdown.",
 "Rédige une lettre de motivation pour un poste de développeur backend junior.",
 "Solve: a train leaves at 3pm at 80 km/h, another at 4pm at 100 km/h. When does the second catch up?",
 "Compare PostgreSQL and MongoDB for an e-commerce application.",
 "Write a haiku sequence about autumn in the mountains, then explain the imagery.",
 "Explain gradient descent and backpropagation with a small numeric example.",
 "Écris un script Python qui renomme des photos selon leur date EXIF.",
 "What is the difference between a process and a thread in operating systems?",
 "Draft a polite customer support reply to someone whose package arrived damaged.",
 "Explain Kubernetes deployments, services and ingress for a beginner.",
 "Write a regex that validates email addresses and explain each part.",
 "Quels sont les avantages et inconvénients du télétravail ? Fais une synthèse argumentée.",
 "Derive the formula for the sum of a geometric series.",
 "Write a React component for a searchable dropdown with keyboard navigation.",
 "Describe the water cycle and the role of the sun in it.",
 "Write unit tests in pytest for a function that merges overlapping intervals.",
 "Explain what a monad is using practical examples in TypeScript.",
 "Raconte une courte histoire de science-fiction sur une IA qui apprend à jardiner.",
 "How does public-key cryptography work? Explain RSA step by step.",
 "Write a Dockerfile for a Python FastAPI app with multi-stage build.",
 "Give a structured JSON object describing three fictional products with prices and tags.",
 "Explain the CAP theorem and give real-world database examples.",
 "Translate into English and explain the idioms: 'Il pleut des cordes' and 'avoir le cafard'.",
 "Plan a weekly workout program for a beginner who wants to build strength.",
 "Write a Rust function that reads a CSV file and computes column averages.",
 "What happened during the Apollo 13 mission? Summarize the key events.",
 "Explain how a hash map handles collisions, with code in Java.",
 "Écris un résumé des causes de la Première Guerre mondiale.",
 "Write a shell one-liner to count unique IP addresses in an nginx access log, and explain it.",
 "Act as a tutor: quiz me with 5 questions about photosynthesis and give the answers.",
 "Write a function calling tool schema in JSON for a weather API and an example call.",
 "Explain the difference between supervised, unsupervised and reinforcement learning.",
 "Refactor this code for readability: def f(a):\n  r=[]\n  for i in a:\n    if i%2==0: r.append(i*i)\n  return r",
 "Describe how to make sourdough bread from scratch, including the starter.",
 "Explain big-O notation with examples for O(1), O(log n), O(n) and O(n^2).",
 "Rédige le compte rendu d'une réunion d'équipe sur le lancement d'un produit.",
 "What are microservices? List pros, cons and when to avoid them.",
 "Write a Python class implementing a simple bank account with deposits, withdrawals and history.",
]
def tok(text):
    req = urllib.request.Request(URL + "/tokenize", json.dumps({"content": text}).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req))["tokens"]
def one(args):
    p, temp = args
    body = {"model": "m", "messages": [{"role": "user", "content": p}], "max_tokens": 700, "temperature": temp}
    req = urllib.request.Request(URL + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
    m = json.load(urllib.request.urlopen(req, timeout=600))["choices"][0]["message"]
    text = (m.get("reasoning_content") or "") + "\n" + (m.get("content") or "")
    return tok(text)
cnt = collections.Counter(); n = 0
with cf.ThreadPoolExecutor(16) as ex:
    for ids in ex.map(one, [(p, t) for p in P for t in (0.0, 0.8)]):
        cnt.update(ids); n += len(ids)
json.dump({"n_tokens": n, "counts": cnt.most_common()}, open(OUT, "w"))
print("tokens", n, "distinct", len(cnt))
