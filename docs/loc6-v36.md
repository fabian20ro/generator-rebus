# Active LOC v3.6 replay · 2027-01-02

Offline comparison against generator-rebus 32e26d0. Same post-publication
snapshot on both sides (SHA256
`cd2df6028c194010253305b36a375234f3ca21bdc9522097170026a8a30c9be5`).
Replay the previous grouping over all 87,339 rows and the new download over
87,111 active rows ordered by ID. Use the consumer export regenerated from
that snapshot as a third, independent implementation check. The earlier trial
had different scores for BIG, DIG, DOG and TEN.

* 77,204 → 76,677 playable keys. Drop 594 gender conflicts and 75 inactive
  keys. Recover 142 keys previously suppressed by inactive conflicts.
* All 76,677 normalized keys, spellings, lengths, POS and levels match the
  consumer export in order. Checked gender and 78,115 retained IDs against
  the active rows. 1,419 keys have multiple compatible IDs.
* The old grids use 48 excluded keys in 67 slots across 37 grids
  (66 gender conflicts, one inactive). The new grids use zero.

## Reproduction

Run the release crossword_phase1 binary (SHA256
`7d7356e912fde5465510fa02babae5f450546f9b0f9e8c1bbfc52ece49846247`)
without a profile, for each input with sizes 7, 9 and 11 and seeds 41 through 60.

```sh
RAYON_NUM_THREADS=1 crossword_phase1 --size "$size" --seed "$seed" \
  --words "$words" --step-time-budget-ms 150 --preparation-attempts 1
```

[Paired results](loc6-v36-grids.csv) count slots with repetition.
Common means L1–2, rare means L4–5, five counts L5 alone. Exclusive counts
slots absent from the other vocabulary. Hard counts crossings of two rare
slots once per edge. Score is the engine quality score. Overlap is Jaccard
similarity of unique keys per grid. Private inputs and raw grids stay local.

## Results

| Metric | Previous download | Active LOC |
|---|---:|---:|
| Completed grids | 60 | 60 |
| Slots / distinct keys | 1,763 / 1,309 | 1,735 / 1,292 |
| L1–2 | 524 (29.7%) | 508 (29.3%) |
| L4–5 | 833 (47.2%) | 846 (48.8%) |
| L5 | 406 | 415 |
| Rare crossings | 1,215 / 4,179 (29.1%) | 1,306 / 4,183 (31.2%) |
| Mean score | 1,046.89 | 1,050.12 |

10/60 pairs retained the same set of keys. Mean Jaccard was 0.382.
Watch 11×11 in particular. Rare crossings rose from 26.2% to 31.4% there,
while 9×9 fell from 29.5% to 27.1%. Keep difficulty settings unchanged
pending more runs. Timed search can vary even with fixed seeds. Replaying
the independent export yielded identical ordered slot keys to the new
download on 57/60 grids. These runs measure vocabulary consistency and
engine behavior only. Human difficulty remains unmeasured.

## 11×11 crossing selection

For LOC6 inputs only, the Python phase-one bridge tries one more grid at
seed + 1000 if **more than 35%** of intersections join two L4–5 answers.
Count each edge once using the dictionary supplied to Rust. Keep the original
unless the fraction strictly drops, L5×L5 count does not rise, black squares
increase by at most two and the quality score drops by at most ten points.
Both attempts use the same search settings. A failed alternative leaves the
original usable. A failed first attempt still propagates. Selection runs
before definitions and leaves subsequent random draws unchanged.

Monitor audit event `phase1.crossing_selection` and manifest field
`phase1_stats.crossing_selection`. Decisions are skipped, failed, rejected
(with reasons) or accepted. Use base metrics unless accepted, then use
alternative metrics. Aggregate sum(hard) / sum(edges), sum(both5), score,
blacks, extra_ms and the fraction triggering a retry. The top-level elapsed_ms
includes both searches, using wall time for a failed retry. Other Rust counters
describe the selected grid. Track initial failures separately.

### Offline validation · 2027-01-02

Seeds 36001–36100, 150 ms per step, one preparation attempt, one Rayon thread.
The bridge replay matched every prior decision on the archived unprofiled
outputs. A second run used the release build from #93 with a fresh profile.
Each row compares the same successful starts before and after selection.

| Dictionary | Starts solved | Retries / accepted | Rare crossings | L5×L5 |
|---|---:|---:|---:|---:|
| Archived | 94/100 | 23 / 13 | 2571/9091 → 2354/9087 | 617 → 525 |
| Profile enabled | 92/100 | 23 / 9 | 2652/8897 → 2529/8900 | 622 → 559 |

One retry failed in each run. Profiled retries added 22.2% to summed
phase-one process time. Timed runs can vary. These figures do not measure
human solve time or end-to-end publishing latency.
