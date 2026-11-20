"""Hardware and software record for the experiments (Section 7.3: state the hardware, software
and measurement method). Written to results/environment.txt by `python -m src.main bench --env`."""
import os
import platform
import sys
import time

from .timer import DNF_LIMIT_S, REPEATS, WARMUP


def environment():
    """A dict describing this machine and Python. The CPU model comes from platform.processor()
    (on Windows it names the CPU family; add the exact model from Task Manager if it is vague)."""
    clock = time.get_clock_info("perf_counter")
    return {
        "date": time.strftime("%Y-%m-%d %H:%M:%S %z"),
        "os": platform.platform(),
        "machine": platform.machine(),
        "processor": platform.processor() or "unknown",
        "logical_cpus": os.cpu_count(),
        "python": sys.version.split()[0],
        "implementation": platform.python_implementation(),
        "timer": f"time.perf_counter ({clock.implementation}, resolution {clock.resolution:.1e} s)",
        "method": (f"single thread, {WARMUP} discarded warm-up run, median of {REPEATS} timed runs with "
                   f"IQR, gc off during each run, input built before timing, memory by tracemalloc in "
                   f"a separate run, DNF if a run exceeds {DNF_LIMIT_S:.0f} s"),
    }


def environment_text():
    return "\n".join(f"{k:15s}: {v}" for k, v in environment().items()) + "\n"
