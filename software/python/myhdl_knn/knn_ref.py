"""Model referencyjny kNN i dane dla układu MyHDL.

Ten sam algorytm co w knn_cyfra.py (L1, k = 3, ten sam podział danych),
plus pakowanie przykładu w jedno szerokie słowo dla pamięci układu.

Reguły remisów (układ musi je powtarzać bit w bit):
  - równa odległość: wygrywa przykład o niższym indeksie,
  - równa liczba głosów: wygrywa niższa cyfra.
"""

import numpy as np
from sklearn.datasets import load_digits
from sklearn.model_selection import train_test_split

K = 3
SEED = 2026
PIX = 64              # pikseli w obrazku 8x8
PIX_BITS = 5          # 0-16 potrzebuje 5 bitów


def load_album():
    """Album = zbiór uczący, zapytania = zbiór testowy (liczby całkowite 0-16)."""
    X, y = load_digits(return_X_y=True)
    X = X.astype(int)
    return train_test_split(X, y, test_size=0.2, random_state=SEED)


def pack(x, bits=PIX_BITS):
    """64 piksele -> jedna liczba; piksel j na bitach [bits*j + bits-1 : bits*j]."""
    word = 0
    for j, v in enumerate(x):
        assert 0 <= int(v) < 2 ** bits, "piksel poza zakresem formatu"
        word |= int(v) << (bits * j)
    return word


def unpack(word, bits=PIX_BITS):
    mask = 2 ** bits - 1
    return [(word >> (bits * j)) & mask for j in range(PIX)]


def distances(X_train, x):
    """Odległość L1 od zapytania x do każdego przykładu."""
    return np.abs(np.asarray(X_train, dtype=int) - np.asarray(x, dtype=int)).sum(axis=1)


def knn_argsort(X_train, y_train, x, k=K):
    """Wersja „książkowa”: sortowanie wszystkich odległości."""
    idx = np.argsort(distances(X_train, x), kind="stable")[:k]
    return int(np.bincount(np.asarray(y_train)[idx], minlength=10).argmax())


def knn_insertion(X_train, y_train, x, k=K):
    """Wersja „sprzętowa”: przykłady po kolei, lista k najlepszych przez wstawianie.

    Wstawiamy tylko przy odległości ŚCIŚLE mniejszej, więc przy remisie zostaje
    przykład wcześniejszy (niższy indeks) - tak samo jak stabilne argsort.
    """
    best_d = [None] * k
    best_y = [None] * k
    for i, d in enumerate(distances(X_train, x)):
        for p in range(k):
            if best_d[p] is None or d < best_d[p]:
                best_d[p + 1:] = best_d[p:-1]
                best_y[p + 1:] = best_y[p:-1]
                best_d[p], best_y[p] = int(d), int(y_train[i])
                break
    return vote(best_y)


def vote(labels):
    """Głosowanie k = 3 tak jak w układzie; remis głosów -> niższa cyfra."""
    l0, l1, l2 = labels
    if l1 == l2:
        return l1
    if l0 == l1 or l0 == l2:
        return l0
    return min(l0, l1, l2)
