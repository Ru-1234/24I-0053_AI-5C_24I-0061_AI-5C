"""Module E: radio logs (phrase search, report comparison, compact transmission).

Three problems on the radio data of a case (project statement, Section 5, module E):

1. Phrase search. Given the log T (n symbols) and a phrase P (m symbols), report every start
   position i with T[i:i+m] == P, overlaps included.
     Primary:  kmp_search         O(n + m) time, O(m) extra memory (failure function).
     Baseline: naive_search       O(n * m) time in the worst case, O(1) extra memory.

2. Report comparison. Given reports a and b, find the minimum number of insertions, deletions
   and replacements (each costs 1) that turn a into b (edit distance), with an edit script.
     Primary:  edit_distance_dp   O(|a| * |b|) time and table memory, plus an O(|a| + |b|) traceback.
     Baseline: edit_distance_recursive   plain recursion, no memo: exponential. It stops with a
               DNF note when it exceeds its call budget.

3. Compact transmission. Give every symbol of the log a binary codeword so that no codeword is a
   prefix of another and the encoded log (sum of frequency * codeword length) is as short as
   possible.
     Primary:  huffman_code       O(n) to count the frequencies (own loop), O(k^2) insertion sort of
               the k <= 38 distinct symbols, then O(k) merges with the two-queue method.
     Baseline: fixed_code         6 bits per symbol (38 symbols need ceil(log2 38) = 6 bits).

Conventions (fixed so that every run gives the same output):
  * Positions are 0-based indexes into the log after its parts are joined in part order.
  * Edit-script traceback tie rule: when several moves are optimal, prefer the diagonal move
    (keep or replace), then delete, then insert.
  * Huffman tie rule: leaves are ordered by (frequency, position of the symbol in SYMBOLS).
    When the front leaf and the front merged node have equal weight, the leaf is taken first.
    The first node taken in a merge gets bit 0, the second bit 1.
  * A log with a single distinct symbol gets the codeword "0" (1 bit per symbol); a code with an
    empty codeword would not be decodable.

Operation counts (string-processing family; preprocessing counted separately):
  * KMP: "comparisons" = symbol comparisons between log and phrase during the scan;
         "table_comparisons" = symbol comparisons while building the failure function (preprocessing).
  * Naive: "comparisons" = symbol comparisons between log and phrase.
  * Edit-distance DP: "cells" = table cells filled (|a| * |b|), "trace_steps" = traceback moves.
  * Recursion: "calls" = recursive calls made.
  * Huffman: "comparisons" = weight comparisons while choosing nodes, "merges" = internal nodes built,
             "symbols" = log symbols counted (frequency pass), "sort_comparisons" = key comparisons
             of the insertion sort that orders the leaves (preprocessing).
  * Fixed code: "symbols" = log symbols counted.
"""
from array import array
from collections import Counter
from dataclasses import dataclass, field

from ..loader.schema import ALPHABET
from ..validation import InvalidInputError, require

SYMBOLS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-"   # the 38 radio symbols in their fixed order
SYMBOL_INDEX = {s: i for i, s in enumerate(SYMBOLS)}
FIXED_BITS = 6                                        # 2**6 = 64 >= 38
RECURSION_CALL_BUDGET = 2_000_000                     # the recursive baseline stops (DNF) beyond this

assert set(SYMBOLS) == set(ALPHABET) and len(SYMBOLS) == 38


# ---------------------------------------------------------------- result types

@dataclass
class Matches:
    """All start positions (ascending) of one phrase in one text."""
    algorithm: str
    pattern: str
    positions: tuple
    ops: dict = field(default_factory=dict)
    note: str = ""

    def __str__(self):
        shown = ", ".join(map(str, self.positions[:10])) + (", ..." if len(self.positions) > 10 else "")
        return (f"{self.algorithm}: {len(self.positions)} matches of {self.pattern!r}"
                + (f" at [{shown}]" if self.positions else "") + (f" ({self.note})" if self.note else ""))


@dataclass(frozen=True)
class EditOp:
    """One edit. pos is an index into the ORIGINAL report a.

    replace: a[pos] becomes new    delete: a[pos] is removed    insert: new goes in before a[pos]
    """
    kind: str          # "replace", "delete" or "insert"
    pos: int
    old: str = ""      # the symbol of a that is replaced or deleted
    new: str = ""      # the symbol of b that is written or inserted

    def __str__(self):
        if self.kind == "replace":
            return f"replace a[{self.pos}] {self.old}->{self.new}"
        if self.kind == "delete":
            return f"delete a[{self.pos}] {self.old}"
        return f"insert {self.new} before a[{self.pos}]"


@dataclass
class EditResult:
    """Edit distance between two reports, with an edit script (the DP) or without (the recursion)."""
    algorithm: str
    distance: object          # int, or None when the baseline did not finish
    script: tuple = ()
    ops: dict = field(default_factory=dict)
    note: str = ""

    def __str__(self):
        if self.distance is None:
            return f"{self.algorithm}: did not finish ({self.note})"
        return (f"{self.algorithm}: distance {self.distance}"
                + (f", {len(self.script)} edits" if self.script or self.algorithm == "dp" else "")
                + (f" ({self.note})" if self.note else ""))


@dataclass
class Code:
    """A binary code for the symbols of a log. codes maps symbol -> codeword ('0'/'1' string)."""
    algorithm: str
    codes: dict
    total_bits: int
    ops: dict = field(default_factory=dict)
    note: str = ""

    def __str__(self):
        return (f"{self.algorithm}: {self.total_bits} bits for {len(self.codes)} distinct symbols"
                + (f" ({self.note})" if self.note else ""))


# ---------------------------------------------------------------- input handling

def _need_text(name, s, allow_empty=True):
    if not isinstance(s, str):
        raise InvalidInputError(f"{name} must be a string, got {type(s).__name__}")
    if not allow_empty and not s:
        raise InvalidInputError(f"{name} is empty")
    return s


# ---------------------------------------------------------------- 1. phrase search

def failure_function(pattern, ops=None):
    """fail[q] = length of the longest proper prefix of pattern[:q+1] that is also its suffix.

    Kept as its own function so that it can be tested (and fault-injected) on its own.
    ops (a dict) receives "table_comparisons" if given.
    """
    _need_text("pattern", pattern, allow_empty=False)
    m = len(pattern)
    fail = [0] * m
    k = comps = 0
    for q in range(1, m):
        while True:
            comps += 1
            if pattern[k] == pattern[q]:
                k += 1
                break
            if k == 0:
                break
            k = fail[k - 1]
        fail[q] = k
    if ops is not None:
        ops["table_comparisons"] = ops.get("table_comparisons", 0) + comps
    return fail


def kmp_search(text, pattern):
    """Every start position of pattern in text, overlaps included (Knuth-Morris-Pratt).

    After a full match the scan continues from fail[m-1], so overlapping matches are found.
    Each symbol comparison either advances the text position or shortens the current match,
    so the scan makes at most 2n comparisons.
    """
    _need_text("text", text)
    _need_text("pattern", pattern, allow_empty=False)
    ops = {"comparisons": 0, "table_comparisons": 0}
    n, m = len(text), len(pattern)
    if m > n:
        return Matches("kmp", pattern, (), ops, "phrase longer than the log")
    fail = failure_function(pattern, ops)
    out, q, comps = [], 0, 0
    for i in range(n):
        c = text[i]
        while True:
            comps += 1
            if pattern[q] == c:
                q += 1
                break
            if q == 0:
                break
            q = fail[q - 1]
        if q == m:
            out.append(i - m + 1)
            q = fail[q - 1]
    ops["comparisons"] = comps
    return Matches("kmp", pattern, tuple(out), ops)


def naive_search(text, pattern):
    """Baseline: try every start position and compare symbol by symbol until a mismatch."""
    _need_text("text", text)
    _need_text("pattern", pattern, allow_empty=False)
    n, m = len(text), len(pattern)
    if m > n:
        return Matches("naive", pattern, (), {"comparisons": 0}, "phrase longer than the log")
    out, comps = [], 0
    for s in range(n - m + 1):
        j = 0
        while j < m:
            comps += 1
            if text[s + j] != pattern[j]:
                break
            j += 1
        if j == m:
            out.append(s)
    return Matches("naive", pattern, tuple(out), {"comparisons": comps})


SEARCH = {"kmp": kmp_search, "naive": naive_search}


# ---------------------------------------------------------------- 2. report comparison

def edit_distance_dp(a, b):
    """Edit distance by dynamic programming, with an edit script.

    D[i][j] = edit distance between a[:i] and b[:j]:
      D[i][0] = i, D[0][j] = j,
      D[i][j] = min(D[i-1][j-1] + (a[i-1] != b[j-1]),   keep / replace
                    D[i-1][j] + 1,                       delete a[i-1]
                    D[i][j-1] + 1)                       insert b[j-1]
    The whole table is kept (one array of unsigned ints per row) for the traceback.
    """
    _need_text("report a", a)
    _need_text("report b", b)
    n, m = len(a), len(b)
    rows = [array("I", range(m + 1))]
    for i in range(1, n + 1):
        ca, prev = a[i - 1], rows[-1]
        cur = [i] * (m + 1)
        left = i
        for j in range(1, m + 1):
            best = prev[j - 1] + (ca != b[j - 1])
            up = prev[j] + 1
            if up < best:
                best = up
            if left + 1 < best:
                best = left + 1
            cur[j] = left = best
        rows.append(array("I", cur))

    # traceback from (n, m); tie rule: diagonal, then delete, then insert
    script, i, j, steps = [], n, m, 0
    while i > 0 or j > 0:
        steps += 1
        d = rows[i][j]
        if i > 0 and j > 0 and rows[i - 1][j - 1] + (a[i - 1] != b[j - 1]) == d:
            if a[i - 1] != b[j - 1]:
                script.append(EditOp("replace", i - 1, a[i - 1], b[j - 1]))
            i, j = i - 1, j - 1
        elif i > 0 and rows[i - 1][j] + 1 == d:
            script.append(EditOp("delete", i - 1, a[i - 1], ""))
            i -= 1
        else:
            script.append(EditOp("insert", i, "", b[j - 1]))
            j -= 1
    script.reverse()
    dist = rows[n][m]
    if len(script) != dist:     # internal consistency: one edit per unit of distance
        raise AssertionError(f"traceback has {len(script)} edits but the table says {dist}")
    return EditResult("dp", dist, tuple(script), {"cells": n * m, "trace_steps": steps})


class _OutOfBudget(Exception):
    pass


def edit_distance_recursive(a, b, budget=RECURSION_CALL_BUDGET):
    """Baseline: the recurrence above evaluated by plain recursion (no memo), distance only.

    The number of calls grows exponentially with the report lengths. After `budget` calls the
    function gives up and returns distance None with a DNF note, instead of running for hours.
    """
    _need_text("report a", a)
    _need_text("report b", b)
    if len(a) + len(b) > 900:   # would also exceed Python's recursion depth
        return EditResult("recursion", None, (), {"calls": 0},
                          f"DNF: reports too long for plain recursion ({len(a)} + {len(b)} symbols)")
    calls = 0

    def ed(i, j):
        nonlocal calls
        calls += 1
        if calls > budget:
            raise _OutOfBudget
        if i == 0:
            return j
        if j == 0:
            return i
        return min(ed(i - 1, j - 1) + (a[i - 1] != b[j - 1]), ed(i - 1, j) + 1, ed(i, j - 1) + 1)

    try:
        d = ed(len(a), len(b))
    except _OutOfBudget:
        return EditResult("recursion", None, (), {"calls": budget},
                          f"DNF: more than {budget:,} calls")
    return EditResult("recursion", d, (), {"calls": calls})


EDIT = {"dp": edit_distance_dp, "recursion": edit_distance_recursive}


def apply_script(a, script):
    """Apply an edit script (positions in the original a, in ascending order) and return the result.

    Raises InvalidInputError if the script does not fit a (wrong symbol, positions out of order).
    """
    out, pos = [], 0
    for op in script:
        if op.pos < pos or op.pos > len(a):
            raise InvalidInputError(f"edit {op} is out of order or outside the report")
        out.append(a[pos:op.pos])
        pos = op.pos
        if op.kind == "insert":
            out.append(op.new)
        elif op.kind in ("replace", "delete"):
            if pos >= len(a) or a[pos] != op.old:
                raise InvalidInputError(f"edit {op} does not match the report")
            if op.kind == "replace":
                out.append(op.new)
            pos += 1
        else:
            raise InvalidInputError(f"unknown edit kind {op.kind!r}")
    out.append(a[pos:])
    return "".join(out)


def check_script(a, b, result):
    """Problems with an edit result (empty list = valid): the script turns a into b and has
    exactly `distance` edits, each of which really changes something."""
    problems = []
    if result.distance is None:
        return ["no distance (the algorithm did not finish)"]
    if len(result.script) != result.distance:
        problems.append(f"script has {len(result.script)} edits but distance is {result.distance}")
    if any(op.kind == "replace" and op.old == op.new for op in result.script):
        problems.append("a replace keeps the same symbol")
    try:
        got = apply_script(a, result.script)
    except InvalidInputError as e:
        return problems + [str(e)]
    if got != b:
        problems.append("applying the script to a does not give b")
    return problems


# ---------------------------------------------------------------- 3. compact transmission

def _frequencies(log):
    """Symbol -> number of occurrences, for the symbols that occur. One pass over the log with our
    own counter in a 38-slot list (Section 7.1: no library routine inside the evaluated algorithm)."""
    _need_text("log", log, allow_empty=False)
    counts = [0] * len(SYMBOLS)
    index = SYMBOL_INDEX
    bad = []
    for s in log:
        i = index.get(s)
        if i is None:
            bad.append(s)
        else:
            counts[i] += 1
    if bad:
        shown = list(dict.fromkeys(bad))[:5]   # first five distinct bad symbols, in log order
        raise InvalidInputError(f"log uses symbols outside the 38-symbol alphabet: {shown}")
    return {SYMBOLS[i]: c for i, c in enumerate(counts) if c}


def _leaf_order(freq, ops):
    """The distinct symbols ordered by (frequency, position in SYMBOLS), by insertion sort.

    k <= 38 leaves, so insertion sort (O(k^2) comparisons, at most 703) is cheaper here than any
    O(k log k) method's overhead. The keys are unique (the position breaks every tie), so the order
    is total. Key comparisons are counted in ops["sort_comparisons"] (preprocessing).
    """
    leaves = []
    comps = 0
    for s in freq:                                  # freq is in SYMBOLS order
        key = (freq[s], SYMBOL_INDEX[s])
        j = len(leaves)
        leaves.append(s)
        while j > 0:
            comps += 1
            prev = leaves[j - 1]
            if (freq[prev], SYMBOL_INDEX[prev]) > key:
                leaves[j] = prev
                j -= 1
            else:
                break
        leaves[j] = s
    ops["sort_comparisons"] = comps
    return leaves


def huffman_code(log):
    """Minimum-total-length prefix-free code (Huffman), built with the two-queue method.

    Queue 1 holds the leaves sorted by (frequency, symbol position in SYMBOLS); queue 2 holds the
    merged nodes in the order they are built, which is also ascending weight. Each step takes the
    two lightest nodes from the fronts of the queues (a leaf wins a tie) and merges them.
    """
    freq = _frequencies(log)
    ops = {"comparisons": 0, "merges": 0, "symbols": len(log)}
    leaves = _leaf_order(freq, ops)
    if len(leaves) == 1:
        s = leaves[0]
        return Code("huffman", {s: "0"}, freq[s], ops, "one distinct symbol: codeword '0'")

    # a node is (weight, symbol or None, left, right)
    q1 = [(freq[s], s, None, None) for s in leaves]
    q2 = []
    i1 = i2 = 0

    def take():
        nonlocal i1, i2
        if i1 < len(q1) and i2 < len(q2):
            ops["comparisons"] += 1
            if q1[i1][0] <= q2[i2][0]:
                i1 += 1
                return q1[i1 - 1]
            i2 += 1
            return q2[i2 - 1]
        if i1 < len(q1):
            i1 += 1
            return q1[i1 - 1]
        i2 += 1
        return q2[i2 - 1]

    for _ in range(len(leaves) - 1):
        x = take()
        y = take()
        q2.append((x[0] + y[0], None, x, y))
        ops["merges"] += 1
    root = q2[-1]

    codes, stack = {}, [(root, "")]
    while stack:                       # iterative walk: first-taken child gets 0
        node, prefix = stack.pop()
        if node[1] is not None:
            codes[node[1]] = prefix
        else:
            stack.append((node[3], prefix + "1"))
            stack.append((node[2], prefix + "0"))
    total = sum(freq[s] * len(c) for s, c in codes.items())
    return Code("huffman", codes, total, ops)


def fixed_code(log):
    """Baseline: every symbol gets the 6-bit binary number of its position in SYMBOLS."""
    freq = _frequencies(log)
    codes = {s: format(SYMBOL_INDEX[s], f"0{FIXED_BITS}b") for s in freq}
    return Code("fixed", codes, FIXED_BITS * len(log), {"symbols": len(log)})


CODES = {"huffman": huffman_code, "fixed": fixed_code}


def encode(log, codes):
    try:
        return "".join(codes[s] for s in log)
    except KeyError as e:
        raise InvalidInputError(f"symbol {e.args[0]!r} has no codeword") from None


def decode(bits, codes):
    """Decode a bit string with a prefix-free code by walking a binary trie."""
    trie = {}
    for s, c in codes.items():
        node = trie
        for bit in c[:-1]:
            node = node.setdefault(bit, {})
            if not isinstance(node, dict):
                raise InvalidInputError("the code is not prefix-free")
        if c[-1] in node:
            raise InvalidInputError("the code is not prefix-free")
        node[c[-1]] = s
    out, node = [], trie
    for bit in bits:
        if bit not in node:
            raise InvalidInputError("the bits are not a valid encoding")
        node = node[bit]
        if isinstance(node, str):
            out.append(node)
            node = trie
    if node is not trie:
        raise InvalidInputError("the bits end in the middle of a codeword")
    return "".join(out)


def is_prefix_free(codes):
    """True if no codeword is empty and none is a prefix of another (sorted-neighbour check)."""
    words = sorted(codes.values())
    if any(not w or set(w) - {"0", "1"} for w in words):
        return False
    return all(not words[k + 1].startswith(words[k]) for k in range(len(words) - 1))


def check_code(log, code):
    """Problems with a code for a log (empty list = valid): every symbol has a codeword, the code
    is prefix-free, total_bits is right and at most 6 bits per symbol, and decoding gives the log."""
    problems = []
    freq = Counter(log)       # verification only: a library count, independent of _frequencies
    missing = sorted(set(freq) - set(code.codes))
    if missing:
        return [f"symbols without a codeword: {missing[:5]}"]
    if not is_prefix_free(code.codes):
        return ["the code is not prefix-free"]
    total = sum(freq[s] * len(code.codes[s]) for s in freq)
    if total != code.total_bits:
        problems.append(f"reported {code.total_bits} bits but the encoding has {total}")
    if total > FIXED_BITS * len(log):
        problems.append(f"{total} bits is more than the fixed 6-bit code ({FIXED_BITS * len(log)})")
    if decode(encode(log, code.codes), code.codes) != log:
        problems.append("decoding the encoding does not give the log back")
    return problems


# ---------------------------------------------------------------- case entry points

def search_phrases(case, algorithm="kmp"):
    """Module E phrase search on a loaded, validated case: one Matches per phrase, in pattern_no order."""
    require(case, "E")
    if algorithm not in SEARCH:
        raise InvalidInputError(f"unknown search algorithm {algorithm!r}; use one of {sorted(SEARCH)}")
    return [SEARCH[algorithm](case.radio_log, p.pattern) for p in case.patterns]


def count_mismatches(case, matches):
    """(pattern_no, found, published count) for every phrase whose number of matches differs
    from the count in radio_patterns (overlapping occurrences, as the Iteration 1 validator counts)."""
    return [(p.pattern_no, len(m.positions), p.count)
            for p, m in zip(case.patterns, matches) if len(m.positions) != p.count]


def compare_reports(case, algorithm="dp"):
    """Module E report comparison on the case's first report pair."""
    require(case, "E")
    if algorithm not in EDIT:
        raise InvalidInputError(f"unknown edit-distance algorithm {algorithm!r}; use one of {sorted(EDIT)}")
    return EDIT[algorithm](case.report_a, case.report_b)


def compress_log(case, algorithm="huffman"):
    """Module E compact transmission of the case's log."""
    require(case, "E")
    if algorithm not in CODES:
        raise InvalidInputError(f"unknown code {algorithm!r}; use one of {sorted(CODES)}")
    return CODES[algorithm](case.radio_log)
