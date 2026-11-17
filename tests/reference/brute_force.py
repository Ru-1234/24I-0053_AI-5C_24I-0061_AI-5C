"""Trusted reference for Module A, kept outside src/ (project statement, Section 7.2).

Exhaustive search over all 2^n subsets. Only for small n (the tests use n <= 14).
"""


def best_load_value(weights, values, capacity):
    """Maximum total value of a subset with total weight <= capacity."""
    n = len(weights)
    if n > 20:
        raise ValueError("brute force is limited to n <= 20")
    best = 0
    for mask in range(1 << n):
        w = v = 0
        for i in range(n):
            if mask >> i & 1:
                w += weights[i]
                v += values[i]
        if w <= capacity and v > best:
            best = v
    return best
