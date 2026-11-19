"""Trusted references for Module B, written independently of src/modules/routes.py.

Both use Floyd-Warshall on an adjacency matrix (O(V^3), only for small V): one with the
directed step cost minutes + penalty of the location entered, one with every road counting 1.
"""
INF = float("inf")


def _matrix(V, roads, penalty, blocked, unit):
    d = [[INF] * V for _ in range(V)]
    for i in range(V):
        d[i][i] = 0
    for road_no, u, v, minutes in roads:
        if road_no in blocked:
            continue
        d[u][v] = min(d[u][v], 1 if unit else minutes + penalty[v])
        d[v][u] = min(d[v][u], 1 if unit else minutes + penalty[u])
    for k in range(V):
        dk = d[k]
        for i in range(V):
            dik = d[i][k]
            if dik == INF:
                continue
            di = d[i]
            for j in range(V):
                if dik + dk[j] < di[j]:
                    di[j] = dik + dk[j]
    return d


def all_pairs_cost(V, roads, penalty, blocked=()):
    """roads: (road_no, u, v, minutes). Returns d[i][j] = cheapest cost i -> j, INF if none."""
    return _matrix(V, roads, penalty, set(blocked), unit=False)


def all_pairs_roads(V, roads, blocked=()):
    """Fewest number of roads between every pair, INF if none."""
    return _matrix(V, roads, [0] * V, set(blocked), unit=True)
