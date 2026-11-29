"""Testy: model w Pythonie i układ MyHDL sprawdzane tymi samymi wektorami (L03).

Implementacja jest parametrem testu: knn_argsort (wzorzec), knn_insertion
(model „jak sprzęt”) i knn_rtl (symulacja układu MyHDL) dostają te same dane.

Symulacja MyHDL jest wolna (pełny album to ~96 tys. taktów na zapytanie),
dlatego zgodnie z L03: szeroko na modelu, celnie na układzie.

    py -m pytest test_knn_hw.py -v          # szybkie testy (małe albumy)
    py test_knn_hw.py                       # 5 zapytań na pełnym albumie, takty
    py test_knn_hw.py --all                 # wszystkie 360 zapytań (ok. 10 min)
"""

import random
import time

import numpy as np
import pytest
from myhdl import block, always, instance, delay, StopSimulation

from knn_hw import knn, signals, cycles_per_query
from knn_ref import load_album, pack, knn_argsort, knn_insertion

SEED = 2026
X_TR, X_TE, Y_TR, Y_TE = load_album()


# ---------------------------------------------------------------- adapter testu

def knn_rtl(X_train, y_train, queries):
    """Uruchom układ na liście zapytań. Zwraca (odpowiedzi, takty na zapytanie).

    Adapter: reset, potem dla każdego zapytania: query + impuls start, czekanie
    na done (bez zakładania opóźnienia), odczyt digit, licznik taktów.
    """
    album = [pack(x) for x in X_train]
    labels = [int(l) for l in y_train]
    clk, rst, start, query, done, digit = signals()
    answers, cycles = [], []

    @block
    def tb():
        dut = knn(clk, rst, start, query, done, digit, album, labels)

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
                    assert n < 10 * cycles_per_query(len(album)), "brak done"
                answers.append(int(digit))
                cycles.append(n)
                yield clk.negedge                     # takt przerwy między zapytaniami
            raise StopSimulation

        return dut, clkgen, stim

    sim = tb()
    sim.run_sim(quiet=1)
    sim.quit_sim()
    assert len(answers) == len(queries), "pusty wynik nie może przejść"
    return answers, cycles


def rtl_one_by_one(X_train, y_train, queries):
    return knn_rtl(X_train, y_train, queries)[0]


def model(impl):
    return lambda X, y, qs: [impl(X, y, q) for q in qs]


IMPLS = {
    "argsort": model(knn_argsort),
    "insertion": model(knn_insertion),
    "rtl": rtl_one_by_one,
}


# ---------------------------------------------------------------- przypadki testowe

def small_album(n, seed=SEED):
    rng = random.Random(seed)
    idx = sorted(rng.sample(range(len(X_TR)), n))
    return X_TR[idx], Y_TR[idx]


@pytest.mark.parametrize("impl", IMPLS)
def test_hand(impl):
    """Przypadek policzony ręcznie: 4 przykłady, zapytanie najbliżej dwóch „7”."""
    X = np.zeros((4, 64), dtype=int)
    X[0, 0] = 16
    X[1, :3] = 1
    X[2, :2] = 1
    X[3, 10] = 9
    y = np.array([1, 7, 7, 4])
    q = np.zeros(64, dtype=int)
    q[:3] = 1             # odległości: 16+3=19, 0, 1, 12 -> najbliższe: 7, 7, 4
    assert IMPLS[impl](X, y, [q]) == [7]


@pytest.mark.parametrize("impl", IMPLS)
def test_tie_distance_lower_index(impl):
    """Remis odległości: wygrywa przykład o niższym indeksie."""
    X = np.zeros((5, 64), dtype=int)
    X[:, 0] = [5, 1, 1, 1, 1]     # dla q = 0: odległości 5, 1, 1, 1, 1
    y = np.array([9, 3, 3, 8, 8])  # pierwsze trzy najbliższe (indeksy 1, 2, 3): 3, 3, 8
    assert IMPLS[impl](X, y, [np.zeros(64, dtype=int)]) == [3]


@pytest.mark.parametrize("impl", IMPLS)
def test_tie_votes_lower_digit(impl):
    """Trzy różne etykiety (po jednym głosie): wygrywa najniższa cyfra."""
    X = np.zeros((3, 64), dtype=int)
    X[:, 0] = [1, 2, 3]
    y = np.array([6, 2, 9])
    assert IMPLS[impl](X, y, [np.zeros(64, dtype=int)]) == [2]


@pytest.mark.parametrize("impl", IMPLS)
def test_edges(impl):
    """Brzegowe: zapytanie identyczne z przykładem (d = 0), same zera, same 16."""
    X, y = small_album(40)
    q_same = X[7]
    q_zero = np.zeros(64, dtype=int)
    q_max = np.full(64, 16)
    qs = [q_same, q_zero, q_max]
    assert IMPLS[impl](X, y, qs) == [knn_argsort(X, y, q) for q in qs]


@pytest.mark.parametrize("impl", IMPLS)
def test_random_small_album(impl):
    """Mały album (60 przykładów), 20 losowych zapytań testowych (ziarno w SEED)."""
    X, y = small_album(60)
    rng = random.Random(SEED + 1)
    qs = [X_TE[i] for i in rng.sample(range(len(X_TE)), 20)]
    assert IMPLS[impl](X, y, qs) == [knn_argsort(X, y, q) for q in qs]


def test_models_full_test_set():
    """Model „jak sprzęt” zgodny z argsort na wszystkich 360 zapytaniach, dokładność >= 97 %."""
    a = [knn_argsort(X_TR, Y_TR, q) for q in X_TE]
    b = [knn_insertion(X_TR, Y_TR, q) for q in X_TE]
    assert a == b
    assert np.mean(np.array(b) == Y_TE) >= 0.97


def test_cycles():
    """Takty na zapytanie zgodne z rachunkiem N * (64 + 3) + 2."""
    X, y = small_album(25)
    _, cycles = knn_rtl(X, y, [X_TE[0], X_TE[1]])
    assert cycles == [cycles_per_query(25)] * 2


# ---------------------------------------------------------------- pełny album (wolne)

if __name__ == "__main__":
    import sys
    n_q = len(X_TE) if "--all" in sys.argv else 5     # --all: 360 zapytań, ok. 10 min
    qs = X_TE[:n_q]
    t = time.time()
    got, cycles = knn_rtl(X_TR, Y_TR, qs)
    t = time.time() - t
    ref = [knn_argsort(X_TR, Y_TR, q) for q in qs]
    print(f"pełny album ({len(X_TR)} przykładów), {n_q} zapytań: układ {got}, model {ref}, "
          f"prawda {Y_TE[:n_q].tolist()}")
    print(f"zgodność bit w bit: {got == ref}; takty na zapytanie: {cycles[0]} "
          f"(rachunek {cycles_per_query(len(X_TR))}); czas symulacji {t:.0f} s")
