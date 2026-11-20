# 3. Module E — Radio logs

Code: `src/modules/radio.py`. Tests: `tests/unit/test_radio.py`, `tests/integration/test_radio_master.py`, reference `tests/reference/radio_reference.py`.

## 3.1 Decisions and the problems behind them

The radio data of a case is a log of n symbols over 38 symbols (A–Z, 0–9, `_`, `-`), six phrases of lengths 2, 4, 8, 12, 20 and 40 with published counts, and two garbled reports a and b. The game asks three things:

| Decision in the game | Algorithmic problem | Output |
|---|---|---|
| Where does a phrase occur in the log? | Exact string matching, all occurrences | Every start position, overlaps included (0-based) |
| How different are the two reports? | Edit (Levenshtein) distance | Minimum number of insertions, deletions and replacements, and an edit script |
| How short can the log be sent? | Optimal prefix-free code | A codeword per symbol with minimum Σ frequency × length |

## 3.2 Algorithms

**Phrase search.** Primary: Knuth–Morris–Pratt. The failure function `fail[q]` is the length of the longest proper prefix of `P[0..q]` that is also its suffix. The scan keeps the length q of the current partial match; on a mismatch it falls back to `fail[q-1]` instead of moving the start by one, and after a full match it continues from `fail[m-1]`, so overlapping matches are reported. Every comparison either advances the text position or shortens q, so the scan makes at most 2n comparisons and the table at most 2m: O(n + m) time, O(m) memory. Baseline: naive search, O(n·m) comparisons in the worst case, O(1) memory. The failure function is a separate function so that it can be tested on its own.

**Report comparison.** Primary: dynamic programming over prefixes, D[i][0] = i, D[0][j] = j, D[i][j] = min(D[i−1][j−1] + [aᵢ ≠ bⱼ], D[i−1][j] + 1, D[i][j−1] + 1). The full table is kept as one array of unsigned integers per row (about 4 MB for two 1,000-symbol reports), and a traceback from (|a|, |b|) produces the edit script: O(|a|·|b|) time and memory. Baseline: the same recurrence by plain recursion without memo. Its number of calls grows exponentially (two 8-symbol reports: about 400,000 calls; 9 + 9 symbols exceed the 2,000,000-call budget), so it stops with a DNF note instead of running for hours.

**Compact transmission.** Primary: Huffman's algorithm with the two-queue method. The frequencies are counted in one pass with our own counter (a 38-slot list), and the leaves are put in order of (frequency, position in the alphabet) by our own insertion sort; merged nodes are created in ascending weight, so they form a second sorted queue, and each step takes the two lightest fronts. With k ≤ 38 distinct symbols the sort needs at most k(k − 1)/2 = 703 comparisons, after an O(n) frequency count. Neither step uses a library routine (Section 7.1); `collections.Counter` appears only in the verification function `check_code`. Baseline: a fixed 6-bit code (38 symbols need ⌈log₂ 38⌉ = 6 bits).

## 3.3 Conventions

- **Edit script.** Each edit names a position in the original report a: `replace a[i] X->Y`, `delete a[i] X`, `insert Y before a[i]`.
- **Tie rules** (so every run gives the same output): the traceback prefers the diagonal move (keep/replace), then delete, then insert. Huffman orders leaves by (frequency, alphabet position), takes a leaf before a merged node of equal weight, and gives bit 0 to the first node taken in a merge.
- **Single-symbol log.** Codeword `0`, one bit per symbol, because an empty codeword cannot be decoded.
- **Several report pairs** (group 46): the first pair in file order is used.
- **Invalid input** (empty phrase, empty log, symbol outside the alphabet, non-string) raises `InvalidInputError`. A phrase longer than the log returns no matches with a note.

## 3.4 Operation counts

| Algorithm | Counted operation | Preprocessing (separate) |
|---|---|---|
| KMP | symbol comparisons in the scan | symbol comparisons building the failure function |
| Naive search | symbol comparisons | — |
| Edit-distance DP | table cells filled (|a|·|b|) | — (traceback moves reported as `trace_steps`) |
| Plain recursion | recursive calls | — |
| Huffman | weight comparisons choosing nodes; merges | symbols counted; key comparisons of the leaf insertion sort (`sort_comparisons`) |
| Fixed code | symbols counted | — |

## 3.5 Correctness evidence

- **References outside `src/`.** All overlapping matches by `str.find` from i + 1; edit distance by memoised top-down recursion; minimum code length as the sum of Huffman merge weights on `heapq`. They use different methods from the module.
- **Random tests (seed 10).** KMP and naive search equal `str.find` on 450 random texts over 2-, 3- and 5-symbol alphabets, with KMP within 2n (scan) and 2m (table) comparisons. The edit-distance DP equals the memoised reference and the plain recursion on 300 random pairs of up to 7 symbols and the reference on 40 pairs of 20–120 symbols. The Huffman cost equals the heapq reference on 200 random logs.
- **Invariants checked on every output.** The edit script turns a into b and has exactly `distance` edits (`check_script`). The code gives every symbol a codeword, is prefix-free, has the reported total of at most 6n bits, and decoding the encoding returns the log (`check_code`).
- **Hand cases.** Overlaps (`AAAA` in `AAAAAA` at 0, 1, 2; `ABA` in `ABABABA` at 0, 2, 4), known failure tables, KITTEN → SITTING = 3 with the script `replace a[0] K->S; replace a[4] E->I; insert G before a[6]`, the Huffman code `A 0, B 10, C 11` for `AABC`, and the single-symbol log.
- **Against the master data.** The published phrase counts are overlapping occurrence counts, and `edit_bound` lies between the true distance and |a| + |b| (rules of the Iteration 1 validator). The tests assert that KMP reproduces every published count on all tier-S and all trap-49 cases, that KMP = naive = `str.find` on the seed-10 samples, that the distance is ≤ `edit_bound` with a valid script on all tier-S and tier-M cases and the L/X samples, and that the Huffman code is valid and optimal on tier S and the samples. `python -m src.main radio --check` runs the same checks on any tier and lists any mismatch as a possible data defect.

## 3.6 Trap 49 — the near-miss trap

A trap-49 log is at least 90% one repeated block of at most 8 symbols, and at least four phrases match except for their last symbol at half of all start positions. The naive search then compares about m symbols at each of those starts before it fails, Θ(n·m) in total, while KMP never moves backwards in the log and stays within 2n comparisons. The unit test shows the effect on a 2,000-symbol near-miss text with a 40-symbol phrase: naive search makes exactly 40 × 1,961 = 78,440 comparisons, KMP at most 4,000. The master test confirms the trap shape on the trap-49 samples (at least four near-miss phrases) and that KMP finds the published counts on every trap-49 case.

## 3.7 Results on master_release_v1

- **Test suite.** 117 tests pass with the master present (about 154 s on our laptop).
- **Tier S, all 1,429 cases** (`radio --check --tier S`, 5 s): KMP reproduces every published phrase count on 1,429/1,429 cases; the edit distance is ≤ `edit_bound` with a valid script on 1,429/1,429; the Huffman code is valid on 1,429/1,429. No case was skipped and no data defect was found.
- **Trap case 1-49** (`radio --case 1-49`): log of 68,127 symbols, reports of 288 and 286 symbols, `edit_bound` 69.

| Phrase | Length | Matches (= published count) | KMP comparisons | Naive comparisons | Naive / KMP |
|---|---|---|---|---|---|
| #0 | 2 | 6 | 135,897 | 135,902 | 1.00 |
| #1 | 4 | 6 | 135,883 | 270,399 | 1.99 |
| #2 | 8 | 6 | 135,855 | 535,216 | 3.94 |
| #3 | 12 | 6 | 135,827 | 794,575 | 5.85 |
| #4 | 20 | 5 | 135,790 | 1,297,619 | 9.56 |
| #5 | 40 | 0 | 135,865 | 2,468,860 | 18.17 |
| Total | | | 815,117 (207 ms) | 5,502,571 (1,317 ms) | 6.75 |

  KMP stays just under 2n = 136,254 comparisons for every phrase, whatever its length. The naive search grows with the phrase length: for the 40-symbol phrase it averages about 36 comparisons per start position, because the log almost matches the phrase almost everywhere. This is the near-miss trap working as designed.
- **Report comparison on 1-49.** The DP gives distance 59 (59 edits, the script check passes) from 82,368 cells in 52 ms, within the bound of 69. The plain recursion does not finish (DNF after 2,000,000 calls, about 1.1 s).
- **Compact transmission on 1-49.** The Huffman code needs 69,923 bits (about 1.03 bits per symbol) against 408,762 bits for the fixed 6-bit code, a saving of 82.9%. The log uses 37 of the 38 symbols, but its repetitive block makes a few of them very frequent, and those get very short codewords.
