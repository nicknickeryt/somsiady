from sklearn.datasets import load_digits
from sklearn.model_selection import train_test_split
from sklearn.neighbors import KNeighborsClassifier
import matplotlib.pyplot as plt
import numpy as np

X_in, y_in = load_digits(return_X_y=True)          # 1797 obrazków po 64 liczby 0–16
X_in = X_in.astype(int)                            # liczby całkowite, jak w sprzęcie
X_tr, X_te, y_tr, y_te = train_test_split(X_in, y_in, test_size=0.2, random_state=2026)
# X_tr, y_tr - "album" (zapamiętane przykłady), X_te, y_te - zapytania, których model nie widział


def kNN_distance(X_train, x):
    """Odległość L1 (suma różnic pikseli) od zapytania x do każdego przykładu z X_train."""
    N = len(X_train)
    result = np.zeros(N, dtype=int)

    for i in range(N):
        for j in range(len(X_train[i])):
            result[i] += abs(int(x[j]) - int(X_train[i][j]))

    return result


def kNN_find_neighbours(X_train, x, k=5):
    """Indeksy k najbliższych przykładów; przy równej odległości wygrywa niższy indeks."""
    distances = kNN_distance(X_train, x)
    return np.argsort(distances, kind="stable")[:k]


def kNN_decide(X_train, y_train, x, k=3):
    """Głosowanie k najbliższych; przy remisie głosów wygrywa niższa cyfra."""
    y_neighbours = y_train[kNN_find_neighbours(X_train, x, k)]
    return int(np.bincount(y_neighbours, minlength=10).argmax())


# --- Jedno zapytanie na pokaz: obrazek ze zbioru testowego, album = zbiór uczący ---
x = X_te[0]
idx = kNN_find_neighbours(X_tr, x)
print("odległości do 3 najbliższych:", kNN_distance(X_tr, x)[idx])
print("etykiety 3 najbliższych:     ", y_tr[idx])
print("odpowiedź:", kNN_decide(X_tr, y_tr, x), " prawda:", y_te[0])

# --- Wszystkie zapytania testowe: własny model wobec scikit-learn ---
knn = KNeighborsClassifier(n_neighbors=3, metric="manhattan")  # manhattan = suma różnic
knn.fit(X_tr, y_tr)                          # "fit" = tylko zapamiętanie albumu
y_sk = knn.predict(X_te)

pred = np.array([kNN_decide(X_tr, y_tr, x) for x in X_te])    # ok. 10 s (pętle w Pythonie)
print("dokładność sklearn:  ", (y_sk == y_te).mean())
print("dokładność własna:   ", (pred == y_te).mean())
print("zgodność ze sklearn: ", (pred == y_sk).mean(),
      "- różnice przy remisach:", np.flatnonzero(pred != y_sk).tolist())


# Obrazki X[0]..X[20] z etykietami y[0]..y[20] na jednym wykresie (siatka 3 x 7)
N = 21
fig, axes = plt.subplots(3, 7, figsize=(12, 6))
for i, ax in enumerate(axes.flat):
    ax.imshow(X_in[i].reshape(8, 8), cmap="gray_r")   # ciemne = duża jasność piksela (16)
    ax.set_title(f"X[{i}]  y = {y_in[i]}")
    ax.axis("off")
fig.suptitle("Pierwsze 21 obrazków ze zbioru digits")
plt.tight_layout()
plt.show()
