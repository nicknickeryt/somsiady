"""Testy knn_narrow (wąska pamięć, piksele 4-bitowe) - te same przypadki co dla knn_hw.

Model odniesienia: knn_argsort na danych skwantowanych do 0-15 (quantise4).

    py -m pytest test_knn_narrow.py -v
"""

import random

import numpy as np
import pytest
from myhdl import block, always, instance, delay, StopSimulation, Signal, ResetSignal, intbv

from knn_ref import load_album, knn_argsort
from knn_narrow import (knn_narrow, quantise4, pack_words, pack_query,
                        cycles_per_query_narrow, PIX)

SEED = 2026
X_TR, X_TE, Y_TR, Y_TE = load_album()
Q_TR = np.array([quantise4(x) for x in X_TR])
Q_TE = np.array([quantise4(x) for x in X_TE])


def knn_narrow_rtl(X, y, queries):
    """Adapter: query + impuls start, czekanie na done, odczyt digit, liczenie taktów."""
    words = [w for x in X for w in pack_words(x)]
    labels = [int(l) for l in y]
    clk = Signal(bool(0))
    rst = ResetSignal(0, active=1, isasync=False)
    start = Signal(bool(0))
    query = Signal(intbv(0)[PIX * 4:])
    done = Signal(bool(0))
    digit = Signal(intbv(0)[4:])
    answers, cycles = [], []

    @block
    def tb():
        dut = knn_narrow(clk, rst, start, query, done, digit, words, labels)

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
                query.next = pack_query(q)
                start.next = 1
                yield clk.negedge
                start.next = 0
                n = 1
                while not done:
                    yield clk.negedge
                    n += 1
                    assert n < 10 * cycles_per_query_narrow(len(labels)), "brak done"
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


def ref(X, y, qs):
    return [knn_argsort(X, y, q) for q in qs]


def small_album(n):
    rng = random.Random(SEED)
    idx = sorted(rng.sample(range(len(Q_TR)), n))
    return Q_TR[idx], Y_TR[idx]


def test_hand():
    X = np.zeros((4, 64), dtype=int)
    X[0, 0] = 15
    X[1, :3] = 1
    X[2, :2] = 1
    X[3, 10] = 9
    y = np.array([1, 7, 7, 4])
    q = np.zeros(64, dtype=int)
    q[:3] = 1
    assert knn_narrow_rtl(X, y, [q])[0] == [7]


def test_ties():
    X = np.zeros((5, 64), dtype=int)
    X[:, 63] = [5, 1, 1, 1, 1]                 # ostatni piksel: sprawdza też koniec słowa
    y = np.array([9, 3, 3, 8, 8])
    assert knn_narrow_rtl(X, y, [np.zeros(64, dtype=int)])[0] == [3]
    X = np.zeros((3, 64), dtype=int)
    X[:, 0] = [1, 2, 3]
    y = np.array([6, 2, 9])
    assert knn_narrow_rtl(X, y, [np.zeros(64, dtype=int)])[0] == [2]


def test_edges_and_random():
    X, y = small_album(50)
    rng = random.Random(SEED + 1)
    qs = [X[7], np.zeros(64, dtype=int), np.full(64, 15)] + \
         [Q_TE[i] for i in rng.sample(range(len(Q_TE)), 15)]
    assert knn_narrow_rtl(X, y, qs)[0] == ref(X, y, qs)


@pytest.mark.parametrize("n", [3, 25])
def test_cycles(n):
    X, y = small_album(n)
    _, cycles = knn_narrow_rtl(X, y, [Q_TE[0], Q_TE[1]])
    assert cycles == [cycles_per_query_narrow(n)] * 2


if __name__ == "__main__":
    import sys
    n_q = len(Q_TE) if "--all" in sys.argv else 10
    X, y = Q_TR[:512], Y_TR[:512]
    got, cyc = knn_narrow_rtl(X, y, Q_TE[:n_q])
    exp = ref(X, y, Q_TE[:n_q])
    print(f"album 512 x 4 b, {n_q} zapytań: zgodność bit w bit {got == exp}, "
          f"takty {cyc[0]} (rachunek {cycles_per_query_narrow(512)}), "
          f"trafione {sum(int(a == b) for a, b in zip(got, Y_TE[:n_q]))}/{n_q}")
