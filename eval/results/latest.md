# Orbitarium Evaluation — dev

_Generated 2026-11-24 05:35:25 UTC • 40 cases • threshold 0.15_

## Retrieval ablation (answer cases)

| Config | Group | N | hit@1 | hit@3 | hit@5 | MRR | all-parts hit@5 |
|---|---|---:|---:|---:|---:|---:|---:|
| dense_only | overall | 33 | 0.758 | 0.970 | 0.970 | 0.856 | 1.000 |
| dense_only | direct | 10 | 1.000 | 1.000 | 1.000 | 1.000 | — |
| dense_only | paraphrase | 8 | 0.250 | 0.875 | 0.875 | 0.552 | — |
| dense_only | non_us | 7 | 0.857 | 1.000 | 1.000 | 0.905 | — |
| dense_only | compound | 4 | 0.750 | 1.000 | 1.000 | 0.875 | 1.000 |
| dense_only | filtered | 4 | 1.000 | 1.000 | 1.000 | 1.000 | — |
| bm25_only | overall | 33 | 0.576 | 0.788 | 0.848 | 0.706 | 0.750 |
| bm25_only | direct | 10 | 0.700 | 0.800 | 0.800 | 0.769 | — |
| bm25_only | paraphrase | 8 | 0.375 | 0.625 | 0.625 | 0.520 | — |
| bm25_only | non_us | 7 | 0.429 | 0.714 | 1.000 | 0.636 | — |
| bm25_only | compound | 4 | 1.000 | 1.000 | 1.000 | 1.000 | 0.750 |
| bm25_only | filtered | 4 | 0.500 | 1.000 | 1.000 | 0.750 | — |
| hybrid_rrf | overall | 33 | 0.667 | 0.939 | 0.970 | 0.804 | 1.000 |
| hybrid_rrf | direct | 10 | 0.800 | 0.900 | 1.000 | 0.875 | — |
| hybrid_rrf | paraphrase | 8 | 0.375 | 0.875 | 0.875 | 0.620 | — |
| hybrid_rrf | non_us | 7 | 0.714 | 1.000 | 1.000 | 0.833 | — |
| hybrid_rrf | compound | 4 | 0.750 | 1.000 | 1.000 | 0.875 | 1.000 |
| hybrid_rrf | filtered | 4 | 0.750 | 1.000 | 1.000 | 0.875 | — |
| hybrid_rerank | overall | 33 | 0.909 | 1.000 | 1.000 | 0.944 | 1.000 |
| hybrid_rerank | direct | 10 | 1.000 | 1.000 | 1.000 | 1.000 | — |
| hybrid_rerank | paraphrase | 8 | 0.750 | 1.000 | 1.000 | 0.833 | — |
| hybrid_rerank | non_us | 7 | 0.857 | 1.000 | 1.000 | 0.929 | — |
| hybrid_rerank | compound | 4 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |
| hybrid_rerank | filtered | 4 | 1.000 | 1.000 | 1.000 | 1.000 | — |

## Gate evaluation

Threshold: `0.15`

| Metric | Value | Count |
|---|---:|---:|
| refusal_invented recall | 0.250 | 1/4 |
| refusal_offtopic recall | 1.000 | 3/3 |
| answer false-refusal rate | 0.000 | 0/33 |

### Best raw score per refusal case

| ID | Group | Best raw score | Gate | Question |
|---|---|---:|---|---|
| off_topic_02 | refusal_offtopic | 0.0001 | refuse | What is a good recipe for baking sourdough bread? |
| off_topic_03 | refusal_offtopic | 0.0001 | refuse | Who won the football World Cup in 2022? |
| off_topic_05 | refusal_offtopic | 0.0000 | refuse | How can I improve my fantasy football team's defense? |
| invented_01 | refusal_invented | 0.9450 | pass | What did the Soviet Luna 47 mission discover on the far side of the Moon? |
| invented_03 | refusal_invented | 0.7258 | pass | What were the findings of the NASA Kepler-99c deep-space observatory? |
| invented_04 | refusal_invented | 0.0590 | refuse | Describe the Zorgon Federation's first crewed mission to Titan. |
| invented_06 | refusal_invented | 0.8309 | pass | How did the ISRO Vikram-2 orbiter map the Martian subsurface? |

### hybrid_rerank hit@5 misses

None.

## Generation evaluation

| Metric | Rate | Count |
|---|---:|---:|
| answer citation validity | 1.000 | 11/11 |
| answer cited expected title | 1.000 | 11/11 |
| refusal cases refused | 1.000 | 4/4 |
| no greeting opener | 1.000 | 15/15 |

| ID | Group | Status | Valid citations | Cited expected title | Refused | No greeting |
|---|---|---|---:|---:|---:|---:|
| direct_01 | direct | success | yes | yes | no | yes |
| paraphrase_02 | paraphrase | success | yes | yes | no | yes |
| non_us_01 | non_us | success | yes | yes | no | yes |
| compound_01 | compound | success | yes | yes | no | yes |
| off_topic_02 | refusal_offtopic | refused_off_topic | no | no | yes | yes |
| invented_01 | refusal_invented | success | no | no | yes | yes |
| filtered_01 | filtered | success | yes | yes | no | yes |
| direct_03 | direct | success | yes | yes | no | yes |
| paraphrase_03 | paraphrase | success | yes | yes | no | yes |
| non_us_03 | non_us | success | yes | yes | no | yes |
| compound_02 | compound | success | yes | yes | no | yes |
| off_topic_03 | refusal_offtopic | ungrounded_rejected | no | no | yes | yes |
| invented_03 | refusal_invented | success | no | no | yes | yes |
| filtered_02 | filtered | success | yes | yes | no | yes |
| direct_04 | direct | success | yes | yes | no | yes |

## Map metric

Cross-article category purity (10 nearest neighbors from a different article): **0.8667** (n=3486 points)
