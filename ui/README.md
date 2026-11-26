# LIFELINE interface (bonus, Section 11)

A Streamlit front end for the relief-command engine. It calls the engine in `src/` (loader, validation layer,
modules A, B, D, E, campaign coordinator) and shows the engine's own constraint checks next to every result.
It does not re-implement any algorithm, and nothing in `src/` or `tests/` was changed.

## Run

From the repository root:

```
pip install -r requirements-ui.txt
streamlit run ui/app.py
```

The sidebar loads `data/master/` (the master release as CSV files) if it exists, otherwise `cases.xlsx`. You can also
type another path or upload an `.xlsx` workbook. The first read of one case from the 342 MB master takes a few
seconds; every later action on that case is cached.

## What it does (against the bonus criteria)

| Criterion | Where |
|---|---|
| Loading a case | Sidebar: tier filter, quick picks of the README campaign cases (traps, tier L), search by case id |
| Running the algorithms | **Module explorer**: A (DP against greedy), B (Dijkstra against Bellman-Ford, with BFS fewest-roads route), D (heap, list scan, bucket queue), E (KMP / naive, edit-distance DP / recursion, Huffman / fixed code) |
| Tables, charts, routes, maps | Route map per day (cheapest route gold, fewest-roads route white dotted, closed roads rose dashed, cut-off locations hollow); bar charts for cargo value, route cost, waits by priority; step-by-step route table; release-order table |
| Seven-day campaign | **Seven-day campaign**: week at a glance, day inspector (input, decisions of primary and baseline, constraints checked, outcome), "where a simple choice fails" notes, Module E block, download of the day-by-day report |
| Five cases at once | **Compare cases**: plays the campaign on several cases with a progress bar; button that finds the cut-off landslide case |
| Experiments | **Experiments**: plots `results/results.csv` (log-log, one line per algorithm) |
| Feedback and invalid input | Spinners while computing; an unusable case, a missing data folder, a cut-off destination or a malformed results file gives a readable message, never a traceback |

## Files

- `ui/app.py` – the Streamlit app (pages, widgets, cached engine calls)
- `ui/helpers.py` – tables, map geometry and SVG, no Streamlit import
- `.streamlit/config.toml` – deep-wine theme (gold and rose)
- `requirements-ui.txt` – `streamlit`, `openpyxl`

## Screenshots for the report

Overview of a trap case (e.g. 6-47), the campaign "Where a simple choice fails" block, a day inspector with its map,
the route explorer on a cut-off day, and the Compare cases table.

## Things to play with

## Look and story

The look is taken from the analyst-dashboard theme: **deep wine** is the base (the midnight the story happens in), **gold** is the lifeline (routes that get through, shelters, buttons, headings) and **rose** is the danger (closed roads, hospitals, alarms, the truck). Cream is only text and the Paper map (sidebar, "Look": Night or Paper).

- **Animation:** a heartbeat line runs through the header; cards rise in; on the map the cheapest route draws itself from HQ, closed roads blink, destinations send out ripples and the truck pulses. The page animation respects the browser's reduced-motion setting; the map animation is SVG.
- **Story:** the Overview opens with "Chapter 0" (the situation, from the case's real numbers) and **the cast**: four duels, the exact method against its tempting shortcut. In the seven-day campaign, **Tell the story, day by day** (pace Fast / Normal / Slow) plays the week as seven chapters: the timeline fills up to the day, damage meters show the share of roads closed and locations cut off, and each chapter unfolds in beats (dawn briefing, the road, the cargo, the radio, the rivals, the verdict). An epilogue draws the moral from the numbers: what DP loaded beyond greedy, what the shortest-looking route would have cost, how many trips were saved from dead ends. Each inspected day opens with its chapter too.
