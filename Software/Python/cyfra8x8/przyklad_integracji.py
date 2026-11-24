"""Kompletny przykład użycia biblioteki w osobnym programie."""

import argparse
from pathlib import Path

from cyfra8x8 import draw_digit, save_matrix


def main() -> None:
    parser = argparse.ArgumentParser(description="Pobierz odręczną cyfrę do programu.")
    parser.add_argument("--output", type=Path, help="Zapis zatwierdzonej cyfry do .csv lub .mem.")
    args = parser.parse_args()

    matrix = draw_digit(title="Wejście do klasyfikatora")
    if matrix is None:
        print("Anulowano rysowanie.")
        return

    features = [pixel for row in matrix for pixel in row]
    print(f"Próbka dla klasyfikatora ({len(features)} cech):")
    print(features)

    if args.output is not None:
        path = save_matrix(matrix, args.output)
        print(f"Zapisano {path}")


if __name__ == "__main__":
    main()
