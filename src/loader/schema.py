"""Column layout of the LIFELINE data (cases.xlsx / master CSVs).

Same 20 sheets, same column order as the Iteration 1 generator and validator.
The type string has one letter per column: 's' = text, 'i' = integer.
"""

ALPHABET = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-")  # 38 radio symbols

SHEETS = {
    "cases": (["case_id", "group_seed", "case_no", "tier", "scenario", "capacity",
               "target_0", "target_1", "target_2", "edit_bound", "tour_length",
               "sensor_nodes", "sensor_k", "safety_vars", "rations_target"], "siisiiiiiiiiiii"),
    "crates": (["case_id", "crate_id", "cat", "weight", "value", "expiry", "serial"], "siiiiii"),
    "locations": (["case_id", "loc_id", "type", "penalty"], "sisi"),
    "roads": (["case_id", "road_no", "u", "v", "minutes", "cable"], "siiiii"),
    "waves": (["case_id", "wave_no", "road_no"], "sii"),
    "radio_log": (["case_id", "part", "text"], "sis"),
    "radio_patterns": (["case_id", "pattern_no", "pattern", "count"], "sisi"),
    "radio_reports": (["case_id", "report_a", "report_b"], "sss"),
    "windows": (["case_id", "window_id", "start", "finish", "value"], "siiii"),
    "incidents": (["case_id", "alarm_id", "tick", "priority"], "siii"),
    "sites": (["case_id", "site_no", "x", "y"], "siii"),
    "tour": (["case_id", "step", "site_no"], "sii"),
    "pipeline_dims": (["case_id", "idx", "dim"], "sii"),
    "drum_prices": (["case_id", "length", "price"], "sii"),
    "sensor_edges": (["case_id", "u", "v"], "sii"),
    "sensor_cover": (["case_id", "node"], "si"),
    "safety_rules": (["case_id", "rule_no", "lit_1", "lit_2", "lit_3"], "siiii"),
    "safety_planted": (["case_id", "switch", "value"], "sii"),
    "rations": (["case_id", "item", "value", "planted"], "siii"),
    "claims": (["case_id", "cargo_opt", "window_count_opt", "window_value_opt",
                "drum_opt", "tour_opt", "cover_min"], "siiiiii"),
}

# If one of these sheets is requested and its file is missing, loading stops with an error.
REQUIRED_SHEETS = ("cases", "crates", "locations", "roads", "waves", "radio_log",
                   "radio_patterns", "radio_reports", "windows", "incidents", "claims")

# Sheets behind each data part (a module cannot run if its sheets were not loaded).
PART_SHEETS = {
    "cases": ("cases",),
    "crates": ("crates",),
    "network": ("locations", "roads", "waves"),
    "radio": ("radio_log", "radio_patterns", "radio_reports"),
    "windows": ("windows",),
    "incidents": ("incidents",),
}

# Which data parts each decision module needs (used by validation.require()).
MODULE_PARTS = {
    "A": ("cases", "crates"),            # relief inventory (knapsack)
    "B": ("cases", "network"),           # route planning
    "D": ("cases", "incidents"),         # emergency queue
    "E": ("cases", "radio"),             # radio logs
    "C": ("cases", "windows"),           # rescue windows (used only by the campaign filter)
    "CAMPAIGN": ("cases", "crates", "network", "incidents"),
}

TIERS = ("S", "M", "L", "X")


def tier_of(case_no):
    """Tier fixed by the project statement: 0-19 S, 20-39 M, 40-45 L, 46-49 X."""
    return "S" if case_no < 20 else "M" if case_no < 40 else "L" if case_no < 46 else "X"
