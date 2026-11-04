# LIFELINE generator (Iteration 1)

Writes `cases.xlsx` (50 cases, 20 sheets) from the group seed. Group 10.

## Reproduce the file (one command, run from the project root)

```
python generator/generate.py --seed 10 --out cases.xlsx
```

Requirements: Python 3.9+ and `openpyxl` (`pip install openpyxl`). Runs in about 10 seconds.

## What it guarantees

* **Deterministic.** All randomness comes from `random.Random("LIFELINE|<seed>|<case_no>|<attempt>")`,
  so the same seed always gives a byte-identical workbook (checked by generating twice and comparing every cell).
* **Correct by construction.** Planted tour, cover, safety assignment and ration selection are built first and
  the data is derived from them; pattern counts, `edit_bound`, `tour_length` and the tier-S `claims` are computed
  from the finished data, never typed in.
* **Variety rules** (greedy not optimal, fewest-roads not cheapest, safety-ratio bands, no equal modules) are met
  by rejection sampling with a fixed attempt number, so they are reproducible too.
* No external data. Only the standard library plus `openpyxl` (used only to write the workbook).

## Layout of the code

| Part | Functions |
|---|---|
| Crates and traps 46/47 | `gen_crates`, `trap46`, `trap47`, `pick_capacity` |
| Network, waves, trap 48 | `gen_network`, `build_graph`, `build_highway`, `gen_trap48`, `gen_waves` |
| Radio log, patterns, reports, trap 49 | `gen_log`, `gen_patterns`, `gen_reports` |
| Windows, alarms | `gen_windows`, `gen_incidents` |
| Sites and planted tour | `gen_sites` (nearest neighbour, best of two tie-breaks, then 2-opt) |
| Drum, sensors, safety, rations | `gen_drum`, `gen_sensors`, `gen_safety`, `gen_rations` |
| Tier-S exact claims | `knap_opt`, `best_windows`, `drum_opt`, `tour_opt`, `cover_min` |

The checker that re-verifies everything independently is in `../validator/`.
