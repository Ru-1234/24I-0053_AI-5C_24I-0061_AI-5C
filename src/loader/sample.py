"""Seed-based samples of the master dataset (project statement, Section 4.3).

A sample of N cases of a tier is the cases of that tier at positions
s mod 7, s mod 7 + 7, s mod 7 + 14, ... in master order, taking the first N (s = group seed).
For group 10: positions 3, 10, 17, ...
"""

GROUP_SEED = 10


class SampleError(Exception):
    pass


def sample_positions(count_in_tier, n, seed=GROUP_SEED):
    start = seed % 7
    return list(range(start, count_in_tier, 7))[:n]


def sample_ids(dataset, tier, n, seed=GROUP_SEED, allow_short=False):
    """Case ids of the sample. Raises SampleError if the tier holds fewer than n sample positions."""
    if n < 1:
        raise SampleError("sample size must be at least 1")
    ids = dataset.ids_of_tier(tier)
    picked = [ids[p] for p in sample_positions(len(ids), n, seed)]
    if len(picked) < n and not allow_short:
        raise SampleError(
            f"tier {tier} has {len(ids)} cases, so only {len(picked)} sample positions "
            f"({seed % 7}, {seed % 7 + 7}, ...) exist; asked for {n}")
    return picked
