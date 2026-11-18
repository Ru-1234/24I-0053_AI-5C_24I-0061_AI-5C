"""Trusted references for Module E, kept outside src/ (project statement, Section 7.2).

They use different methods from the module, so a bug in one is unlikely to be repeated in the other.
"""
import heapq
from collections import Counter
from functools import lru_cache


def all_occurrences(text, pattern):
    """Every start position of pattern in text, overlaps included (str.find from i + 1)."""
    out, i = [], text.find(pattern)
    while i != -1:
        out.append(i)
        i = text.find(pattern, i + 1)
    return out


def edit_distance(a, b):
    """Edit distance by memoised recursion (top-down), for short strings only."""
    if len(a) + len(b) > 400:
        raise ValueError("reference edit distance is limited to short strings")

    @lru_cache(maxsize=None)
    def ed(i, j):
        if i == len(a):
            return len(b) - j
        if j == len(b):
            return len(a) - i
        if a[i] == b[j]:
            return ed(i + 1, j + 1)
        return 1 + min(ed(i + 1, j + 1), ed(i + 1, j), ed(i, j + 1))

    return ed(0, 0)


def optimal_code_length(log):
    """Minimum total length of a prefix-free code for log: the sum of all merge weights of
    Huffman's algorithm, computed with heapq (a different structure from the module's two queues).
    A single distinct symbol needs 1 bit per symbol."""
    freq = list(Counter(log).values())
    if len(freq) == 1:
        return freq[0]
    heapq.heapify(freq)
    total = 0
    while len(freq) > 1:
        x = heapq.heappop(freq) + heapq.heappop(freq)
        total += x
        heapq.heappush(freq, x)
    return total
