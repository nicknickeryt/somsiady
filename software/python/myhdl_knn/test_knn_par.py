"""Testy wariantów v1 (P = 1) i v2 (P = 2, 4, 8): te same przypadki co test_knn_hw.py.

Implementacja jest parametrem testu: model (argsort, wstawianie) i układ knn_par
dla każdego P dostają te same dane i muszą dać te same odpowiedzi.

    py -m pytest test_knn_par.py -v          # szybkie testy (małe albumy), kilkanaście sekund
    py test_knn_par.py                       # 20 zapytań na pełnym albumie, wszystkie P
    py test_knn_par.py --all                 # wszystkie 360 zapytań, wszystkie P (kilka minut)
    py test_knn_par.py --all 4               # tylko P = 4
    py test_knn_par.py --all 1 --beats 2     # P = 1, przykład w 2 kawałkach (wersja na Tang Nano 4K)
"""

import random
import time

import numpy as np
import pytest
from myhdl import block, always, instance, delay, StopSimulation

from knn_par import knn_par, signals, cycles_per_query_par
from knn_ref import load_album, pack, knn_argsort, knn_insertion

SEED = 2026
X_TR, X_TE, Y_TR, Y_TE = load_album()
PS = [1, 2, 4, 8]


# ---------------------------------------------------------------- adapter testu

def knn_rtl(X_train, y_train, queries, P=1, BEATS=1):
    """Uruchom układ na liście zapytań. Zwraca (odpowiedzi, takty na zapytanie)."""
    album = [pack(x) for x in X_train]
    labels = [int(l) for l in y_train]
    clk, rst, start, query, done, digit = signals()
    answers, cycles = [], []

    @block
    def tb():
        dut = knn_par(clk, rst, start, query, done, digit, album, labels, P=P, BEATS=BEATS)

        @always(delay(5))
        def clkgen():
            clk.next = not clk

        @instance
        def stim():
            rst.next = 1
            yield clk.negedge
            yield clk.negedge
            rst.next = 0
            for q in queries:
                query.next = pack(q)
                start.next = 1
                yield clk.negedge
                start.next = 0
                n = 1
                while not done:
                    yield clk.negedge
                    n += 1
                    assert n < 10 * cycles_per_query_par(len(album), P, BEATS) + 100, "brak done"
                answers.append(int(digit))
                cycles.append(n)
                yield clk.negedge
            raise StopSimulation

        return dut, clkgen, stim

    sim = tb()
    sim.run_sim(quiet=1)
    sim.quit_sim()
    assert len(answers) == len(queries), "pusty wynik nie może przejść"
    return answers, cycles


def model(impl):
    return lambda X, y, qs: [impl(X, y, q) for q in qs]


IMPLS = {"argsort": model(knn_argsort), "insertion": model(knn_insertion)}
for _p in PS:
    IMPLS[f"rtl_p{_p}"] = (lambda p: lambda X, y, qs: knn_rtl(X, y, qs, p)[0])(_p)
# wariant v1 z węższą pamięcią: przykład w 2 / 4 kawałkach (BEATS), także z bankami
BEAT_CASES = [(1, 2), (1, 4), (2, 2)]
for _p, _b in BEAT_CASES:
    IMPLS[f"rtl_p{_p}_b{_b}"] = (lambda p, b: lambda X, y, qs: knn_rtl(X, y, qs, p, b)[0])(_p, _b)


def small_album(n, seed=SEED):
    rng = random.Random(seed)
    idx = sorted(rng.sample(range(len(X_TR)), n))
    return X_TR[idx], Y_TR[idx]


# ---------------------------------------------------------------- przypadki (jak dla wariantu 0)

@pytest.mark.parametrize("impl", IMPLS)
def test_hand(impl):
    """4 przykłady, zapytanie najbliżej dwóch „7” (przy P = 8 część banków jest pusta)."""
    X = np.zeros((4, 64), dtype=int)
    X[0, 0] = 16
    X[1, :3] = 1
    X[2, :2] = 1
    X[3, 10] = 9
    y = np.array([1, 7, 7, 4])
    q = np.zeros(64, dtype=int)
    q[:3] = 1
    assert IMPLS[impl](X, y, [q]) == [7]


@pytest.mark.parametrize("impl", IMPLS)
def test_tie_distance_lower_index(impl):
    """Remis odległości: wygrywa niższy indeks, także gdy remisujące przykłady są w różnych bankach."""
    X = np.zeros((5, 64), dtype=int)
    X[:, 0] = [5, 1, 1, 1, 1]
    y = np.array([9, 3, 3, 8, 8])
    assert IMPLS[impl](X, y, [np.zeros(64, dtype=int)]) == [3]


@pytest.mark.parametrize("impl", IMPLS)
def test_tie_distance_across_banks(impl):
    """Remis między bankami: 8 przykładów o tej samej odległości, top-3 to indeksy 0, 1, 2."""
    X = np.zeros((8, 64), dtype=int)
    X[:, 5] = 2
    y = np.array([4, 4, 1, 1, 1, 1, 1, 1])     # indeksy 0, 1, 2 -> 4, 4, 1 -> wynik 4
    assert IMPLS[impl](X, y, [np.zeros(64, dtype=int)]) == [4]


@pytest.mark.parametrize("impl", IMPLS)
def test_tie_votes_lower_digit(impl):
    X = np.zeros((3, 64), dtype=int)
    X[:, 0] = [1, 2, 3]
    y = np.array([6, 2, 9])
    assert IMPLS[impl](X, y, [np.zeros(64, dtype=int)]) == [2]


@pytest.mark.parametrize("impl", IMPLS)
def test_edges(impl):
    """d = 0, same zera, same 16; album 41 przykładów (nie dzieli się przez P)."""
    X, y = small_album(41)
    qs = [X[7], np.zeros(64, dtype=int), np.full(64, 16)]
    assert IMPLS[impl](X, y, qs) == [knn_argsort(X, y, q) for q in qs]


@pytest.mark.parametrize("impl", IMPLS)
def test_random_small_album(impl):
    """Album 61 przykładów, 20 losowych zapytań testowych."""
    X, y = small_album(61)
    rng = random.Random(SEED + 1)
    qs = [X_TE[i] for i in rng.sample(range(len(X_TE)), 20)]
    assert IMPLS[impl](X, y, qs) == [knn_argsort(X, y, q) for q in qs]


def test_tie_queries_full_album():
    """Zapytania z remisem odległości na granicy 3./4. miejsca (pełny album), P = 4."""
    ties = []
    for t, q in enumerate(X_TE):
        d = np.sort(np.abs(X_TR - q).sum(axis=1))
        if d[2] == d[3]:
            ties.append(t)
        if len(ties) == 5:
            break
    qs = [X_TE[t] for t in ties]
    got, _ = knn_rtl(X_TR, Y_TR, qs, 4)
    assert got == [knn_argsort(X_TR, Y_TR, q) for q in qs]


@pytest.mark.parametrize("p,beats", [(p, 1) for p in PS] + BEAT_CASES)
@pytest.mark.parametrize("n", [25, 61])
def test_cycles(p, beats, n):
    """Takty na zapytanie = ceil(N / P) * BEATS + 6 + log2(P) (+1 dla BEATS > 1)."""
    X, y = small_album(n)
    _, cycles = knn_rtl(X, y, [X_TE[0], X_TE[1]], p, beats)
    assert cycles == [cycles_per_query_par(n, p, beats)] * 2


# ---------------------------------------------------------------- pełny album

if __name__ == "__main__":
    import sys
    beats = 1
    if "--beats" in sys.argv:
        i = sys.argv.index("--beats")
        beats = int(sys.argv[i + 1])
        del sys.argv[i:i + 2]
    args = [a for a in sys.argv[1:] if a != "--all"]
    ps = [int(a) for a in args] or PS
    n_q = len(X_TE) if "--all" in sys.argv else 20
    qs = X_TE[:n_q]
    ref = [knn_argsort(X_TR, Y_TR, q) for q in qs]
    for p in ps:
        t = time.time()
        got, cycles = knn_rtl(X_TR, Y_TR, qs, p, beats)
        t = time.time() - t
        acc = np.mean(np.array(got) == Y_TE[:n_q])
        print(f"P = {p}, BEATS = {beats}: {n_q} zapytań, zgodność bit w bit: {got == ref}, "
              f"takty {cycles[0]} (rachunek {cycles_per_query_par(len(X_TR), p, beats)}), "
              f"dokładność {acc:.2%}, czas symulacji {t:.0f} s")
