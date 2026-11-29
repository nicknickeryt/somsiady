# kNN w MyHDL: wariant 0

| Plik | Co jest w środku |
|---|---|
| `knn_ref.py` | model referencyjny (`knn_argsort`), model „jak sprzęt” (`knn_insertion`), `pack()`/`unpack()`, dane |
| `knn_hw.py` | układ MyHDL `knn` (wariant 0) i konwersja do Verilogu |
| `test_knn_hw.py` | te same testy dla modelu i układu (implementacja jest parametrem testu) |
| `knn_narrow.py` | ten sam algorytm z wąską pamięcią (słowa 16 b, piksele 4-bitowe), wersja pod małe FPGA (Tang Nano 4K) |
| `test_knn_narrow.py` | testy `knn_narrow` (ręczny, remisy, brzegowe, losowe, takty) |
| `knn_par.py` | **warianty v1 i v2**: 64 piksele naraz (drzewo sumatorów, potok) i P banków pamięci ze scalaniem top-3 → `knn_p1.v` … `knn_p8.v` |
| `test_knn_par.py` | te same testy co dla wariantu 0, dla P = 1, 2, 4, 8 i BEATS = 2, 4 (69 testów) |
| `tb_knn_par.v`, `sim_vivado_par.tcl` | testbench Verilog wariantów v1/v2 (Icarus / xsim), domyślnie 360 zapytań |

Wymagania: `pip install myhdl pytest numpy scikit-learn`

```
py -m pytest test_knn_hw.py -v     # 17 testów, kilka sekund
py test_knn_hw.py                  # 5 zapytań na pełnym albumie + takty (ok. 10 s)
py test_knn_hw.py --all            # wszystkie 360 zapytań (ok. 10 min - 1,5 h, zależnie od komputera)
py -m pytest test_knn_narrow.py -v # wersja z wąską pamięcią
py knn_hw.py                       # zapisuje knn.v
py gen_tb_data.py                  # zapisuje queries.mem i expected.mem dla testbenchu
py -m pytest test_knn_par.py -v    # warianty v1/v2 (+ BEATS): 69 testów, ok. 6 min (z -n 8: 3 min)
py test_knn_par.py --all 4         # wszystkie 360 zapytań na pełnym albumie dla P = 4
py knn_par.py                      # zapisuje knn_p1.v, knn_p2.v, knn_p4.v, knn_p8.v
iverilog -g2005 -DDUT=knn_p4 -o sim tb_knn_par.v knn_p4.v && vvp sim
```

## Test wygenerowanego Verilogu

`tb_knn.v` podaje `knn.v` te same zapytania (`queries.mem`) i porównuje wynik bit w bit
z odpowiedziami modelu (`expected.mem`). Domyślnie sprawdza 20 zapytań (parametr `NQ`).

- Vivado: w konsoli Tcl `source {…/myhdl_knn/sim_vivado.tcl}`
- Icarus Verilog: `iverilog -g2005 -o sim tb_knn.v knn.v` i `vvp sim`

## Jak działa układ (wariant 0)

Automat stanów: `IDLE → FETCH → LOAD → CALC (64 takty) → INSERT → … → VOTE`.

- Album (1437 słów po 320 bitów) i etykiety są w ROM z odczytem synchronicznym.
- Przykład i zapytanie leżą w rejestrach przesuwnych. W każdym takcie `CALC` akumulator dodaje |różnicę| najmłodszych pikseli, a oba rejestry przesuwają się o piksel. Zapytanie się obraca, więc po 64 taktach wraca na miejsce.
- `INSERT`: wstawienie do listy 3 najlepszych tylko przy odległości **ściśle** mniejszej, więc przy remisie zostaje niższy indeks.
- `VOTE`: przy remisie głosów wygrywa niższa cyfra.
- **Takty na zapytanie:** N · (64 + 3) + 2 = **96 281** dla N = 1437.

## Wyniki (25.11)

- 17 testów pytest przechodzi: przypadek ręczny, remisy odległości i głosów, przypadki brzegowe (d = 0, same 0, same 16), 20 losowych zapytań na małym albumie, model „jak sprzęt” = argsort na wszystkich 360 zapytaniach, takty zgodne z rachunkiem.
- **Pełny album, wszystkie 360 zapytań** (27.11, `--all`, 5521 s): układ zgadza się z modelem bit w bit, 96 281 taktów na zapytanie, dokładność 98,06%.
- `tb_knn.v` na `knn.v` (Icarus Verilog 12): 20/20 zapytań zgodnych bit w bit, 96 281 taktów; test z celowo zmienioną oczekiwaną odpowiedzią zgłasza BŁĄD.
- Synteza `yosys synth_gowin` (GW1N, ROM z instrukcji `case` z MyHDL): album trafia do pamięci blokowej, **30 bloków BSRAM + 1 na etykiety**, ok. 720 przerzutników, ok. 760 LUT.

## Wersja z wąską pamięcią (`knn_narrow`)

Na Tang Nano 4K (10 bloków BSRAM) szeroka pamięć 320 b się nie mieści, a 320-bitowe słowa
źle układają się w blokach. `knn_narrow` trzyma przykład jako 16 słów po 16 b (4 piksele × 4 b)
i pobiera kolejne słowo z wyprzedzeniem, w trakcie liczenia bieżącego.

- Takty: N · 65 + 4, dla N = 512 to 33 284.
- Album 512 × 4 b (128 kb): 8 bloków BSRAM. Dokładność modelu z tym albumem: 96,39%.
- Testy: 5/5; 10 zapytań na albumie 512 zgodnych bit w bit.

## Warianty przyspieszone v1 i v2 (`knn_par.py`, 28.11)

Cykl ulepszania z L06: wariant 0 jest ograniczony liczbą taktów (1 piksel na takt, 67 taktów na
przykład), a nie zasobami. Wąskie gardło to liczenie odległości, więc najpierw równoległość
w obrębie przykładu (v1), potem podział pamięci i równoległość między przykładami (v2).

**v1 (P = 1): 64 piksele naraz.** 64 bloki `|a - b|` i drzewo sumatorów 64 → 32 → … → 1
(6 poziomów). Rejestry po `|a - b|`, po poziomie 3 (8 sum) i po poziomie 6, więc ścieżka
kombinacyjna to najwyżej 3 sumatory. Z ROM wychodzi 1 przykład na takt, w potoku są naraz
4 przykłady, a lista top-3 przyjmuje 1 odległość na takt. Etykieta i numer przykładu idą
równoległym potokiem sterowania.

**v2 (P = 2, 4, 8): podział pamięci na P banków.** Przykład `i` leży w banku `i % P` pod adresem
`i // P`. Każdy bank ma własny ROM, jednostkę odległości z v1 i listę top-3 z indeksem przykładu.
W banku przykłady idą rosnąco po indeksie, a wstawiamy przy odległości ściśle mniejszej, więc
lista banku jest posortowana po parze (odległość, indeks). Drzewo scalania (`merge3`, log2(P)
poziomów z rejestrem) porównuje tę parę leksykograficznie, więc wynik to dokładnie 3 pierwsze
elementy stabilnego `argsort`: reguła „przy remisie niższy indeks” zostaje zachowana także między bankami.

Takty na zapytanie (od `start` do `done`): **ceil(N / P) + 6 + log2(P)**.

| wariant | takty (N = 1437) | przyspieszenie | czas przy 100 MHz | LUT* | FF* | BRAM* |
|---|---|---|---|---|---|---|
| 0 (1 piksel / takt) | 96 281 | 1× | 963 µs | 907 | 730 | 15 × RAMB36 |
| v1, P = 1 | 1 443 | 67× | 14,4 µs | 1 421 | 783 | 15 × RAMB36 |
| v2, P = 2 | 726 | 133× | 7,3 µs | 2 861 | 1 284 | 30 × RAMB18 |
| v2, P = 4 | 368 | 262× | 3,7 µs | 6 244 | 2 317 | 16 × RAMB36 |
| v2, P = 8 | 189 | 509× | 1,9 µs | 14 719 | 4 818 | 42 × RAMB18 |

\* Szacunek z `yosys synth_xilinx -family xc7` (bez optymalizacji Vivado; dla wariantu 0 Vivado
dał 459 LUT / 732 FF, więc yosys zawyża LUT ok. 2×). Liczby z Vivado i fmax:
`software/fpga/vivado/run_variants.bat` → `reports/knn_p*_summary.txt`.

Wnioski:
- v1 daje 67× mniej taktów przy ok. 1,6× więcej LUT. Pamięć bez zmian: ten sam ROM 1437 × 320 b,
  czytany po 1 słowie na takt, więc BRAM jest w pełni wykorzystany (L04: mało obliczeń na dużo danych).
- v2: każde podwojenie P prawie połowi takty, ale podwaja jednostki odległości. Przy P = 8 stały
  narzut (potok + scalanie = 9 taktów) to już 5% czasu. Album dzieli się na mniejsze bloki
  pamięci bez dodatkowych bitów.
- Pełny album nie mieści się w Tang Nano 4K w żadnym wariancie (BRAM), a v2 z P = 8 nie zmieściłby się też w LUT.
- **Parametr `BEATS` (1, 2, 4):** przykład czytany w `BEATS` kawałkach po 64 / `BEATS` pikseli (węższe
  słowo pamięci, mniejsze drzewo, akumulator sum częściowych). Takty: ceil(N / P) · BEATS + 7 + log2(P).
  Na Tang Nano 4K działa `P = 1, BEATS = 2` (album 512 × 4 b, 1031 taktów, 7 bloków BSRAM),
  zob. `software/fpga/gowin_knn/README.md`. Testy: `rtl_p1_b2`, `rtl_p1_b4`, `rtl_p2_b2` w `test_knn_par.py`.

**Testy (28.11):**
- `test_knn_par.py`: **69/69** (z wariantami `BEATS` = 2 / 4) (model argsort, model „jak sprzęt” i układ dla P = 1, 2, 4, 8 tymi samymi
  testami: ręczny, remisy odległości (także między bankami), remis głosów, brzegowe, losowe na albumie
  niepodzielnym przez P, zapytania z remisem na pełnym albumie, takty zgodne z rachunkiem).
- **Pełny album, wszystkie 360 zapytań, symulacja MyHDL** (`py test_knn_par.py --all <P>`): zgodność bit w bit
  z modelem dla P = 1, 2, 4, 8, takty równe rachunkowi, dokładność 98,06% (ok. 9 min na wariant).
- `tb_knn_par.v` na wygenerowanym Verilogu (Icarus 12): **360/360 zapytań zgodnych bit w bit dla
  knn_p1, knn_p2, knn_p4 i knn_p8** (1443 / 726 / 368 / 189 taktów). Test z celowo zmienioną
  oczekiwaną odpowiedzią zgłasza BŁĄD.
