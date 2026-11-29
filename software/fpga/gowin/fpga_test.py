"""Test płytki przez UART: te same zapytania co w symulacji, porównanie z modelem bit w bit.

    pip install pyserial
    py fpga_test.py COM5                 # wszystkie 360 zapytań testowych
    py fpga_test.py COM5 -n 20           # pierwsze 20
    py fpga_test.py COM5 --plik c.csv    # cyfra zapisana w cyfra8x8 (.csv / .mem, 0-15)

Numer portu COM: Menedżer urządzeń -> Porty (COM i LPT), po podłączeniu płytki.
"""

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import serial

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "python" / "myhdl_knn"))
from knn_ref import load_album, knn_argsort          # noqa: E402

SYNC = 0xFF
BAUD = 115_200


def classify_on_board(ser, pixels):
    """Wyślij ramkę (0xFF + 64 piksele), odbierz jeden znak '0'..'9'."""
    ser.reset_input_buffer()
    ser.write(bytes([SYNC] + [int(p) for p in pixels]))
    reply = ser.read(1)
    if len(reply) != 1:
        raise TimeoutError("płytka nie odpowiedziała (port, prędkość, wgrany bitstream?)")
    if not 0x30 <= reply[0] <= 0x39:
        raise ValueError(f"nieoczekiwana odpowiedź: {reply!r}")
    return reply[0] - 0x30


def read_pad_file(path):
    text = Path(path).read_text(encoding="ascii").split()
    if Path(path).suffix.lower() == ".mem":
        values = [int(v, 16) for v in text]
    else:
        values = [int(v) for line in text for v in line.split(",")]
    assert len(values) == 64 and all(0 <= v <= 15 for v in values), "oczekiwano 64 wartości 0-15"
    return [(2 * v * 16 + 15) // 30 for v in values]          # 0-15 -> 0-16, jak w knn_cyfra.py


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("port", help="np. COM5 albo /dev/ttyUSB0")
    ap.add_argument("-n", type=int, default=None, help="ile zapytań testowych (domyślnie wszystkie)")
    ap.add_argument("--plik", help="klasyfikuj cyfrę z pliku cyfra8x8")
    args = ap.parse_args()

    X_tr, X_te, y_tr, y_te = load_album()
    with serial.Serial(args.port, BAUD, timeout=1) as ser:
        time.sleep(0.1)
        if args.plik:
            x = read_pad_file(args.plik)
            print(f"płytka: {classify_on_board(ser, x)}, model: {knn_argsort(X_tr, y_tr, np.array(x))}")
            return

        n = len(X_te) if args.n is None else args.n
        errors, hits = 0, 0
        t = time.time()
        for i in range(n):
            board = classify_on_board(ser, X_te[i])
            model = knn_argsort(X_tr, y_tr, X_te[i])
            hits += board == y_te[i]
            if board != model:
                errors += 1
                print(f"zapytanie {i}: płytka {board}, model {model}  <-- RÓŻNICA")
        t = time.time() - t
    print(f"{n - errors}/{n} odpowiedzi płytki zgodnych z modelem bit w bit, "
          f"dokładność {hits / n:.4f}, {1000 * t / n:.1f} ms na zapytanie (z UART)")
    print("WYNIK:", "OK" if errors == 0 else "BLAD")


if __name__ == "__main__":
    main()
