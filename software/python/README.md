# kNN na FPGA: ustalenia (stan na 24.11.2026)

Projekt z przedmiotu *Projektowanie systemów cyfrowych przy pomocy języków wysokiego poziomu (ESL)*, AGH, sem. 7, 2026/27.
Zespół: 3 osoby.

## 1. Temat

**Nr 15 z listy tematów: Klasyfikator k najbliższych sąsiadów (kNN)**, kategoria: klasyczny ML.

Układ rozpoznaje cyfry 8×8: liczy odległość do wszystkich zapamiętanych przykładów, wybiera k najbliższych i robi głosowanie.

Z karty tematu:

| | |
|---|---|
| Dane | scikit-learn `digits`: 1797 obrazów 8×8, 10 klas; bez treningu, model to zapamiętany zbiór uczący |
| Wariant 0 | jedna jednostka odległości (L1), przykłady po kolei z BRAM, wstawianie do listy k najlepszych |
| Ulepszenia | P jednostek odległości równolegle; podział pamięci; mniej przykładów (prototypy z k-średnich) a dokładność; węższe piksele |
| Kryteria | takty na zapytanie, BRAM/LUT, dokładność wobec scikit-learn, pamięć a dokładność |
| Wykłady | L02 kryteria, L04 intensywność arytmetyczna, L05 podział pamięci, L06 kompresja |

## 2. Terminy

| Data | Co |
|---|---|
| **25.11** | prezentacja tematu i planu: kroki, osoby odpowiedzialne, rezultaty |
| co tydzień | 10–15 min na zajęciach: postępy, problemy, następne kroki |
| **02.12** (ewentualnie 09.12) | finalna prezentacja: wyniki, wnioski, wkład każdej osoby |
| przed prezentacją | kod na GitHubie oraz raport techniczny ok. 2–3 strony (format podadzą po 23.11) |

`ESL-project.pdf` podaje późniejsze terminy (9.12 / 12.12) i raport z 7 częściami. **Planujemy pod 02.12**, a na zajęciach 25.11 potwierdzamy, który termin obowiązuje.

Ocena według `ESL-project.pdf`:
- **3,0**: układ działa w symulacji, te same testy co dla modelu, wariant 0 zmierzony, dokumentacja, sekcja „Użycie narzędzi AI” w README.
- **+0,5 za każdy z czterech dodatków**: prezentacja, staranna dokumentacja, co najmniej 2 warianty, prototyp wirtualny.
- Działający pokaz na płytce daje od razu 5,0.

## 3. Decyzje techniczne

### Algorytm (obowiązuje wszystkich)
- **Podział danych:** `train_test_split(X, y, test_size=0.2, random_state=2026)` daje 1437 przykładów w albumie (`X_tr`) i 360 zapytań testowych (`X_te`).
- **k = 3, odległość L1** (suma |różnic| pikseli). Wszystko liczone na liczbach całkowitych.
- **Remisy:**
  - przy równej odległości wygrywa przykład o **niższym indeksie** (`np.argsort(..., kind="stable")`);
  - przy remisie głosów wygrywa **niższa cyfra** (`np.bincount(...).argmax()`).
- Układ ma się zgadzać **bit w bit z naszym modelem**, a nie ze scikit-learn. Scikit-learn służy tylko jako odniesienie dla dokładności.

### Liczby, które warto znać
- Piksele mają wartości 0–16, więc potrzeba 5 bitów bez znaku. Jeden przykład to 64 × 5 = 320 bitów.
- Maksymalna odległość L1 to 64 · 16 = 1024, więc akumulator ma 11 bitów.
- Album zajmuje 1437 × 320 b ≈ 460 kb, czyli ok. 13 bloków BRAM36. Zynq-7020 ma ich 140.
- Wariant 0 (jeden piksel na takt) potrzebuje ok. 1437 × 64 ≈ 92 tys. taktów na zapytanie, czyli ok. 0,9 ms przy 100 MHz.
- Na naszym podziale **43 z 360 zapytań ma remis odległości na granicy k** (miejsca 3 i 4), więc reguła remisów jest naprawdę ważna.

### Narzędzia
- **Opis sprzętu: MyHDL** (Python, droga A z L02). Nie piszemy w C i nie używamy Vitis HLS. Ten sam test w Pythonie sprawdza model i układ.
- **Vivado 2024.1 tylko z konsoli**: jeden skrypt Tcl, synteza out-of-context (port `query` ma 320 bitów, więcej niż nóżek układu), raport zasobów i czasu. Bez klikania w GUI.
  ```tcl
  # vivado -mode batch -source synth.tcl -tclargs knn
  set top [lindex $argv 0]
  read_verilog ${top}.v
  synth_design -top $top -part xc7z020clg400-1 -mode out_of_context
  create_clock -period 10 -name clk [get_ports clk]
  report_utilization    -file ../results/${top}_util.txt
  report_timing_summary -file ../results/${top}_timing.txt
  ```
- Płytka jest opcjonalna, tylko jeśli zostanie czas.

### Interfejs bloku MyHDL (do potwierdzenia przez osoby 1 i 2)
```python
@block
def knn(clk, rst, start, query, done, digit, ROM, LABELS, K=3):
    # query:  Signal(intbv()[320:]) - 64 piksele x 5 bitów, piksel j na bitach [5j+4 : 5j]
    # ROM:    krotka 1437 liczb 320-bitowych (album), LABELS: krotka etykiet 0-9
    # start=1 przez jeden takt -> układ liczy -> done=1, digit = cyfra 0-9
```

## 4. Stan prac (24.11)

| Plik (`software/python`) | Co jest | Wynik |
|---|---|---|
| `kNN_test.py` | model referencyjny: `kNN_distance`, `kNN_find_neighbours`, `kNN_decide`; porównanie ze scikit-learn; wykres X[0]–X[20] | dokładność **98,06%** (sklearn 98,33%), zgodność ze sklearn **359/360** |
| `cyfra8x8/` | biblioteka: rysowanie cyfry myszką w Tkinter, wyjście 8×8 w zakresie 0–15, zapis CSV/MEM | — |
| `knn_cyfra.py` | kNN dla cyfry narysowanej w `cyfra8x8` (okno, `--plik`, `--test`); skalowanie 0–15 → 0–16 wzorem `round(v·16/15)` | `--test`: 98,06% |

Ustalenia z dotychczasowej pracy:
- `X_tr` / `X_te` są wymieszane. `X_tr[i]` to nie to samo co `X[i]`, więc etykiety zawsze bierzemy z tej samej tablicy co obrazki (`y_tr[i]` dla `X_tr[i]`).
- Zbiór `digits` jest ułożony cyklicznie 0–9 tylko na początku (pierwsze 31 obrazków), dalej kolejność jest przemieszana.
- Jedyna różnica ze sklearn to zapytanie nr 127: remis odległości (103 i 103) na 3. miejscu. Sklearn bierze inny przykład niż nasza reguła.
- Zapytań testowych nie bierzemy z albumu, bo najbliższy byłby ten sam obrazek z odległością 0.
- Drobna rzecz do poprawy w `kNN_test.py`: `kNN_find_neighbours` ma domyślnie `k=5`, więc pokaz wypisuje 5 sąsiadów pod napisem „3 najbliższych”.
- Cyfry narysowane myszką rozpoznawane są gorzej niż zbiór testowy, bo album zawiera cyfry wyśrodkowane i wypełniające całe pole.

## 5. Podział obowiązków (3 osoby)

| | Osoba 1: model i dane | Osoba 2: układ MyHDL | Osoba 3: synteza, system, dokumentacja |
|---|---|---|---|
| **Imię** | … | … | … |
| Zadania | • `model/knn_ref.py` z `kNN_test.py`<br>• model z top-3 przez wstawianie, jak w sprzęcie<br>• `pack()` / `unpack()` i eksport ROM oraz etykiet<br>• wspólny test (implementacja jako parametr): przypadek ręczny, remisy, wszystkie 360 zapytań, piksele 0 i 16<br>• **ulepszenia danych:** prototypy z k-średnich (10/30/50 na klasę), węższe piksele (5 → 4 → 2 bity) | • blok `hw/knn.py`, wariant 0: liczniki `i` i `j`, akumulator 11 b, top-3 przez wstawianie, głosowanie, automat stanów<br>• adapter testu: `start`, czekanie na `done`, licznik taktów, reset między zapytaniami<br>• **v1:** 64 piksele naraz (drzewo sumatorów)<br>• **v2:** P przykładów naraz (P = 2, 4, 8 jako parametr) i scalanie top-3 | • **test ROM → BRAM** (najpierw!)<br>• `hw/synth.tcl`, synteza wszystkich wariantów<br>• repo: `model/ hw/ results/ docs/`, README z sekcją „Użycie narzędzi AI”, Makefile, tag `final`<br>• **prototyp wirtualny:** model kosztu jak FilterTLM (L07)<br>• tabela wariantów, wykresy, raport, slajdy |
| Rezultat | model, testy, dane dla układu, wykres pamięć–dokładność | układ zgodny bit w bit z modelem, takty dla każdego wariantu | LUT/BRAM/fclk, model kosztu, repo, raport |

Rezerwa: jeśli wariant 0 nie przechodzi testów do 28.11, osoba 3 pomaga osobie 2.

## 6. Harmonogram

| Dzień | Osoba 1 | Osoba 2 | Osoba 3 |
|---|---|---|---|
| **25.11** | prezentacja planu; potwierdzenie interfejsu i terminów | | |
| 25–26.11 | `pack`, eksport ROM, wspólny test | szkielet bloku: liczniki i odległość | **ROM → BRAM w Vivado**, `synth.tcl`, repo |
| 27–28.11 | top-3 przez wstawianie w modelu, start k-średnich | **wariant 0 przechodzi wszystkie testy** | model kosztu na liczbach z L07 |
| 29–30.11 | węższe piksele, dokładność | v1, v2 | synteza wariantów, kalibracja modelu kosztu, tabela |
| 1.12 | wykres pamięć–dokładność | poprawki | raport i slajdy; wszyscy czytają |
| **02.12** | finalna prezentacja: każdy mówi o swojej części | | |

**Punkty kontrolne:**
- **26.11:** wiadomo, czy ROM trafia do BRAM. Jeśli nie, zmieniamy zapis pamięci od razu.
- **28.11:** wariant 0 zgodny bit w bit z modelem. To warunek zaliczenia.

## 7. Do ustalenia na zajęciach 25.11
1. Finalna prezentacja 02.12 czy 09.12? Który format raportu obowiązuje?
2. Czy można opisać sprzęt w MyHDL? (`ESL-project.pdf` dopuszcza HLS, MyHDL albo HDL.)
3. Czy wystarczą zasoby z syntezy out-of-context w Vivado, bez płytki?
4. Kiedy dostaniemy repozytorium na GitHubie od prowadzącego?
