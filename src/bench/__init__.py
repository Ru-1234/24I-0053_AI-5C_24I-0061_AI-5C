"""Benchmark harness: timing, operation counts, memory, results.csv, pooling, synthetic maps, growth fits."""
from .timer import Measurement, measure, median_iqr, peak_memory, ops_of, DNF_LIMIT_S, REPEATS, WARMUP
from .results import COLUMNS, ResultRow, row_from, append_rows, read_rows
from .pool import PoolError, consecutive_ids, pool_crates, pool_alarms, pool_log, pool_reports
from .synth import synthetic_network, hop_depth
from .fit import Fit, FitError, fit_power, fit_exponential, relative_error, predict_next, t95, MIN_SIZES
from .plan import Experiment, EXPERIMENTS, BY_NAME, geometric, describe_plan, fit_table, should_skip
from .env import environment, environment_text

__all__ = ["Measurement", "measure", "median_iqr", "peak_memory", "ops_of", "DNF_LIMIT_S", "REPEATS",
           "WARMUP", "COLUMNS", "ResultRow", "row_from", "append_rows", "read_rows",
           "PoolError", "consecutive_ids", "pool_crates", "pool_alarms", "pool_log", "pool_reports",
           "synthetic_network", "hop_depth",
           "Fit", "FitError", "fit_power", "fit_exponential", "relative_error", "predict_next", "t95",
           "MIN_SIZES", "Experiment", "EXPERIMENTS", "BY_NAME", "geometric", "describe_plan", "fit_table",
           "should_skip", "environment", "environment_text"]
