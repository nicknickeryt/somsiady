# Cyfra 8×8 — biblioteka Python

Rysujesz myszką w oknie Tkinter. Biblioteka dzieli rysunek na 64 pola i
zamienia pokrycie każdego pola na liczbę całkowitą od 0 do 15. Wynik
możesz przekazać do swojego programu albo zapisać jako CSV lub MEM.

## Uruchomienie

Wymagany jest Python 3.9 lub nowszy z Tkinter oraz dostępna sesja graficzna.
Przejdź z katalogu głównego repozytorium do `Software/Python`.
Wszystkie polecenia poniżej uruchamiaj z tego katalogu.

```bash
cd Software/Python
```

| System | Sprawdzenie Tkinter | Uruchomienie okna |
|---|---|---|
| Windows (PowerShell) | `py -m tkinter` | `py cyfra8x8/src/cyfra8x8.py` |
| macOS (Terminal) | `python3 -m tkinter` | `python3 cyfra8x8/src/cyfra8x8.py` |
| Linux (terminal graficzny) | `python3 -m tkinter` | `python3 cyfra8x8/src/cyfra8x8.py` |

- **Windows** — użyj instalatora [python.org](https://www.python.org/downloads/windows/) z obsługą Tcl/Tk.
  Jeśli używasz polecenia `python`, zastąp nim `py` w obu komendach.
- **macOS** — użyj Pythona z [python.org](https://www.python.org/downloads/macos/).
  Dla Pythona 3.14 z Homebrew doinstaluj [`brew install python-tk@3.14`](https://formulae.brew.sh/formula/python-tk%403.14)
  i użyj polecenia `python3.14`.
- **Ubuntu/Debian** — jeśli brakuje Tkintera, wykonaj
  `sudo apt install python3-tk` i uruchamiaj program interpreterem systemowym.

W oknie przytrzymaj lewy przycisk myszy, żeby rysować. Podgląd po prawej
odświeża się w trakcie rysowania. Przycisk **Zatwierdź cyfrę** zwraca
macierz. W trybie uruchomienia z terminala macierz pojawi się również w terminalu.
Zapis ręczny jest dostępny przez **Zapisz CSV lub MEM…**.

## Minimalna integracja z drugim programem

Zainstaluj bibliotekę w tym samym środowisku Pythona, w którym uruchamiasz
program korzystający z macierzy.

| System | Utworzenie i instalacja w środowisku wirtualnym |
|---|---|
| Windows | `py -m venv .venv`, potem `.\.venv\Scripts\python.exe -m pip install -e ./cyfra8x8` |
| macOS i Linux | `python3 -m venv .venv`, potem `.venv/bin/python -m pip install -e ./cyfra8x8` |

Jeśli projekt ma już środowisko wirtualne, wystarczy w nim wykonać
`python -m pip install -e ./cyfra8x8`. Możesz też skopiować
`cyfra8x8/src/cyfra8x8.py` obok programu i pominąć instalację.
Poniższy kod to kompletny program do uruchomienia.

```python
from cyfra8x8 import draw_digit, save_matrix


def main():
    matrix = draw_digit()
    if matrix is None:
        return

    features = [value for row in matrix for value in row]
    print(features)
    save_matrix(matrix, "moja_cyfra.csv")


if __name__ == "__main__":
    main()
```

Gotowy wariant znajdziesz w pliku `przyklad_integracji.py`. Opcja
`--output` zapisuje tylko zatwierdzony wynik.

```bash
.venv/bin/python cyfra8x8/przyklad_integracji.py --output moja_cyfra.mem
```

## API

| Element | Działanie |
|---|---|
| `draw_digit(parent=None, *, title="Cyfra 8×8", autosave=None)` | Otwiera okno i czeka na użytkownika. Zwraca macierz po zatwierdzeniu lub `None` po anulowaniu. Przekaż `parent`, jeśli program ma już okno Tkinter. |
| `DigitPad(master, *, on_change=None, on_commit=None, autosave=None)` | Widżet `ttk.Frame` do osadzenia przez `.pack()` lub `.grid()`. `on_change(matrix)` wykonuje się po zmianie wartości macierzy. `on_commit(matrix)` wykonuje się po puszczeniu myszy lub wyczyszczeniu. |
| `pad.get_matrix()` | Zwraca bieżącą macierz jako krotkę ośmiu krotek z liczbami całkowitymi. |
| `pad.clear()` | Czyści rysunek i zatwierdza macierz zer. |
| `pad.save(path)` | Zapisuje bieżącą macierz w formacie wynikającym z rozszerzenia. Zwraca `Path`. |
| `save_matrix(matrix, path)` | Zapisuje przekazaną macierz. Przyjmuje m.in. listy, krotki i tablice NumPy zawierające liczby całkowite. Nieprawidłowy rozmiar, zakres lub format zgłasza wyjątek. |

Wywołuj GUI z głównego wątku Pythona. Import modułu sam nie otwiera okna.

### Osadzenie w istniejącym oknie

```python
import tkinter as tk

from cyfra8x8 import DigitPad


def main():
    root = tk.Tk()
    root.title("Mój program")

    def odebrano_macierz(matrix):
        features = [value for row in matrix for value in row]
        print(features)

    pad = DigitPad(root, on_commit=odebrano_macierz)
    pad.pack()
    root.mainloop()


if __name__ == "__main__":
    main()
```

### Autozapis

```bash
python3 cyfra8x8/src/cyfra8x8.py --output cyfra_8x8.csv
```

W kodzie użyj `draw_digit(autosave="cyfra_8x8.csv")` lub podaj
`autosave=` do `DigitPad`. Ścieżka ma wskazywać plik w istniejącym
katalogu. Po puszczeniu myszy plik zawiera cały aktualny obraz. Wyczyszczenie
zapisuje zera. Anulowanie zamyka okno i pozostawia wcześniejsze autozapisy.

## Format danych

Wynik ma tę samą kolejność 64 cech co dane używane w `kNN_test.py`.
Jeśli model używa oryginalnego zakresu scikit-learn 0–16, przed porównaniem
możesz przeskalować każdą cechę wzorem `round(value * 16 / 15)`. Wyjście
biblioteki i eksportowane pliki mają zakres 0–15.

- `matrix[wiersz][kolumna]` ma indeksy od 0 do 7. `matrix[0][0]` to
  lewy górny róg. Przy spłaszczaniu indeks wynosi `8 * wiersz + kolumna`.
- 0 to puste pole, 15 to całkowicie zamalowane. Połowa pola daje 8.
- CSV zawiera 8 wierszy po 8 liczb dziesiętnych, z przecinkami, bez nagłówka.
- MEM zawiera 64 wiersze z wartościami szesnastkowymi `0`–`F`.
  Kolejność to wiersze od góry, w każdym wierszu od lewej.

## Testy

GitHub Actions uruchamia testy macierzy, zapisu i okna na Windowsie, macOS
i Ubuntu. Lokalnie w katalogu `Software/Python` uruchom
`.venv/bin/python -m unittest discover -s cyfra8x8/tests -v`. Na Windowsie
użyj `.\.venv\Scripts\python.exe` jako interpretera. Przed testem ustaw zmienną
`CYFRA8X8_TEST_GUI=1`, jeśli chcesz sprawdzić także okno w dostępnej sesji
graficznej.
