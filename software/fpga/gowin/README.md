# kNN na płytce Gowin

Płytka: **FPGA TestBench 1.0 z Tang Nano 4K** (GW1NSR-LV4CQN48PC6/I5): 8 przełączników,
8 diod (aktywne 1), 4-cyfrowy wyświetlacz 7-seg ze wspólnym COM, zegar 27 MHz.

## Wersja na Tang Nano 4K (główna): przełączniki → kNN → 7-seg i diody

Tang Nano 4K nie ma USB-UART podłączonego do FPGA (BL702 na płytce służy tylko jako JTAG),
dlatego 32 zapytania testowe są zapisane w układzie i wybiera się je przełącznikami.

| Element | Funkcja |
|---|---|
| SW0–SW4 | numer zapytania 0–31 (obrazki `X_te[0..31]`); zmiana od razu uruchamia klasyfikację |
| SW6 / SW7 | odwracają polaryzację COM / segmentów: przełącz, aż wyświetlacz zaświeci poprawnie |
| 7-seg | rozpoznana cyfra (ta sama na wszystkich 4 pozycjach, wspólny COM); „–” w trakcie liczenia |
| D0–D3 | cyfra binarnie |
| D4 | układ liczy |
| D5 | miga ok. 1,6 Hz: zegar działa |
| D6 | wynik = prawdziwa etykieta obrazka (trafione) |
| D7 | wynik = odpowiedź modelu w Pythonie (zgodność bit w bit sprawdzana na płytce) |

**Pamięć.** GW1NSR-4C ma 180 kb pamięci blokowej (10 bloków), cały album (ok. 460 kb) się nie
zmieści. Na płytce działa blok `knn_narrow` (`software/python/myhdl_knn/knn_narrow.py`):
- wąska pamięć (słowa 16 b = 4 piksele),
- piksele 4-bitowe 0–15,
- pierwsze 512 przykładów albumu, 8 bloków BSRAM.

Dokładność modelu z tym albumem: **96,39%** (pełny album, 5 bitów: 98,06%). Takty: 512 · 65 + 4 = **33 284** na zapytanie, ok. 1,2 ms przy 27 MHz.

### Pliki

| Plik | Co jest w środku |
|---|---|
| `tn4k_hw.py` | moduł płytki `knn_tn4k` (MyHDL), parametr `CORE` (`narrow` / `v1`), konwersja → `knn_tn4k.v` / `knn_tn4k_v1.v` |
| `test_tn4k.py` | symulacja: przełączniki → 7-seg i diody, porównanie z modelem |
| `tb_knn_tn4k.v` | testbench Verilog (Icarus / Vivado), sprawdza diodę D7 |
| `knn_tn4k.cst` | piny z naklejek na płytce (zegar 45 z Tang Nano 4K) |
| `build_tn4k.bat` | bitstream bez Gowin EDA (yosys + nextpnr + gowin_pack z pip) |
| `knn_tn4k.fs` | gotowy bitstream (zbudowany 27.11 skryptem jak wyżej) |
| `knn_tn4k_v1.*`, `tb_knn_tn4k_v1.v`, `build_tn4k_v1.bat` | to samo z szybkim rdzeniem v1 (niżej) |

### Uruchomienie na płytce

**Najszybciej:** wgraj gotowy `knn_tn4k.fs`. Gowin Programmer → urządzenie GW1NSR-4C → *SRAM Program* → wybierz plik. Albo: `openFPGALoader -b tangnano4k knn_tn4k.fs`.

**Własny bitstream w Gowin EDA:**
1. Nowy projekt, układ **GW1NSR-LV4CQN48PC6/I5**.
2. Dodaj `knn_tn4k.v` i `knn_tn4k.cst`.
3. Run All.
4. Programmer.

Jeśli narzędzie zgłosi, że któryś pin jest „dual-purpose” (SSPI/MSPI/JTAG), włącz jego użycie jako zwykłego I/O: Project → Configuration → Dual-Purpose Pin.

**Bez Gowin EDA:** `pip install yowasp-yosys yowasp-nextpnr-himbaechel-gowin apycula`, potem `build_tn4k.bat`.

**Kolejność sprawdzania na płytce:**
1. **D5 miga** → zegar i piny działają.
2. **Diody D0–D3 pokazują cyfrę, D7 świeci** → kNN działa zgodnie z modelem.
3. **Wyświetlacz:** przełączaj SW6 i SW7, aż cyfra będzie czytelna, i zapisz tę polaryzację do raportu.

### Wyniki (27.11)

- `test_tn4k.py`: 2/2 testy (8 zapytań zgodnych z modelem; 7-seg, diody i przełączniki polaryzacji).
- `test_knn_narrow.py` (w `myhdl_knn`): 5/5 testów (przypadek ręczny, remisy, przypadki brzegowe, 15 losowych, takty). Album 512 × 4 b: 10/10 zapytań zgodnych bit w bit, 33 284 taktów.
- `tb_knn_tn4k.v` na `knn_tn4k.v` (Icarus Verilog): 3/3 zgodne z modelem.
- Place and route (nextpnr-himbaechel, GW1NSR-LV4CQN48PC6/I5, piny z `knn_tn4k.cst`): **BSRAM 8/10, LUT4 1265/4608 (27%), FF 426/3456 (12%), maks. zegar 140 MHz** (wymagane 27 MHz).

## Wersja szybka: rdzeń v1 na Tang Nano 4K (`knn_tn4k_v1`, 28.11)

Ta sama płytka, te same piny (`knn_tn4k.cst`), przełączniki, 7-seg i diody, ten sam album
(512 przykładów, piksele 4-bitowe), więc te same odpowiedzi. Inny rdzeń:
`knn_par` z `P = 1, BEATS = 2` (`software/python/myhdl_knn/knn_par.py`).

- Drzewo sumatorów liczy 32 piksele naraz. Przykład wchodzi w 2 taktach, a w potoku jest naraz kilka przykładów.
- **Takty: 512 · 2 + 7 = 1031** na zapytanie (wariant 0 na płytce: 33 284), czyli **32× szybciej**, ok. 38 µs przy 27 MHz.
- Dlaczego nie 64 piksele w jednym takcie: blok BSRAM w GW1NS-4 oddaje najwyżej 18 b na takt
  (nextpnr składa tryb 512 × 36 z dwóch bloków). Przykład po usunięciu stałych zer ma 218 b,
  więc pełny odczyt w 1 takcie potrzebuje 14 bloków z 10. Przy 2 kawałkach album to 1024 × ok. 110 b,
  czyli 7 bloków 1K × 18 b.
- Wariant v2 (P banków) się nie zmieści: każdy bank potrzebuje własnych 7 bloków.

| | `knn_tn4k` (wariant 0) | `knn_tn4k_v1` |
|---|---|---|
| takty na zapytanie | 33 284 | **1 031** |
| czas przy 27 MHz | 1,23 ms | **38 µs** |
| BSRAM (10) | 8 | **7** |
| LUT4 (4608) | 1265 (27%) | 2045 (44%) |
| ALU (3456) | 144 (4%) | 516 (14%) |
| FF (3456) | 426 (12%) | 717 (20%) |
| fmax (nextpnr, wymagane 27 MHz) | 140 MHz | 84,8 MHz |

Pliki: `knn_tn4k_v1.v` (`py tn4k_hw.py v1`), `tb_knn_tn4k_v1.v`, `build_tn4k_v1.bat`, `knn_tn4k_v1.fs`.

**Testy (28.11):**
- `test_tn4k.py`: **7/7**, każdy test dla rdzenia `narrow` i `v1`:
  - 8 zapytań zgodnych z modelem (7-seg, D0–D3, D6, D7);
  - przełączniki polaryzacji;
  - zmiana przełączników w trakcie liczenia;
  - rdzeń v1 na pełnym albumie płytki: 32/32 zapytania zgodne z modelem.
- `tb_knn_tn4k_v1.v` (Icarus): **32/32 zgodnych z modelem** (32 trafione).
- Place and route (yowasp-yosys 0.71 + nextpnr-himbaechel, GW1NSR-LV4CQN48PC6/I5, piny z `.cst`): liczby w tabeli wyżej.
- Bitstream `knn_tn4k_v1.fs` zbudowany `gowin_pack`, **jeszcze nie testowany na płytce**. Kolejność sprawdzania taka sama jak dla `knn_tn4k.fs`.

## Wersja z UART (`board_hw.py`, `knn_top.*`, `fpga_test.py`)

Pełny album i klasyfikacja dowolnej cyfry z komputera. Wymaga płytki z USB-UART do FPGA
albo zewnętrznego przejściówki USB-UART (3,3 V) na wolnych pinach. Album 1437 × 320 b
potrzebuje ok. 31 bloków BSRAM, więc **nie zmieści się w Tang Nano 4K**. Ta wersja zostaje
do porównań i na większy układ.

- Protokół: PC wysyła `0xFF` i 64 bajty pikseli, płytka odsyła `'0'`–`'9'`.
- Testy: `test_board.py` (4/4), `tb_knn_top.v` (3/3 przez UART).
