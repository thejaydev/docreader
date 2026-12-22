# Keyword search (BM25) explained simply

Hybrid search finds chunks in two ways: by meaning (vectors) and by exact words (keywords).
This page explains the keyword half. The code is in `rag/keyword_index.py` (`best_chunk_ids`).

## The goal

Given a question, give every chunk a score based on the question's words. Chunks with a higher score come first.
The method is called **BM25**. A plain word count is not good enough, because of three problems:

| Problem with counting words | BM25's fix |
|---|---|
| "the" appears everywhere, "Qureshi" almost nowhere, but both count as one match | **Rarity**: a rare word is worth more |
| A chunk that repeats a word 10 times is not 10 times better | **Saturation**: repeats add less and less |
| A long chunk contains more words just because it is long | **Length adjustment**: a match in a long chunk is worth less |

## The formula

For ONE question word in ONE chunk:

```
points = rarity  x  count x (K1 + 1) / (count + length_penalty)
         ------     ----------------------------------------
         part 1                    part 2 and 3
```

A chunk's score is the sum of `points` over all the question's words. A word the chunk does not contain gives nothing.

Settings used in the code: `K1 = 1.5` and `B = 0.75` (the usual BM25 defaults).

## Part 1: rarity (how special is the word?)

```
rarity = log(1 + (N - n + 0.5) / (n + 0.5))
```

`N` is the number of chunks. `n` is how many of them contain the word. With 6 chunks:

| The word is in | n | rarity |
|---|---|---|
| 1 chunk (like "Qureshi") | 1 | 1.54 |
| 2 chunks | 2 | 1.03 |
| 3 chunks | 3 | 0.69 |
| 5 chunks | 5 | 0.24 |
| all 6 chunks | 6 | 0.07 |

A word found in few chunks is worth a lot. A word found everywhere is worth almost nothing.

## Part 2: count (how often does the word appear?) and saturation

```
count x (K1 + 1) / (count + length_penalty)
```

Take an average-length chunk (`length_penalty = 1.5`):

| The word appears | Result |
|---|---|
| 1 time | 1.00 |
| 2 times | 1.43 |
| 3 times | 1.67 |
| 5 times | 1.92 |
| 10 times | 2.17 |
| 100 times | 2.46 |

It rises quickly, then flattens out. It can never go above `K1 + 1 = 2.5`.
Ten repeats are not ten times better than one.

## Part 3: length_penalty (is the chunk long or short?)

```
length_penalty = K1 x ( (1 - B) + B x chunk_length / average_length )
```

`chunk_length / average_length` is 1.0 for an average chunk, 2.0 for a chunk twice as long, 0.5 for half as long.
The penalty sits at the bottom of the fraction, so a **bigger penalty means fewer points**.

For a word that appears once:

| Chunk length compared with average | length_penalty | Points |
|---|---|---|
| half as long | 0.94 | 1.29 |
| average | 1.50 | 1.00 |
| twice as long | 2.625 | 0.69 |
| four times as long | 4.88 | 0.43 |

The name "penalty" is a simplification. The standard name is length normalisation. For a chunk shorter than average the value falls
below `K1`, so it acts as a small bonus, not a penalty.

`B` sets how strict this is: `B = 0` ignores length completely, `B = 1` adjusts fully, `B = 0.75` is the usual compromise.

## A worked example

A tiny document with 4 chunks. The average length is 62.5 words. The question is **"Qureshi responsible"**.

| Chunk | Length | "qureshi" | "responsible" |
|---|---|---|---|
| A | 50 words | 1 time | 1 time |
| B | 100 words | 0 | 2 times |
| C | 50 words | 0 | 0 |
| D | 50 words | 0 | 1 time |

**Step 1: rarity.**
- "qureshi" is in 1 of 4 chunks: rarity = log(1 + 3.5 / 1.5) = **1.204**
- "responsible" is in 3 of 4 chunks: rarity = log(1 + 1.5 / 3.5) = **0.357**

**Step 2: length penalty.**
- A and D (50 words): 1.5 x (0.25 + 0.75 x 50 / 62.5) = **1.275**
- B (100 words): 1.5 x (0.25 + 0.75 x 100 / 62.5) = **2.175**

**Step 3: points per word, then the total.**

| Chunk | "qureshi" | "responsible" | Total |
|---|---|---|---|
| A | 1.204 x 1.099 = 1.32 | 0.357 x 1.099 = 0.39 | **1.71** |
| B | 0 | 0.357 x 1.198 = 0.43 | **0.43** |
| C | 0 | 0 | not listed |
| D | 0 | 0.357 x 1.099 = 0.39 | **0.39** |

**What to notice:**
- A wins easily because it has the rare word "Qureshi". The common word "responsible" adds little.
- B says "responsible" twice, but it only beats D by a little: repeats help less and the chunk is long.
- C matches nothing, so it never gets a score and is not returned.

## In one sentence

> A chunk scores higher when it contains rare words from the question, a few times, and when it is short.

## Where it fits

Keyword search finds exact words. Vector search finds similar meaning. Hybrid search runs both and merges their rankings
(`merge_by_rank` in `rag/retriever.py`), so a chunk found by both rises to the top.
The word counts are computed once when a PDF is indexed and saved in `keyword_index/`, so a question only looks up its own words.
