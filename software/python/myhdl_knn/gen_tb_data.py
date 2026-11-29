"""Dane dla testbenchu Verilog (tb_knn.v): zapytania i oczekiwane odpowiedzi modelu.

    py gen_tb_data.py        # zapisuje queries.mem i expected.mem obok tego pliku

queries.mem  - 360 linii, każda to zapytanie spakowane jak w układzie (320 bitów, hex)
expected.mem - 360 linii, odpowiedź NASZEGO modelu (knn_argsort) na to zapytanie

Album w knn.v pochodzi z tego samego load_album(), więc odpowiedzi muszą się zgadzać
bit w bit. Po zmianie albumu (np. węższe piksele) trzeba wygenerować oba pliki
i knn.v od nowa.
"""

from pathlib import Path

from knn_ref import load_album, pack, knn_argsort, PIX, PIX_BITS

HERE = Path(__file__).resolve().parent


def main():
    X_tr, X_te, y_tr, _ = load_album()
    digits = (PIX * PIX_BITS + 3) // 4
    queries = [f"{pack(q):0{digits}X}" for q in X_te]
    expected = [f"{knn_argsort(X_tr, y_tr, q):X}" for q in X_te]
    (HERE / "queries.mem").write_text("\n".join(queries) + "\n", encoding="ascii")
    (HERE / "expected.mem").write_text("\n".join(expected) + "\n", encoding="ascii")
    print(f"zapisano {len(queries)} zapytań: queries.mem, expected.mem (w {HERE})")


if __name__ == "__main__":
    main()
