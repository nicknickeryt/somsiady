"""Komputer <-> Tang Nano 4K przez UART: zapytania z PC, odpowiedź płytki, porównanie z modelem.

Płytka z bitstreamem knn_tn4k.fs / knn_tn4k_v1.fs (z UART), przejściówka USB-UART 3,3 V:
    TX przejściówki -> pin 44,  RX przejściówki <- pin 46,  GND -> masa płytki.

    pip install pyserial
    py tn4k_uart.py COM5                  # 360 zapytań testowych: zgodność z modelem płytki, dokładność
    py tn4k_uart.py COM5 -n 20            # pierwsze 20
    py tn4k_uart.py COM5 --rysuj          # okno pokazu: rysunek, wynik FPGA obok wyniku Pythona
    py tn4k_uart.py demo --rysuj          # to samo okno bez płytki (tylko Python)
    py tn4k_uart.py COM5 --plik c.csv     # cyfra zapisana w cyfra8x8 (.csv / .mem, 0-15)
    py tn4k_uart.py COM5 --sluchaj        # tylko wypisuj wyniki wysyłane po wciśnięciu przycisków

Model płytki = ten sam kNN (L1, k = 3, remisy jak w układzie) na albumie płytki:
pierwsze 512 przykładów X_tr, piksele 4-bitowe (quantise4). Płytka ma się z nim zgadzać bit w bit.
Dla porównania wypisywany jest też wynik modelu na pełnym albumie (1437 przykładów, 5 bitów).

Numer portu COM: Menedżer urządzeń -> Porty (COM i LPT), po podłączeniu przejściówki.
"""

import argparse
import sys
import time
from pathlib import Path

import serial

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "python" / "myhdl_knn"))
sys.path.insert(0, str(ROOT / "python"))
from knn_ref import load_album, knn_argsort      # noqa: E402
from knn_narrow import quantise4                 # noqa: E402

SYNC = 0xFF
BAUD = 115_200
N_ALBUM = 512                                    # jak N_ALBUM w tn4k_hw.py


class BoardModel:
    """kNN dokładnie taki jak w układzie na płytce oraz pełny model z Pythona."""

    def __init__(self):
        self.X_tr, self.X_te, self.y_tr, self.y_te = load_album()
        self.X_board = [quantise4(x) for x in self.X_tr[:N_ALBUM]]
        self.y_board = self.y_tr[:N_ALBUM]

    def board(self, pixels):
        """Odpowiedź, jakiej oczekujemy od płytki (piksele 0-16)."""
        return knn_argsort(self.X_board, self.y_board, quantise4([min(int(v), 16) for v in pixels]))

    def neighbours(self, pixels, k=3):
        """k najbliższych wzorców albumu płytki: [(piksele 0-15, etykieta, odległość L1)].
        Kolejność jak w układzie: przy równej odległości niższy indeks wzorca."""
        import numpy as np
        if not hasattr(self, "_A"):
            self._A = np.array(self.X_board, dtype=np.int32)
        q = np.array(quantise4([min(int(v), 16) for v in pixels]), dtype=np.int32)
        d = np.abs(self._A - q).sum(axis=1)
        idx = np.argsort(d, kind="stable")[:k]
        return [(list(self.X_board[i]), int(self.y_board[i]), int(d[i])) for i in idx]

    def full(self, pixels):
        """Model z pełnym albumem 1437 x 5 b (odniesienie, nie musi się zgadzać z płytką)."""
        return knn_argsort(self.X_tr, self.y_tr, [int(v) for v in pixels])


def classify_on_board(ser, pixels, timeout=1.0):
    """Wyślij ramkę 0xFF + 64 piksele (0-16), odbierz linię '<cyfra>\\r\\n'."""
    ser.reset_input_buffer()                     # odrzuć linie z wcześniejszych wciśnięć przycisków
    ser.write(bytes([SYNC] + [min(int(p), 16) for p in pixels]))
    t_end = time.time() + timeout
    while time.time() < t_end:
        line = ser.readline().strip()
        if len(line) == 1 and 0x30 <= line[0] <= 0x39:
            return line[0] - 0x30
    raise TimeoutError("płytka nie odpowiedziała: sprawdź port, piny 44/46, masę i wgrany bitstream")


def pad_to_pixels(values):
    """cyfra8x8 daje 0-15, album 0-16: round(v * 16 / 15), jak w knn_cyfra.py."""
    return [(2 * v * 16 + 15) // 30 for v in values]


def read_pad_file(path):
    text = Path(path).read_text(encoding="ascii").split()
    if Path(path).suffix.lower() == ".mem":
        values = [int(v, 16) for v in text]
    else:
        values = [int(v) for line in text for v in line.split(",")]
    assert len(values) == 64 and all(0 <= v <= 15 for v in values), "oczekiwano 64 wartości 0-15"
    return pad_to_pixels(values)


def show(pixels):
    """Podgląd 8x8 w konsoli."""
    chars = " .:-=+*#%@"
    for r in range(8):
        print("   " + "".join(chars[min(9, pixels[8 * r + c] * 10 // 17)] * 2 for c in range(8)))


def run_tests(ser, m, n):
    n = min(n, len(m.X_te))
    errors = hits = hits_full = 0
    t = time.time()
    for i in range(n):
        x = m.X_te[i]
        got = classify_on_board(ser, x)
        want = m.board(x)
        hits += got == m.y_te[i]
        hits_full += m.full(x) == m.y_te[i]
        if got != want:
            errors += 1
            print(f"zapytanie {i}: płytka {got}, model płytki {want}  <-- RÓŻNICA")
    t = time.time() - t
    print(f"{n - errors}/{n} odpowiedzi płytki zgodnych z modelem płytki bit w bit")
    print(f"dokładność płytki: {hits}/{n} = {100 * hits / n:.2f}%  "
          f"(pełny model 1437 x 5 b: {100 * hits_full / n:.2f}%)")
    print(f"czas: {1000 * t / n:.2f} ms na zapytanie razem z UART")
    print("WYNIK:", "OK" if errors == 0 else "BLAD")
    return errors == 0


def run_draw(ser, m, port=None):
    """Okno pokazu (tn4k_gui.py): rysunek, wejście układu, 3 najbliższe wzorce,
    wynik płytki obok wyniku Pythona. ser = None: tryb demo bez płytki."""
    try:
        from tn4k_gui import run_gui
    except ImportError as error:
        sys.exit(f"Nie da się otworzyć okna (Tkinter / cyfra8x8): {error}")
    run_gui(m, ser, port, classify_on_board, pad_to_pixels)


def run_listen(ser):
    print("Wyniki z płytki (Ctrl+C kończy):")
    try:
        while True:
            line = ser.readline().strip()
            if line:
                print(time.strftime("%H:%M:%S"), line.decode(errors="replace"))
    except KeyboardInterrupt:
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("port", help="np. COM5 albo /dev/ttyUSB0; „demo” z --rysuj = okno bez płytki")
    ap.add_argument("-n", type=int, default=360, help="ile zapytań testowych (domyślnie 360)")
    ap.add_argument("--rysuj", action="store_true", help="rysuj cyfry myszką i wysyłaj na płytkę")
    ap.add_argument("--plik", help="klasyfikuj cyfrę z pliku cyfra8x8 (.csv / .mem)")
    ap.add_argument("--sluchaj", action="store_true", help="tylko odbieraj wyniki z przycisków")
    args = ap.parse_args()

    if args.port.lower() == "demo":
        if not args.rysuj:
            sys.exit("Port „demo” działa tylko z --rysuj (okno bez płytki).")
        run_draw(None, BoardModel())
        return

    with serial.Serial(args.port, BAUD, timeout=0.2) as ser:
        time.sleep(0.1)
        if args.sluchaj:
            run_listen(ser)
            return
        m = BoardModel()
        if args.rysuj:
            run_draw(ser, m, args.port)
        elif args.plik:
            x = read_pad_file(args.plik)
            show(x)
            print(f"płytka: {classify_on_board(ser, x)}, model płytki: {m.board(x)}, pełny model: {m.full(x)}")
        else:
            sys.exit(0 if run_tests(ser, m, args.n) else 1)


if __name__ == "__main__":
    main()
