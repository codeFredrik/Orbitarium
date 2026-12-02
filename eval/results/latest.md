# Orbitarium Evaluation — all

_Generated 2026-12-02 05:31:09 UTC • 60 cases • threshold 0.15_

## Retrieval ablation (answer cases)

| Config | Group | N | hit@1 | hit@3 | hit@5 | MRR | all-parts hit@5 |
|---|---|---:|---:|---:|---:|---:|---:|
| dense_only | overall | 49 | 0.796 | 0.959 | 0.980 | 0.874 | 1.000 |
| dense_only | direct | 15 | 1.000 | 1.000 | 1.000 | 1.000 | — |
| dense_only | paraphrase | 12 | 0.333 | 0.833 | 0.917 | 0.583 | — |
| dense_only | non_us | 10 | 0.900 | 1.000 | 1.000 | 0.933 | — |
| dense_only | compound | 6 | 0.833 | 1.000 | 1.000 | 0.917 | 1.000 |
| dense_only | filtered | 6 | 1.000 | 1.000 | 1.000 | 1.000 | — |
| bm25_only | overall | 49 | 0.592 | 0.816 | 0.878 | 0.723 | 0.833 |
| bm25_only | direct | 15 | 0.733 | 0.867 | 0.867 | 0.801 | — |
| bm25_only | paraphrase | 12 | 0.333 | 0.583 | 0.667 | 0.495 | — |
| bm25_only | non_us | 10 | 0.600 | 0.800 | 1.000 | 0.745 | — |
| bm25_only | compound | 6 | 0.667 | 1.000 | 1.000 | 0.833 | 0.833 |
| bm25_only | filtered | 6 | 0.667 | 1.000 | 1.000 | 0.833 | — |
| hybrid_rrf | overall | 49 | 0.735 | 0.959 | 0.980 | 0.841 | 1.000 |
| hybrid_rrf | direct | 15 | 0.867 | 0.933 | 1.000 | 0.917 | — |
| hybrid_rrf | paraphrase | 12 | 0.417 | 0.917 | 0.917 | 0.635 | — |
| hybrid_rrf | non_us | 10 | 0.800 | 1.000 | 1.000 | 0.883 | — |
| hybrid_rrf | compound | 6 | 0.833 | 1.000 | 1.000 | 0.917 | 1.000 |
| hybrid_rrf | filtered | 6 | 0.833 | 1.000 | 1.000 | 0.917 | — |
| hybrid_rerank | overall | 49 | 0.898 | 0.959 | 0.980 | 0.927 | 1.000 |
| hybrid_rerank | direct | 15 | 1.000 | 1.000 | 1.000 | 1.000 | — |
| hybrid_rerank | paraphrase | 12 | 0.667 | 0.833 | 0.917 | 0.743 | — |
| hybrid_rerank | non_us | 10 | 0.900 | 1.000 | 1.000 | 0.950 | — |
| hybrid_rerank | compound | 6 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| hybrid_rerank | filtered | 6 | 1.000 | 1.000 | 1.000 | 1.000 | — |

## Gate evaluation

Threshold: `0.15` • entity check: `on`

| Metric | Value | Count |
|---|---:|---:|
| refusal_invented recall (gate only) | 0.167 | 1/6 |
| refusal_invented recall (+ entity check) | 1.000 | 6/6 |
| refusal_offtopic recall (gate only) | 1.000 | 5/5 |
| refusal_offtopic recall (+ entity check) | 1.000 | 5/5 |
| answer false-refusal rate (gate only) | 0.000 | 0/49 |
| answer false-refusal rate (+ entity check) | 0.000 | 0/49 |

### Best raw score per refusal case

| ID | Group | Best raw score | Gate | Missing designators | With entity check | Question |
|---|---|---:|---|---|---|---|
| off_topic_01 | refusal_offtopic | 0.0000 | refuse | — | refuse | How do I write a Python script to sort a list of dictionaries? |
| off_topic_02 | refusal_offtopic | 0.0001 | refuse | — | refuse | What is a good recipe for baking sourdough bread? |
| off_topic_03 | refusal_offtopic | 0.0001 | refuse | — | refuse | Who won the football World Cup in 2022? |
| off_topic_04 | refusal_offtopic | 0.0005 | refuse | — | refuse | What is the current stock price of Apple? |
| off_topic_05 | refusal_offtopic | 0.0000 | refuse | — | refuse | How can I improve my fantasy football team's defense? |
| invented_01 | refusal_invented | 0.9450 | pass | Luna 47 | refuse | What did the Soviet Luna 47 mission discover on the far side of the Moon? |
| invented_02 | refusal_invented | 0.8829 | pass | Aurora-9 | refuse | How did the European Space Agency's Aurora-9 probe measure lightning on Venus? |
| invented_03 | refusal_invented | 0.7258 | pass | Kepler-99c | refuse | What were the findings of the NASA Kepler-99c deep-space observatory? |
| invented_04 | refusal_invented | 0.0590 | refuse | — | refuse | Describe the Zorgon Federation's first crewed mission to Titan. |
| invented_05 | refusal_invented | 0.9044 | pass | Chang'e 9 | refuse | What did China's Chang'e 9 mission return from the lunar far side? |
| invented_06 | refusal_invented | 0.8309 | pass | Vikram-2 | refuse | How did the ISRO Vikram-2 orbiter map the Martian subsurface? |

### hybrid_rerank hit@5 misses

| ID | Group | Expected titles | hybrid_rerank top 5 |
|---|---|---|---|
| paraphrase_04 | paraphrase | Chandrayaan-3 | Indian Space Research Organisation, Vikram Sarabhai, Chandrayaan-1, Chang'e 2 |

## Generation evaluation

Skipped (pass `--gen` to run live generation checks).

## Map metric

Cross-article category purity (10 nearest neighbors from a different article): **0.8623** (n=3479 points)
