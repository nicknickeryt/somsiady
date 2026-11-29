# Vivado: synteza i symulacja bloku kNN

Projekt Vivado **nie jest w repozytorium**. Odtwarzają go skrypty, a w gicie są tylko skrypty i raporty.

| Plik | Do czego |
|---|---|
| `synth_ooc.tcl` | synteza + implementacja out-of-context (bez pinów), raporty zasobów i czasu → `reports/` |
| `create_project.tcl` | odtwarza projekt w `build/kNN` (ignorowany przez gita) do symulacji w GUI |
| `knn_ooc.xdc` | tylko zegar 100 MHz |
| `reports/` | raporty do tabeli wariantów |
| `build/` | punkty kontrolne `.dcp` (nie w gicie), do otwarcia w GUI |

```
cd software/fpga/vivado
vivado -mode batch -source synth_ooc.tcl                    # blok knn (wariant 0)
vivado -mode batch -source synth_ooc.tcl -tclargs knn_tn4k  # wersja na Tang Nano 4K
vivado -mode batch -source synth_ooc.tcl -tclargs knn_p4    # wariant v2, P = 4 (także knn_p1, knn_p2, knn_p8)
run_variants.bat                                            # wszystkie warianty po kolei -> reports/*_summary.txt
```

Przed syntezą wariantów v1/v2: w `software/python/myhdl_knn` uruchomić `py knn_par.py` (zapisuje `knn_p*.v`).

Układ: **Artix-7 xc7a100tcsg324-1** (w tej instalacji Vivado nie ma Zynq). To ta sama rodzina 7-series, liczby zasobów są porównywalne.

## Wyniki (27.11)

**Synteza `knn` (wariant 0, pełny album 1437 × 5 b), `reports/knn_utilization_synth_xc7a100t.rpt`:**

| Zasób | Użyte | Dostępne |
|---|---|---|
| LUT | 463 | 63 400 (0,73%) |
| FF | 731 | 126 800 (0,58%) |
| BRAM | 15,5 kafla (15 × RAMB36 + 1 × RAMB18) | 135 (11,5%) |
| DSP | 0 | 240 |

- 0 błędów, 0 ostrzeżeń krytycznych.
- Album trafił do BRAM jako ROM **2048 × 268 b**, a nie 320 b. Vivado usunął 52 kolumny bitów stałych: piksele na brzegach obrazków `digits`, które w całym albumie są zawsze 0.
- IOB 328/210 (156%): ta synteza była „zwykła”, z portami na pinach, więc nie da się jej zaimplementować. Liczby LUT, FF i BRAM są poprawne, ale do raportu czasowego trzeba użyć `synth_ooc.tcl` (tryb out-of-context).

**Implementacja out-of-context `knn`** (`synth_ooc.tcl`, `reports/knn_*_impl.rpt`, `reports/knn_summary.txt`):

| | |
|---|---|
| LUT / FF / BRAM / DSP | 459 / 732 / 15,5 / 0 |
| Zapas czasowy (WNS) przy 100 MHz | **+3,223 ns**, 0 ścieżek niespełnionych, hold OK (WHS +0,118 ns) |
| **fmax** | **ok. 147,6 MHz** |
| Ścieżka krytyczna | rejestr numeru przykładu `i` → adres BRAM albumu: 6,13 ns, z czego 89% to połączenia (1 poziom logiki) |

Czas na zapytanie przy 147 MHz: 96 281 taktów → **ok. 0,65 ms**, czyli ok. 1530 zapytań/s.

**Symulacja xsim** `tb_knn` na `knn.v`, `reports/xsim_tb_knn.log`: **20/20 zapytań zgodnych bit w bit z modelem, 96 281 taktów na zapytanie**, czas CPU 34,6 s.

## Warianty v1/v2 (28.11, `run_variants.bat`, po poprawce Synth 8-6040)

Implementacja OOC, Artix-7 xc7a100t, pełny album 1437 × 5 b, zegar w ograniczeniach 100 MHz:

| | wariant 0 | v1, P = 1 | v2, P = 2 | v2, P = 4 | v2, P = 8 |
|---|---|---|---|---|---|
| takty na zapytanie | 96 281 | 1 443 | 726 | 368 | 189 |
| LUT | 459 | 1 093 | 2 175 | 5 342 | 8 356 |
| FF | 732 | 788 | 1 320 | 2 422 | 4 607 |
| BRAM (kafle) | 15,5 | 15,5 | 16 | 18 | 32 |
| WNS przy 100 MHz | +3,223 ns | +2,772 ns | +1,976 ns | +1,486 ns | +1,315 ns |
| fmax | 147,6 MHz | 138,4 MHz | 124,6 MHz | 117,5 MHz | 115,1 MHz |
| czas na zapytanie przy fmax | 652 µs | 10,4 µs | 5,8 µs | 3,1 µs | 1,6 µs |
| przyspieszenie (czas) | 1× | 63× | 112× | 208× | 397× |
| zapytania/s | 1 533 | 95 900 | 171 600 | 319 300 | 609 000 |

- Wszystkie warianty: 0 błędów, 0 ostrzeżeń krytycznych, czasy spełnione. Ostrzeżenia Synth 8-6040 już nie ma.
- Pozostałe ostrzeżenia są nieszkodliwe:
  - 8-6014: usunięte nieużywane rejestry, np. odległości i indeksy z ostatniego scalania;
  - 8-7080: synteza równoległa;
  - Timing 38-242 / Route 35-198: tryb out-of-context, porty bez pinów.
- **Rejestr adresu wciągnięty do BRAM.** Po usunięciu wartości początkowych ścieżka krytyczna v1 zaczyna się
  w samym bloku BRAM (`addr_reg_rep_0/CLKARDCLK`). fmax v1 wzrósł ze 123,0 do 138,4 MHz.
- **Ścieżki krytyczne:**
  - v1, v2 P = 2 i P = 8: wyjście BRAM → rejestr `|a - b|`, 7–8,6 ns, z czego ok. 80% to połączenia (3–4 poziomy LUT);
  - P = 4: stan automatu → zezwolenie zapisu 320-bitowego rejestru zapytania `q` (fan-out, 91% połączeń).
- **BRAM:** do P = 4 prawie bez zmian (album jest ten sam, tylko podzielony). Przy P = 8 banki mają po 180 słów,
  a bloki mają minimalną głębokość, więc część BRAM się marnuje: 32 kafle zamiast ok. 16.
- **Pierwszy przebieg (przed poprawką)**, w kopiach `reports/*_vivado_*.backup.log`:
  - `initial_values=True` dawało `reg [10:0] addr = 0;`, co blokowało wciągnięcie rejestru adresu do BRAM (8-6040);
  - przy P = 4 album trafił wtedy do LUT: 12 411 LUT, 2 412 F7, 2 kafle BRAM.
