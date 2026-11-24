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
| Tables, charts, routes, maps | Route map per day (cheapest route mint, fewest-roads route white dotted, closed roads coral dashed, cut-off locations hollow); bar charts for cargo value, route cost, waits by priority; step-by-step route table; release-order table |
| Seven-day campaign | **Seven-day campaign**: week at a glance, day inspector (input, decisions of primary and baseline, constraints checked, outcome), "where a simple choice fails" notes, Module E block, download of the day-by-day report |
| Five cases at once | **Compare cases**: plays the campaign on several cases with a progress bar; button that finds the cut-off landslide case |
| Experiments | **Experiments**: plots `results/results.csv` (log-log, one line per algorithm) |
| Feedback and invalid input | Spinners while computing; an unusable case, a missing data folder, a cut-off destination or a malformed results file gives a readable message, never a traceback |

## Files

- `ui/app.py` – the Streamlit app (pages, widgets, cached engine calls)
- `ui/helpers.py` – tables, map geometry and SVG, no Streamlit import
- `.streamlit/config.toml` – deep-sea navy theme (mint and coral)
- `requirements-ui.txt` – `streamlit`, `openpyxl`

## Screenshots for the report

Overview of a trap case (e.g. 6-47), the campaign "Where a simple choice fails" block, a day inspector with its map,
the route explorer on a cut-off day, and the Compare cases table.

## Things to play with

## Look and story

Three colours, each with a meaning: **deep-sea navy** is the base (the night the story happens in), **mint** is the lifeline (routes that get through, shelters, "all good"), **coral** is the danger (closed roads, hospitals, alarms, the truck). White is only text and the Paper map (sidebar, "Look": Night or Paper).

- **Animation:** an ECG "lifeline" runs through the header; cards rise in; the cheapest route draws itself from HQ on the map, closed roads blink, destinations send out ripples and the truck pulses. Animation respects the browser's reduced-motion setting for the page; the map animation is SVG and can be paused by choosing no animation in the OS.
- **Story:** the Overview opens with "Chapter 0", a few sentences built from the case's real numbers. In the seven-day campaign, **Tell the story, day by day** plays the week as seven chapters (pace: Fast / Normal / Slow): the timeline lights up, the sentences fade in, the map draws the route, and an epilogue sums up the week. Each inspected day also opens with its chapter.

| Where | What you can do |
|---|---|
| Seven-day campaign, day inspector | Drag the **truck slider** to drive the cheapest route road by road. |
| Explorer, B · Route planning | Same **drive replay** with a running cost, and **"What if a road on the route closes?"**: pick a road, see the new cost, the detour and the new map (or the "no route left" message). |
| Explorer, A · Relief inventory | **Capacity slider** (DP and greedy react at once) and **Beat the engine**: pick crates yourself, see weight and value live, an over-capacity error, your percentage of the optimum, and buttons that reveal the DP or greedy answer. Matching the DP gives balloons. |
| Explorer, D · Emergency queue | **Time slider**: arrived / answered / waiting, who is answered now, next in line, last answered, plus a backlog-over-time chart. |

These only call the engine in `src/`; nothing there is changed.
