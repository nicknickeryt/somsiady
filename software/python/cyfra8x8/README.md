# Rysowanie cyfry 8×8

W katalogu `Software/Python` uruchom `python3 -m cyfra8x8` na macOS lub
Linuksie, albo `py -m cyfra8x8` w PowerShellu na Windowsie.

Potrzebny jest Python 3.9 lub nowszy z Tkinterem. Sprawdzisz go poleceniem
`python3 -m tkinter` (Windows: `py -m tkinter`). Dla Pythona 3.14 z Homebrew
Tkinter doinstalujesz przez `brew install python-tk@3.14`, a na Ubuntu lub
Debianie dla systemowego Pythona przez `sudo apt install python3-tk`.

Rysuj lewym przyciskiem myszy. Obok widać macierz 8×8, w której 0 oznacza
puste pole, a 15 w całości zamalowane. **Zapisz CSV lub MEM** zapisuje
bieżący rysunek. Opcja `--output cyfra.csv` zapisuje go po każdej kresce
oraz po wyczyszczeniu siatki.

## Użycie w innym skrypcie

Skrypt umieść w `Software/Python`, obok katalogu `cyfra8x8`.

```python
from cyfra8x8 import draw_digit, save_matrix


def main():
    matrix = draw_digit()
    if matrix is None:
        return  # Zamknięto okno bez zatwierdzenia.

    pixels = [value for row in matrix for value in row]
    print(pixels)
    save_matrix(matrix, "cyfra.csv")


if __name__ == "__main__":
    main()
```

CSV zawiera 8 wierszy po 8 liczb. MEM zawiera 64 wartości w zapisie
szesnastkowym (`0`–`F`), po jednej na linię. W obu przypadkach odczyt
zaczyna się w lewym górnym rogu i biegnie wierszami.
