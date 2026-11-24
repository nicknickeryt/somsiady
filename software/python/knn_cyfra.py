"""kNN dla cyfry narysowanej myszką (biblioteka cyfra8x8).

Album (zapamiętane przykłady) to zbiór uczący scikit-learn digits, ten sam
podział co w kNN_test.py. Rysunek z cyfra8x8 ma zakres 0–15, album 0–16,
więc zapytanie przeskalowuje się wzorem z README biblioteki: round(v * 16 / 15).

Uruchomienie z katalogu software/python:
    py knn_cyfra.py                      # okno: rysujesz, wynik po puszczeniu myszy
    py knn_cyfra.py --plik cyfra.csv     # klasyfikacja zapisanej cyfry (.csv lub .mem)
    py knn_cyfra.py --test               # dokładność na zbiorze testowym, bez okna
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from sklearn.datasets import load_digits
from sklearn.model_selection import train_test_split


def import_cyfra8x8():
    """cyfra8x8: zainstalowana (pip install -e ./cyfra8x8) albo prosto z katalogu src.

    Import dopiero przy otwieraniu okna: --test i --plik działają bez Tkintera.
    Sam katalog software/python/cyfra8x8 Python też widzi jako „pakiet” (bez kodu),
    dlatego sprawdzamy, czy moduł ma DigitPad.
    """
    try:
        import cyfra8x8
        if hasattr(cyfra8x8, "DigitPad"):
            return cyfra8x8
    except ImportError:
        pass
    sys.modules.pop("cyfra8x8", None)
    sys.path.insert(0, str(Path(__file__).resolve().parent / "cyfra8x8" / "src"))
    import cyfra8x8
    return cyfra8x8

K = 3                 # liczba sąsiadów
SEED = 2026           # ten sam podział co w kNN_test.py
D_MAX_TEST = 158      # największa odległość do najbliższego sąsiada w zbiorze testowym;
                      # rysunek dalej od albumu niż to = „nie wygląda jak nic ze zbioru”
PAD_MAX = 15          # zakres wyjścia cyfra8x8
DIGITS_MAX = 16       # zakres scikit-learn digits


# ---------------------------------------------------------------- dane

def load_album():
    """Album = zbiór uczący, zapytania = zbiór testowy (liczby całkowite 0–16)."""
    X, y = load_digits(return_X_y=True)
    X = X.astype(int)
    return train_test_split(X, y, test_size=0.2, random_state=SEED)


def from_pad(matrix) -> np.ndarray:
    """Macierz 8×8 z cyfra8x8 (0–15) -> wektor 64 cech w zakresie albumu (0–16)."""
    flat = [value for row in matrix for value in row]        # indeks 8*wiersz + kolumna
    # round(v*16/15) na liczbach całkowitych (bez połówek do parzystej, jak w L03)
    return np.array([(2 * v * DIGITS_MAX + PAD_MAX) // (2 * PAD_MAX) for v in flat],
                    dtype=int)


def read_file(path: Path):
    """Wczytaj cyfrę zapisaną przez cyfra8x8: CSV (8×8, dziesiętnie) albo MEM (64× hex)."""
    text = path.read_text(encoding="ascii").split()
    if path.suffix.lower() == ".mem":
        values = [int(v, 16) for v in text]
    else:
        values = [int(v) for line in text for v in line.split(",")]
    if len(values) != 64 or not all(0 <= v <= PAD_MAX for v in values):
        raise ValueError(f"{path}: oczekiwano 64 wartości 0–15")
    return [values[8 * r: 8 * r + 8] for r in range(8)]


# ---------------------------------------------------------------- model kNN

def distances(X_train, x) -> np.ndarray:
    """Odległość L1 od zapytania x do każdego przykładu (pętle jak w sprzęcie)."""
    d = np.zeros(len(X_train), dtype=int)
    for i in range(len(X_train)):
        for j in range(64):
            d[i] += abs(int(x[j]) - int(X_train[i][j]))
    return d


def neighbours(X_train, x, k=K) -> np.ndarray:
    """Indeksy k najbliższych; przy równej odległości wygrywa niższy indeks."""
    return np.argsort(distances(X_train, x), kind="stable")[:k]


def classify(X_train, y_train, x, k=K):
    """Zwróć (cyfra, indeksy sąsiadów, ich odległości, głosy na cyfry 0–9)."""
    d = distances(X_train, x)
    idx = np.argsort(d, kind="stable")[:k]
    votes = np.bincount(y_train[idx], minlength=10)
    return int(votes.argmax()), idx, d[idx], votes          # remis głosów: niższa cyfra


def sklearn_model(X_train, y_train, k=K):
    """kNN z biblioteki scikit-learn z tymi samymi ustawieniami (L1, k) — do porównania."""
    from sklearn.neighbors import KNeighborsClassifier
    return KNeighborsClassifier(n_neighbors=k, metric="manhattan").fit(X_train, y_train)


def report(digit, dist, sk_digit) -> str:
    zgodnie = "zgodnie" if digit == sk_digit else "RÓŻNIE (remis odległości?)"
    text = f"sklearn: {sk_digit} — {zgodnie}\nnajbliższy: d = {dist[0]}"
    if dist[0] > D_MAX_TEST:
        text += f" > {D_MAX_TEST}\nrysunek niepodobny do albumu, wynik niepewny"
    return text


# ---------------------------------------------------------------- okno

def run_gui(X_tr, y_tr) -> None:
    sk = sklearn_model(X_tr, y_tr)
    import tkinter as tk
    from tkinter import ttk
    cyfra8x8 = import_cyfra8x8()

    root = tk.Tk()
    root.title("kNN — cyfra 8×8")
    root.resizable(False, False)

    panel = ttk.Frame(root, padding=12)
    panel.grid(row=0, column=1, sticky="n")
    answer = tk.StringVar(root, "—")
    info = tk.StringVar(root, "Narysuj cyfrę i puść przycisk myszy.")
    ttk.Label(panel, text="Rozpoznana cyfra").pack(anchor="w")
    ttk.Label(panel, textvariable=answer, font=("TkDefaultFont", 64, "bold")).pack(anchor="w")
    ttk.Label(panel, textvariable=info, justify="left").pack(anchor="w", pady=(4, 10))
    ttk.Label(panel, text=f"{K} najbliższych przykładów z albumu").pack(anchor="w")

    cell = 10                                     # miniatury sąsiadów: 8×8 pól po 10 px
    thumbs = []
    row = ttk.Frame(panel)
    row.pack(anchor="w", pady=(4, 0))
    for _ in range(K):
        box = ttk.Frame(row)
        box.pack(side="left", padx=(0, 8))
        canvas = tk.Canvas(box, width=8 * cell, height=8 * cell, background="white",
                           highlightthickness=1, highlightbackground="#bac7c3")
        canvas.pack()
        label = ttk.Label(box, text="")
        label.pack()
        thumbs.append((canvas, label))

    def draw_thumb(canvas, pixels) -> None:
        canvas.delete("all")
        for p, value in enumerate(pixels):
            shade = 255 - (255 * int(value)) // DIGITS_MAX
            r, c = divmod(p, 8)
            canvas.create_rectangle(c * cell, r * cell, (c + 1) * cell, (r + 1) * cell,
                                    fill=f"#{shade:02x}{shade:02x}{shade:02x}", outline="")

    def on_commit(matrix) -> None:
        x = from_pad(matrix)
        if not x.any():                           # pusty rysunek (np. po „Wyczyść”)
            answer.set("—")
            info.set("Narysuj cyfrę i puść przycisk myszy.")
            for canvas, label in thumbs:
                canvas.delete("all")
                label.configure(text="")
            return
        digit, idx, dist, votes = classify(X_tr, y_tr, x)
        answer.set(str(digit))
        info.set("głosy: " + ", ".join(f"{c}: {n}" for c, n in enumerate(votes) if n)
                 + "\n" + report(digit, dist, int(sk.predict([x])[0])))
        for (canvas, label), i, d in zip(thumbs, idx, dist):
            draw_thumb(canvas, X_tr[i])
            label.configure(text=f"y = {y_tr[i]}, d = {d}")

    pad = cyfra8x8.DigitPad(root, on_commit=on_commit)   # wynik po puszczeniu myszy
    pad.grid(row=0, column=0, sticky="n")
    root.mainloop()


# ---------------------------------------------------------------- uruchomienie

def main() -> None:
    parser = argparse.ArgumentParser(description="kNN dla cyfry narysowanej w cyfra8x8.")
    parser.add_argument("--plik", type=Path, help="klasyfikuj cyfrę z pliku .csv lub .mem")
    parser.add_argument("--test", action="store_true",
                        help="policz dokładność na zbiorze testowym (bez okna)")
    args = parser.parse_args()

    X_tr, X_te, y_tr, y_te = load_album()

    if args.test:
        pred = np.array([classify(X_tr, y_tr, x)[0] for x in X_te])
        y_sk = sklearn_model(X_tr, y_tr).predict(X_te)
        print(f"dokładność na {len(X_te)} zapytaniach testowych: nasz {(pred == y_te).mean():.4f}, "
              f"sklearn {(y_sk == y_te).mean():.4f}, zgodność {(pred == y_sk).mean():.4f}")
    elif args.plik is not None:
        x = from_pad(read_file(args.plik))
        digit, idx, dist, _ = classify(X_tr, y_tr, x)
        print(f"rozpoznana cyfra: {digit}")
        print(report(digit, dist, int(sklearn_model(X_tr, y_tr).predict([x])[0])))
        print(f"sąsiedzi (etykieta, odległość): {list(zip(y_tr[idx].tolist(), dist.tolist()))}")
    else:
        run_gui(X_tr, y_tr)


if __name__ == "__main__":
    main()
