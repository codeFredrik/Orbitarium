# Orbitarium Evaluation — holdout

_Generated 2026-11-26 05:47:26 UTC • 20 cases • threshold 0.15_

## Retrieval ablation (answer cases)

| Config | Group | N | hit@1 | hit@3 | hit@5 | MRR | all-parts hit@5 |
|---|---|---:|---:|---:|---:|---:|---:|
| dense_only | overall | 16 | 0.875 | 0.938 | 1.000 | 0.911 | 1.000 |
| dense_only | direct | 5 | 1.000 | 1.000 | 1.000 | 1.000 | — |
| dense_only | paraphrase | 4 | 0.500 | 0.750 | 1.000 | 0.646 | — |
| dense_only | non_us | 3 | 1.000 | 1.000 | 1.000 | 1.000 | — |
| dense_only | compound | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| dense_only | filtered | 2 | 1.000 | 1.000 | 1.000 | 1.000 | — |
| bm25_only | overall | 16 | 0.625 | 0.875 | 0.938 | 0.757 | 1.000 |
| bm25_only | direct | 5 | 0.800 | 1.000 | 1.000 | 0.867 | — |
| bm25_only | paraphrase | 4 | 0.250 | 0.500 | 0.750 | 0.446 | — |
| bm25_only | non_us | 3 | 1.000 | 1.000 | 1.000 | 1.000 | — |
| bm25_only | compound | 2 | 0.000 | 1.000 | 1.000 | 0.500 | 1.000 |
| bm25_only | filtered | 2 | 1.000 | 1.000 | 1.000 | 1.000 | — |
| hybrid_rrf | overall | 16 | 0.875 | 1.000 | 1.000 | 0.917 | 1.000 |
| hybrid_rrf | direct | 5 | 1.000 | 1.000 | 1.000 | 1.000 | — |
| hybrid_rrf | paraphrase | 4 | 0.500 | 1.000 | 1.000 | 0.667 | — |
| hybrid_rrf | non_us | 3 | 1.000 | 1.000 | 1.000 | 1.000 | — |
| hybrid_rrf | compound | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| hybrid_rrf | filtered | 2 | 1.000 | 1.000 | 1.000 | 1.000 | — |
| hybrid_rerank | overall | 16 | 0.875 | 0.875 | 0.938 | 0.891 | 1.000 |
| hybrid_rerank | direct | 5 | 1.000 | 1.000 | 1.000 | 1.000 | — |
| hybrid_rerank | paraphrase | 4 | 0.500 | 0.500 | 0.750 | 0.562 | — |
| hybrid_rerank | non_us | 3 | 1.000 | 1.000 | 1.000 | 1.000 | — |
| hybrid_rerank | compound | 2 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| hybrid_rerank | filtered | 2 | 1.000 | 1.000 | 1.000 | 1.000 | — |

## Gate evaluation

Threshold: `0.15` • entity check: `on`

| Metric | Value | Count |
|---|---:|---:|
| refusal_invented recall (gate only) | 0.000 | 0/2 |
| refusal_invented recall (+ entity check) | 1.000 | 2/2 |
| refusal_offtopic recall (gate only) | 1.000 | 2/2 |
| refusal_offtopic recall (+ entity check) | 1.000 | 2/2 |
| answer false-refusal rate (gate only) | 0.000 | 0/16 |
| answer false-refusal rate (+ entity check) | 0.000 | 0/16 |

### Best raw score per refusal case

| ID | Group | Best raw score | Gate | Missing designators | With entity check | Question |
|---|---|---:|---|---|---|---|
| off_topic_01 | refusal_offtopic | 0.0000 | refuse | — | refuse | How do I write a Python script to sort a list of dictionaries? |
| off_topic_04 | refusal_offtopic | 0.0005 | refuse | — | refuse | What is the current stock price of Apple? |
| invented_02 | refusal_invented | 0.8829 | pass | Aurora-9 | refuse | How did the European Space Agency's Aurora-9 probe measure lightning on Venus? |
| invented_05 | refusal_invented | 0.9044 | pass | Chang'e 9 | refuse | What did China's Chang'e 9 mission return from the lunar far side? |

### hybrid_rerank hit@5 misses

| ID | Group | Expected titles | hybrid_rerank top 5 |
|---|---|---|---|
| paraphrase_04 | paraphrase | Chandrayaan-3 | Indian Space Research Organisation, Vikram Sarabhai, Chandrayaan-1, Chang'e 2 |

## Generation evaluation

| Metric | Rate | Count |
|---|---:|---:|
| answer citation validity | 0.938 | 15/16 |
| answer cited expected title | 0.875 | 14/16 |
| refusal cases refused | 1.000 | 4/4 |
| no greeting opener | 1.000 | 20/20 |

| ID | Group | Status | Valid citations | Cited expected title | Refused | No greeting |
|---|---|---|---:|---:|---:|---:|
| direct_02 | direct | success | yes | yes | no | yes |
| paraphrase_01 | paraphrase | success | yes | yes | no | yes |
| non_us_02 | non_us | success | no | no | yes | yes |
| compound_03 | compound | success | yes | yes | no | yes |
| off_topic_01 | refusal_offtopic | refused_off_topic | no | no | yes | yes |
| invented_02 | refusal_invented | ungrounded_rejected | no | no | yes | yes |
| filtered_03 | filtered | success | yes | yes | no | yes |
| direct_05 | direct | success | yes | yes | no | yes |
| paraphrase_04 | paraphrase | success | yes | no | no | yes |
| non_us_05 | non_us | success | yes | yes | no | yes |
| compound_06 | compound | success | yes | yes | no | yes |
| off_topic_04 | refusal_offtopic | refused_off_topic | no | no | yes | yes |
| invented_05 | refusal_invented | ungrounded_rejected | no | no | yes | yes |
| filtered_06 | filtered | success | yes | yes | no | yes |
| direct_08 | direct | success | yes | yes | no | yes |
| paraphrase_07 | paraphrase | success | yes | yes | no | yes |
| non_us_08 | non_us | success | yes | yes | no | yes |
| direct_11 | direct | success | yes | yes | no | yes |
| paraphrase_10 | paraphrase | success | yes | yes | no | yes |
| direct_14 | direct | success | yes | yes | no | yes |

## Map metric

Cross-article category purity (10 nearest neighbors from a different article): **0.8667** (n=3486 points)
