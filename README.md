# kNN
## Cel projektu
Celem projektu było stworzenie klasyfikatora k najbliższych sąsiadów (kNN).

Układ ma pozwalać na wprowadzenie narysowanej przez użytkownika cyfry i ją rozpoznać za pomocą algorytmu klasyfikatora, który ostatecznie wybierze z k najbliższych sąsiadów najlepszego kandydata.

## Założenia i dostępne środki
Zdecydowano, że najpierw zostanie wykonany program w Pythonie testujący algorytm, a następnie zostanie przepisany na kod w Verilogu, który zostanie wgrany na układ FPGA.

Wybrany układ FPGA to Tang Nano 4K z własną płytką rozwojową (dołożono m.in. wyświetlacz, diody LED i przyciski).

Ograniczenia układu FPGA sprawiły, że zdecydowano, iż zapisywane cyfry będą macierzami o wymiarach 8x8, a intensywność każdego z pikseli opisana zostanie na 4 bitach.\
Dodatkowo, na tym układzie nie ma możliwości pełnej akceleracji algorytmu (w tym przetwarzania wielu wzorców naraz), ale obecna wersja przetwarzająca wiele pikseli naraz już znacząco (do 64x) przyspiesza działanie systemu.

## Struktura repozytorium
* **docs**: dokumentacja z wymaganiami projektu, materiałami z zajęć i prezentacjami odnośnie postępu projektu
* **software/python**: implementacja programowa w Pythonie i program na komputer; opis sprzętowy w MyHDL
* **software/fpga/vivado**: implementacja dla układu Artix-7 celem symulacji i analizy działania zaimplementowanego algorytmu.
* **software/fpga/gowin**: implementacja na docelowy układ Tang Nano 4K z własną płytką rozwojową.

Poniższy schemat przedstawia, jak poszczególne elementy prowadzą do finalnej implementacji na płytce:

```mermaid
flowchart TD
    A["Python – kNN<br/>Algorytm i model referencyjny"]
    B["MyHDL<br/>Opis architektury sprzętowej"]
    C["Verilog<br/>Wygenerowany opis sprzętu"]
    D["Vivado<br/>Symulacja, synteza i implementacja<br/>Analiza zasobów i czasu"]
    E["Gowin<br/>Integracja urządzeń peryferyjnych<br/>Generowanie bitstreamu"]
    F["Tang Nano 4K"]

    A --> B --> C
    C --> D
    C --> E --> F

    classDef base fill:#64748b,fill-opacity:0.15,stroke:#64748b,color:#888888
    classDef vivado fill:#3b82f6,fill-opacity:0.15,stroke:#3b82f6,color:#3b82f6
    classDef gowin fill:#16a34a,fill-opacity:0.15,stroke:#16a34a,color:#16a34a

    class A,B,C base
    class D vivado
    class E,F gowin
```

## Implementacja programowa

### Uruchomienie

Do uruchomienia implementacji programowej wymagany jest Python 3 wraz z bibliotekami NumPy, scikit-learn, Matplotlib oraz Tkinter.

Z poziomu głównego katalogu repozytorium należy wykonać:

```bash
cd software/python
python3 -m venv .venv
source .venv/bin/activate
pip install numpy scikit-learn matplotlib
```

W przypadku braku biblioteki Tkinter należy ją zainstalować zgodnie z wymaganiami systemu operacyjnego.

**Test podstawowej implementacji algorytmu:**

```bash
python kNN_test.py
```

Program wyświetli dokładność klasyfikacji, zgodność wyników z klasyfikatorem scikit-learn oraz wykres przedstawiający przykładowe obrazy ze zbioru danych.

**Uruchomienie samego interfejsu do rysowania cyfr:**

```bash
python -m cyfra8x8
```

**Uruchomienie interfejsu wraz z klasyfikatorem:**

```bash
python knn_cyfra.py
```

**Klasyfikacja cyfry zapisanej w pliku:**

```bash
python knn_cyfra.py --plik cyfra.csv
```

**Test dokładności klasyfikacji bez uruchamiania interfejsu graficznego:**

```bash
python knn_cyfra.py --test
```

### Zbiór danych

W projekcie wykorzystano zbiór danych `digits` dostępny w bibliotece scikit-learn. Zawiera on 1797 obrazów cyfr od 0 do 9 o rozdzielczości 8x8 pikseli. Intensywność każdego piksela opisana jest liczbą całkowitą z zakresu 0–16.

Zbiór podzielono na dwie części:\
* zbiór uczący – 1437 obrazów stanowiących wzorce,
* zbiór testowy – 360 obrazów służących do sprawdzenia poprawności klasyfikacji.

Algorytm kNN nie wymaga wcześniejszego trenowania modelu. Wystarczy zapamiętać obrazy ze zbioru uczącego wraz z odpowiadającymi im etykietami.

### Algorytm klasyfikatora

Podstawową implementację algorytmu zawarto w pliku `software/python/kNN_test.py`.

Do porównywania obrazów wykorzystano odległość Manhattan, czyli sumę wartości bezwzględnych różnic pomiędzy odpowiadającymi sobie pikselami dwóch obrazów:

$$
d(x,w_i)=\sum_{j=0}^{63}|x_j-w_{i,j}|
$$

gdzie:
* $x_j$ – wartość piksela obrazu wejściowego,
* $w_{i,j}$ – wartość piksela i-tego wzorca,
* $d$ – odległość pomiędzy obrazem wejściowym a wzorcem.

Na potrzeby projektu przyjęto k = 3. Po obliczeniu odległości od wszystkich wzorców wybierane są trzy najbliższe, a następnie na podstawie ich etykiet przeprowadzane jest głosowanie. W przypadku remisu wybierana jest cyfra o niższej wartości.

```mermaid
flowchart TD
    A["Obraz wejściowy"]
    F["Zbiór wzorców"]
    B["Obliczenie odległości od wzorców"]
    C["Wybór 3 najbliższych sąsiadów"]
    D["Głosowanie"]
    E["Rozpoznana cyfra"]

    A --> B
    F --> B
    B --> C --> D --> E
```

W implementacji programowej wyróżniono trzy główne funkcje:

| Funkcja | Zadanie |
| --- | --- |
| `kNN_distance()` | Obliczenie odległości od wszystkich wzorców |
| `kNN_find_neighbours()` | Wybór k najbliższych sąsiadów |
| `kNN_decide()` | Wyznaczenie wyniku klasyfikacji |

W celu sprawdzenia poprawności algorytmu wyniki klasyfikacji porównywane są z wynikami klasyfikatora `KNeighborsClassifier` z biblioteki scikit-learn, wykorzystującego tę samą metrykę odległości i liczbę sąsiadów.

### Interfejs użytkownika

W katalogu `software/python/cyfra8x8` znajduje się interfejs graficzny wykonany z wykorzystaniem biblioteki Tkinter, pozwalający użytkownikowi na narysowanie dowolnej cyfry za pomocą myszy.

Narysowany obraz przekształcany jest na macierz 8x8, w której wartości pikseli mieszczą się w zakresie 0–15. Macierz można również zapisać do pliku CSV lub MEM.

Program `knn_cyfra.py` pobiera macierz z interfejsu, przeskalowuje wartości pikseli do zakresu 0–16 i dokonuje klasyfikacji obrazu.

Ten sam interfejs wykorzystano później do komunikacji z układem FPGA.

```mermaid
flowchart TD
    A["Cyfra narysowana przez użytkownika"]
    B["cyfra8x8<br/>Konwersja na macierz 8x8"]
    C["knn_cyfra.py<br/>Klasyfikacja obrazu"]
    D["Rozpoznana cyfra"]
    E["Zbiór wzorców"]

    A --> B --> C --> D
    E --> C
```


## Implementacja sprzętowa

### Uruchomienie

Z poziomu głównego katalogu repozytorium należy wykonać:

```bash
cd software/python
source .venv/bin/activate
pip install myhdl pytest
cd myhdl_knn
```

Uruchomienie testów wszystkich wariantów implementacji sprzętowej:

```bash
python -m pytest test_knn_hw.py test_knn_par.py test_knn_narrow.py -v
```

Symulacja poszczególnych wariantów na pełnym zbiorze uczącym:

| Polecenie | Wariant |
| --- | --- |
| `python test_knn_hw.py` | Podstawowy |
| `python test_knn_par.py` | Równoległy |
| `python test_knn_narrow.py` | Ze zoptymalizowaną pamięcią |

Dodanie argumentu `--all` pozwala na przeprowadzenie klasyfikacji wszystkich 360 obrazów testowych.

Generowanie kodu Verilog:

```bash
python knn_hw.py
python knn_par.py
```

Wygenerowane zostaną pliki `knn.v`, `knn_p1.v`, `knn_p2.v`, `knn_p4.v` oraz `knn_p8.v`.

Generowanie danych do testbenchów oraz przebiegów czasowych:

```bash
python gen_tb_data.py
python wave_knn.py
```

Wygenerowane zostaną pliki `queries.mem`, `expected.mem`, `knn_wave.vcd` oraz `knn_wave.png`. Przebiegi w formacie VCD można wyświetlić np. w programie GTKWave.

### MyHDL

Do wykonania opisu sprzętowego klasyfikatora wykorzystano bibliotekę MyHDL, pozwalającą na opis układów cyfrowych w języku Python, ich symulację oraz automatyczną konwersję do języka Verilog.

Poszczególne warianty implementacji znajdują się w katalogu `software/python/myhdl_knn`.

### Wariant podstawowy (v0)

Wariant podstawowy, znajdujący się w pliku `knn_hw.py`, stanowi punkt odniesienia dla kolejnych optymalizacji.

Wzorce cyfr wraz z odpowiadającymi im etykietami przechowywane są w pamięci ROM. Układ pobiera kolejno każdy wzorzec i oblicza jego odległość od obrazu wejściowego, przetwarzając jeden piksel na takt zegara.

W przeciwieństwie do implementacji programowej nie ma potrzeby przechowywania i sortowania wszystkich obliczonych odległości. Układ przechowuje jedynie trzy najmniejsze dotychczas znalezione odległości wraz z etykietami odpowiadających im wzorców.

Po przetworzeniu wszystkich wzorców przeprowadzane jest głosowanie, a następnie wystawiany jest wynik klasyfikacji.

```mermaid
flowchart TD
    A["Pamięć ROM<br/>Wzorce i etykiety"]
    B["Obraz wejściowy"]
    C["Jednostka obliczająca odległość<br/>1 piksel na takt"]
    D["Rejestry 3 najlepszych wyników"]
    E["Głosowanie"]
    F["Rozpoznana cyfra"]

    A --> C
    B --> C
    C --> D --> E --> F
```

Liczba taktów potrzebnych do wykonania jednej klasyfikacji wynosi:

$$
T=N\cdot(64+3)+2
$$

gdzie N oznacza liczbę zapisanych wzorców. Dla pełnego zbioru uczącego (1437 wzorców) klasyfikacja zajmuje 96 281 taktów zegara.

Poniższy przebieg przedstawia działanie wariantu podstawowego dla czterech wzorców:

![Przebiegi czasowe wariantu podstawowego](software/python/myhdl_knn/knn_wave.png)

### Przetwarzanie równoległe pikseli (v1)

Pierwsza optymalizacja polega na równoległym obliczaniu różnic pomiędzy wszystkimi 64 pikselami obrazu wejściowego i aktualnie analizowanego wzorca.

Do sumowania obliczonych różnic wykorzystano drzewo sumatorów. Zastosowano również przetwarzanie potokowe, dzięki któremu możliwe jest pobieranie kolejnego wzorca przed zakończeniem obliczeń dla poprzedniego.

```mermaid
flowchart TD
    A["64 piksele obrazu wejściowego"]
    B["64 piksele wzorca"]
    C["64 równoległe jednostki<br/>obliczające różnice"]
    D["Drzewo sumatorów<br/>64 → 32 → 16 → 8 → 4 → 2 → 1"]
    E["Odległość od wzorca"]
    F["Rejestry 3 najlepszych wyników"]

    A --> C
    B --> C
    C --> D --> E --> F
```

Dzięki zastosowaniu tej architektury możliwe jest pobieranie jednego wzorca na takt zegara. Dla pełnego zbioru uczącego klasyfikacja zajmuje 1443 takty, czyli około 67 razy mniej niż w wariancie podstawowym.

### Przetwarzanie równoległe wzorców (v2)

Kolejna optymalizacja polega na powieleniu jednostki obliczającej odległość oraz podziale pamięci wzorców na niezależne banki.

Każda jednostka przetwarza własną część zbioru uczącego i przechowuje trzy najlepsze wyniki. Po zakończeniu obliczeń wyniki wszystkich jednostek są scalane i wybieranych jest trzech najbliższych sąsiadów z całego zbioru.

```mermaid
flowchart TD
    A["Obraz wejściowy"]

    M1["Bank pamięci 1"]
    M2["Bank pamięci 2"]
    MN["Bank pamięci P"]

    B1["Jednostka 1"]
    B2["Jednostka 2"]
    BN["Jednostka P"]

    C1["TOP 3"]
    C2["TOP 3"]
    CN["TOP 3"]

    D["Scalanie wyników"]
    E["Głosowanie"]
    F["Rozpoznana cyfra"]

    A --> B1
    A --> B2
    A --> BN

    M1 --> B1 --> C1
    M2 --> B2 --> C2
    MN --> BN --> CN

    C1 --> D
    C2 --> D
    CN --> D

    D --> E --> F
```

Warianty v1 i v2 znajdują się w pliku `knn_par.py`. Parametr P określa liczbę równoległych jednostek obliczających odległość.

Porównanie liczby taktów potrzebnych do przetworzenia 1437 wzorców:

| Wariant | Liczba jednostek | Takty na klasyfikację | Przyspieszenie względem v0 |
| --- | ---: | ---: | ---: |
| v0 | 1 | 96 281 | 1x |
| v1 | 1 | 1443 | 66,7x |
| v2 | 2 | 726 | 132,6x |
| v2 | 4 | 368 | 261,6x |
| v2 | 8 | 189 | 509,4x |

Przyspieszenie podano na podstawie liczby taktów zegara, bez uwzględnienia różnic w maksymalnej częstotliwości pracy poszczególnych wariantów.

### Optymalizacja pamięci

Ze względu na ograniczoną ilość pamięci dostępnej w układzie Tang Nano 4K wykonano dodatkowy wariant klasyfikatora, znajdujący się w pliku `knn_narrow.py`.

W wariancie podstawowym jeden wzorzec zajmuje 320 bitów (64 piksele po 5 bitów). Zdecydowano się na zmniejszenie szerokości pojedynczego piksela do 4 bitów poprzez przeskalowanie wartości z zakresu 0–16 do zakresu 0–15:

$$
x_{4bit}=\left\lfloor\frac{15x}{16}+\frac{1}{2}\right\rfloor
$$

Dodatkowo zmieniono organizację pamięci, dzieląc każdy wzorzec na 16 słów o szerokości 16 bitów.

| Parametr | Wariant podstawowy | Wariant zoptymalizowany |
| --- | ---: | ---: |
| Liczba bitów na piksel | 5 | 4 |
| Rozmiar wzorca | 320 bitów | 256 bitów |
| Szerokość słowa pamięci | 320 bitów | 16 bitów |
| Liczba słów na wzorzec | 1 | 16 |

Pozwoliło to na lepsze wykorzystanie bloków pamięci dostępnych w docelowym układzie FPGA.

### Weryfikacja poprawności działania

Do sprawdzenia implementacji sprzętowej wykorzystano symulacje w MyHDL. Wyniki poszczególnych wariantów porównywane są z wynikami modelu referencyjnego znajdującego się w pliku `knn_ref.py`.

Testy obejmują:
* klasyfikację obrazów ze zbioru testowego,
* rozstrzyganie remisów odległości i głosów,
* przypadki skrajne, np. obrazy zawierające same zera,
* sprawdzenie liczby taktów potrzebnych do zakończenia klasyfikacji,
* porównanie wyników różnych wariantów implementacji.

Dla wariantu z pikselami 4-bitowymi model referencyjny wykorzystuje dane poddane takiej samej kwantyzacji jak w implementacji sprzętowej.


## Vivado

### Uruchomienie

Do przeprowadzenia symulacji, syntezy i implementacji wykorzystano Vivado 2024.1. Wymagana jest instalacja pakietu obsługującego układy Artix-7.

Przed uruchomieniem Vivado należy wygenerować pliki Verilog oraz dane testowe zgodnie z instrukcją z poprzedniego rozdziału.

Z poziomu głównego katalogu repozytorium:

```bash
cd software/fpga/vivado
vivado -source create_project.tcl
```

Skrypt automatycznie utworzy projekt w katalogu `build/kNN`, dodając wymagane pliki źródłowe, testbench oraz dane testowe.

**Symulacja wariantu podstawowego:**

W konsoli Tcl programu Vivado:

```tcl
launch_simulation
```

**Symulacja wariantów równoległych:**

W konsoli Tcl należy określić liczbę jednostek obliczeniowych P oraz uruchomić skrypt `sim_vivado_par.tcl`:

```tcl
set P 4
source {/sciezka/do/somsiady/software/python/myhdl_knn/sim_vivado_par.tcl}
```

Parametr P może przyjmować wartości 1, 2, 4 oraz 8. Ścieżkę należy dostosować do lokalizacji repozytorium.

**Synteza i implementacja:**

Proces można przeprowadzić bez uruchamiania interfejsu graficznego Vivado. W katalogu `software/fpga/vivado` należy wykonać:

```bash
vivado -mode batch -source synth_ooc.tcl -tclargs knn
```

Ostatni argument określa wariant klasyfikatora: `knn`, `knn_p1`, `knn_p2`, `knn_p4` lub `knn_p8`.

W celu przeprowadzenia syntezy i implementacji wszystkich wariantów można wykonać:

```bash
for variant in knn knn_p1 knn_p2 knn_p4 knn_p8; do
    vivado -mode batch -source synth_ooc.tcl -tclargs "$variant"
done
```

Wygenerowane raporty znajdą się w katalogu `reports`, natomiast pliki kontrolne `.dcp` w katalogu `build`. Pliki te można otworzyć w Vivado poprzez File → Checkpoint → Open.

### Cel wykorzystania Vivado

Środowisko Vivado wykorzystano do sprawdzenia poprawności wygenerowanego kodu Verilog oraz porównania poszczególnych wariantów implementacji sprzętowej pod względem szybkości działania i wykorzystania zasobów FPGA.

Na potrzeby analizy wybrano układ Artix-7 (`xc7a100tcsg324-1`). Układ ten dysponuje większą ilością zasobów niż docelowy Tang Nano 4K, co umożliwia analizę również bardziej rozbudowanych wariantów klasyfikatora.

### Symulacja

Do symulacji wykorzystano testbenche napisane w języku Verilog:

* `tb_knn.v` – wariant podstawowy,
* `tb_knn_par.v` – warianty z przetwarzaniem równoległym.

Testbench pobiera obrazy wejściowe z pliku `queries.mem`, a oczekiwane wyniki klasyfikacji z pliku `expected.mem`. Oba pliki generowane są na podstawie modelu referencyjnego w Pythonie.

Po podaniu obrazu na wejście `query` generowany jest impuls `start`. Testbench oczekuje na wystawienie sygnału `done`, po czym odczytuje wynik klasyfikacji z wyjścia `digit` i porównuje go z oczekiwaną wartością.

```mermaid
flowchart TD
    A["Model referencyjny Python"]
    B["queries.mem<br/>Obrazy testowe"]
    C["expected.mem<br/>Oczekiwane wyniki"]
    D["Testbench"]
    E["Klasyfikator w Verilogu"]
    F["Porównanie wyników"]
    G["Wynik testu"]

    A --> B
    A --> C
    B --> D --> E
    E --> F
    C --> F
    F --> G
```

Dodatkowo zliczane są takty zegara pomiędzy rozpoczęciem a zakończeniem klasyfikacji.

Domyślnie testbench wariantu podstawowego sprawdza 20 obrazów, natomiast testbench wariantów równoległych sprawdza wszystkie 360 obrazów testowych. Liczbę obrazów można zmienić za pomocą parametru `NQ`.

W przypadku zgodności wszystkich wyników w konsoli wyświetlony zostanie komunikat `WYNIK: OK`.

Zgodność wyników z modelem referencyjnym pozwala sprawdzić, czy implementacja sprzętowa realizuje ten sam algorytm co implementacja programowa. Nie jest ona jednak równoznaczna ze stuprocentową dokładnością rozpoznawania cyfr.

### Synteza i implementacja

Syntezę oraz implementację przeprowadzono w trybie Out-of-Context (OOC), czyli bez przypisywania sygnałów wejściowych i wyjściowych do fizycznych pinów układu FPGA. Analizie podlega sam blok klasyfikatora.

W pliku `knn_ooc.xdc` określono częstotliwość zegara na 100 MHz:

```tcl
create_clock -period 10.000 -name clk [get_ports clk]
```

Skrypt `synth_ooc.tcl` przeprowadza kolejno syntezę, optymalizację, rozmieszczenie elementów oraz trasowanie połączeń w układzie FPGA.

```mermaid
flowchart TD
    A["Kod Verilog"]
    B["Synteza"]
    C["Optymalizacja"]
    D["Rozmieszczenie elementów<br/>Place"]
    E["Trasowanie połączeń<br/>Route"]
    F["Raport wykorzystania zasobów"]
    G["Raport analizy czasowej"]

    A --> B --> C --> D --> E
    E --> F
    E --> G
```

### Wyniki

Na podstawie raportów wygenerowanych przez Vivado porównano wykorzystanie tablic LUT, rejestrów i bloków pamięci BRAM oraz oszacowano maksymalną częstotliwość pracy poszczególnych wariantów.

| Wariant | LUT | Rejestry | BRAM (36 Kib) | WNS [ns] | Szacowane Fmax [MHz] |
| --- | ---: | ---: | ---: | ---: | ---: |
| v0 | 459 | 732 | 15,5 | 3,223 | 147,6 |
| v1 (P=1) | 1093 | 788 | 15,5 | 2,772 | 138,4 |
| v2 (P=2) | 2175 | 1320 | 16 | 1,976 | 124,6 |
| v2 (P=4) | 5342 | 2422 | 18 | 1,486 | 117,5 |
| v2 (P=8) | 8356 | 4607 | 32 | 1,315 | 115,1 |

Wartość WNS (Worst Negative Slack) określa najmniejszy zapas czasowy dla analizowanych ścieżek. Na jej podstawie oszacowano maksymalną częstotliwość pracy:

$$
f_{max}\approx\frac{1000}{T_{clk}-WNS}
$$

gdzie okres zegara oraz WNS wyrażone są w nanosekundach, a wynik w MHz.

Wszystkie warianty spełniają przyjęte wymaganie częstotliwości zegara 100 MHz.

Porównanie czasu pojedynczej klasyfikacji przy tej samej częstotliwości zegara:

| Wariant | Liczba taktów | Czas przy 100 MHz |
| --- | ---: | ---: |
| v0 | 96 281 | 962,81 µs |
| v1 (P=1) | 1443 | 14,43 µs |
| v2 (P=2) | 726 | 7,26 µs |
| v2 (P=4) | 368 | 3,68 µs |
| v2 (P=8) | 189 | 1,89 µs |

Zwiększanie stopnia równoległości pozwala znacząco skrócić czas klasyfikacji kosztem większego wykorzystania zasobów FPGA. Jednocześnie widoczne jest zmniejszenie maksymalnej częstotliwości pracy wynikające z coraz bardziej rozbudowanej struktury układu.

Szczegółowe raporty syntezy, implementacji i analizy czasowej znajdują się w katalogu [`software/fpga/vivado/reports`](software/fpga/vivado/reports).

## Gowin – Tang Nano 4K

### Uruchomienie

Do wygenerowania bitstreamu wymagane jest środowisko Gowin EDA oraz program openFPGALoader, służący do programowania układu FPGA.

Z poziomu głównego katalogu repozytorium należy wykonać:

```bash
cd software/python
source .venv/bin/activate
pip install myhdl pyserial pillow pytest
cd ../fpga/gowin
```

**Generowanie kodu Verilog dla wariantu z HDMI:**

```bash
python hdmi_hw.py v1
```

Wygenerowany zostanie plik `knn_hdmi_core_v1.v`, zawierający klasyfikator oraz obsługę urządzeń peryferyjnych.

**Synteza, implementacja i generowanie bitstreamu:**

```bash
gw_sh build_hdmi_v1_gowin.tcl
```

Skrypt automatycznie konfiguruje projekt dla układu GW1NSR-LV4CQN48PC6/I5, dodaje wymagane pliki i przeprowadza kompilację.

**Programowanie FPGA:**

```bash
openFPGALoader -b tangnano4k impl/hdmi_v1_gowin/impl/pnr/knn_hdmi_v1.fs
```

Bitstream zostanie wgrany do pamięci SRAM układu FPGA. Po odłączeniu zasilania konieczne będzie ponowne zaprogramowanie układu.

**Podłączenie komunikacji UART:**

Do komunikacji z komputerem wymagany jest konwerter USB-UART pracujący z poziomami logicznymi 3,3 V.

| Konwerter USB-UART | Tang Nano 4K |
| --- | --- |
| TX | RX – pin 44 |
| RX | TX – pin 46 |
| GND | GND |

Dostępne porty szeregowe można sprawdzić poleceniem:

```bash
python -m serial.tools.list_ports
```

**Uruchomienie aplikacji do rysowania i rozpoznawania cyfr (przykład dla portu /dev/ttyUSB0):**

```bash
python tn4k_uart.py /dev/ttyUSB0 --rysuj
```

**Uruchomienie testu na wszystkich 360 obrazach testowych:**

```bash
python tn4k_uart.py /dev/ttyUSB0
```

**Uruchomienie aplikacji bez podłączonego FPGA:**

```bash
python tn4k_uart.py demo --rysuj
```

W tym trybie klasyfikacja wykonywana jest wyłącznie programowo.

**Uruchomienie symulacji urządzeń peryferyjnych oraz generatora obrazu:**

```bash
python -m pytest test_tn4k.py test_hdmi.py -v
```

W powyższych poleceniach należy dostosować nazwę portu szeregowego do używanego konwertera.

### Ograniczenia sprzętowe

Docelową implementację wykonano na module Tang Nano 4K wyposażonym w układ FPGA GW1NSR-4C. Wykorzystano również własną płytkę rozwojową wyposażoną w wyświetlacz siedmiosegmentowy, diody LED oraz przyciski.

Układ FPGA posiada 180 Kib pamięci blokowej (BSRAM). Zapisanie pełnego zbioru uczącego, składającego się z 1437 wzorców z pikselami 5-bitowymi, wymagałoby około 449 Kib pamięci, nie uwzględniając etykiet.

Z tego względu ograniczono liczbę wzorców do 512 oraz szerokość pojedynczego piksela do 4 bitów.

| Parametr | Pełny model | Model na Tang Nano 4K |
| --- | ---: | ---: |
| Liczba wzorców | 1437 | 512 |
| Liczba bitów na piksel | 5 | 4 |
| Rozmiar pojedynczego wzorca | 320 bitów | 256 bitów |
| Pamięć zajmowana przez obrazy | 459 840 bitów | 131 072 bity |
| Dokładność modelu referencyjnego | 98,06% | 96,39% |

Zmniejszenie rozmiaru pamięci przeznaczonej na obrazy o około 71,5% spowodowało spadek dokładności modelu referencyjnego o 1,67 punktu procentowego.

### Optymalizacja klasyfikatora

Ze względu na ograniczoną ilość zasobów logicznych i pamięci nie zastosowano równoległego przetwarzania wielu wzorców, jak w przypadku wariantów v2 analizowanych w Vivado.

Wykonano natomiast kilka wersji różniących się liczbą pikseli przetwarzanych równolegle:

* wariant podstawowy – jeden piksel na takt,
* wariant v1 bez HDMI – 32 piksele równolegle,
* wariant v1 z HDMI – 16 pikseli równolegle.

Zmniejszenie liczby równolegle przetwarzanych pikseli w wersji z HDMI pozwala ograniczyć wykorzystanie zasobów logicznych i pozostawić miejsce na implementację generatora obrazu.

W docelowym wariancie każdy wzorzec podzielony jest na cztery części po 16 pikseli.

```mermaid
flowchart TD
    A["Wzorzec – 64 piksele"]
    B["Podział na 4 części<br/>po 16 pikseli"]
    C["16 równoległych jednostek<br/>obliczających różnice"]
    D["Drzewo sumatorów"]
    E["Sumowanie wyników częściowych"]
    F["Odległość od wzorca"]
    G["Rejestry 3 najlepszych wyników"]

    A --> B --> C --> D --> E --> F --> G
```

Dla wszystkich wariantów wykorzystano zegar o częstotliwości 27 MHz.

| Wariant | Piksele równolegle | Takty na klasyfikację | Czas klasyfikacji | Przyspieszenie |
| --- | ---: | ---: | ---: | ---: |
| v0 | 1 | 33 284 | 1232,7 µs | 1x |
| v1 bez HDMI | 32 | 1031 | 38,2 µs | 32,3x |
| v1 z HDMI | 16 | 2055 | 76,1 µs | 16,2x |

Podane czasy wynikają z liczby taktów zegara potrzebnych do wykonania klasyfikacji i nie uwzględniają czasu komunikacji z komputerem.

### Architektura układu

Implementacja przeznaczona na Tang Nano 4K rozszerza wcześniej opisany klasyfikator o obsługę urządzeń peryferyjnych.

Główne elementy układu opisano w następujących plikach:

| Plik | Przeznaczenie |
| --- | --- |
| `board_hw.py` | Implementacja nadajnika i odbiornika UART |
| `tn4k_hw.py` | Integracja klasyfikatora z urządzeniami peryferyjnymi |
| `hdmi_hw.py` | Generator obrazu, kodowanie TMDS i obsługa przycisków |
| `knn_hdmi_top.v` | Obsługa bloków sprzętowych FPGA potrzebnych do transmisji HDMI |
| `knn_hdmi_gowin.cst` | Przypisanie sygnałów do pinów FPGA |
| `build_hdmi_v1_gowin.tcl` | Skrypt syntezy i implementacji |

```mermaid
flowchart TD
    PC["Komputer"]
    UART["UART RX/TX"]
    BTN["Przyciski S1/S2"]
    ROM["Pamięć obrazów testowych"]
    ALBUM["Pamięć wzorców"]
    KNN["Klasyfikator kNN"]
    HDMI["Generator obrazu HDMI"]
    SEG["Wyświetlacz 7-segmentowy"]
    LED["Diody LED"]
    MON["Monitor"]

    PC <--> UART
    UART --> KNN
    BTN --> ROM --> KNN
    ALBUM --> KNN

    KNN --> UART
    KNN --> HDMI --> MON
    KNN --> SEG
    KNN --> LED
```

Cały proces klasyfikacji wykonywany jest bezpośrednio w układzie FPGA, bez udziału procesora.

### Komunikacja UART

Komunikacja z komputerem odbywa się za pomocą interfejsu UART o następujących parametrach:

* prędkość transmisji: 115200 bodów,
* 8 bitów danych,
* brak bitu parzystości,
* jeden bit stopu.

Do przesłania obrazu wykorzystano ramkę składającą się z 65 bajtów. Pierwszy bajt o wartości `0xFF` oznacza początek ramki, a kolejnych 64 bajtów zawiera wartości pikseli obrazu.

| Bajt | Zawartość |
| --- | --- |
| 0 | Znacznik początku ramki `0xFF` |
| 1–64 | Wartości kolejnych pikseli (0–16) |

Po odebraniu ramki układ przeskalowuje wartości pikseli do zakresu 0–15 i rozpoczyna klasyfikację.

Wynik przesyłany jest do komputera w postaci znaku ASCII reprezentującego rozpoznaną cyfrę, zakończonego znakami CR i LF.

```mermaid
sequenceDiagram
    participant PC as Komputer
    participant FPGA as FPGA

    PC->>FPGA: 0xFF + 64 bajty obrazu
    Note over FPGA: Kwantyzacja do 4 bitów
    Note over FPGA: Klasyfikacja kNN
    FPGA->>PC: Rozpoznana cyfra + CR + LF
```

### Obsługa HDMI

W celu umożliwienia obserwacji działania klasyfikatora bez konieczności podłączania komputera wykonano generator obrazu o rozdzielczości 640x480 pikseli i częstotliwości odświeżania 60 Hz.

Obraz generowany jest bezpośrednio w układzie FPGA, bez wykorzystania pełnego bufora ramki. Na podstawie aktualnej pozycji piksela określana jest jego barwa.

Na ekranie wyświetlany jest powiększony obraz wejściowy, numer obrazu testowego oraz rozpoznana cyfra.

Kolor wyświetlanej cyfry informuje o wyniku klasyfikacji:
* zielony – poprawnie rozpoznana cyfra ze zbioru testowego,
* czerwony – niepoprawnie rozpoznana cyfra,
* biały – wynik klasyfikacji obrazu przesłanego z komputera.

![Przykładowa ramka obrazu wygenerowana w symulacji](software/fpga/gowin/hdmi_frame.png)

Sygnały RGB kodowane są za pomocą TMDS. Do przesłania danych wykorzystano dedykowane bloki sprzętowe układu Gowin, opisane w pliku `knn_hdmi_top.v`.

```mermaid
flowchart TD
    A["Generator obrazu<br/>RGB i synchronizacja"]
    B["Kodowanie TMDS"]
    C["Serializatory OSER10"]
    D["Wyjścia różnicowe"]
    E["Monitor HDMI"]

    A --> B --> C --> D --> E
```

Zegar piksela o częstotliwości 25,2 MHz oraz zegar serializatorów o częstotliwości 126 MHz generowane są z zegara głównego 27 MHz za pomocą bloków PLLVR i CLKDIV.

### Przyciski, diody LED i wyświetlacz

W pamięci FPGA zapisano dodatkowo 32 obrazy ze zbioru testowego, ich prawdziwe etykiety oraz oczekiwane wyniki modelu referencyjnego.

Pozwala to na demonstrację działania klasyfikatora bez podłączania komputera.

Przyciski S1 i S2 znajdujące się na module Tang Nano 4K umożliwiają wybór kolejnego lub poprzedniego obrazu testowego. Po zmianie obrazu automatycznie rozpoczynana jest klasyfikacja.

Wyświetlacz siedmiosegmentowy przedstawia rozpoznaną cyfrę, natomiast diody LED pełnią funkcje diagnostyczne.

| Diody | Funkcja |
| --- | --- |
| D0–D3 | Rozpoznana cyfra w postaci binarnej |
| D4 | Trwa klasyfikacja |
| D5 | Sygnalizacja pracy zegara |
| D6 | Zgodność wyniku z prawdziwą etykietą |
| D7 | Zgodność wyniku z modelem referencyjnym |

W przypadku obrazu przesłanego przez UART diody D6 i D7 pozostają wygaszone, ponieważ układ nie otrzymuje informacji o oczekiwanym wyniku.

### Aplikacja komputerowa

Do komunikacji z układem FPGA wykonano program `tn4k_uart.py` oraz interfejs graficzny `tn4k_gui.py`.

Interfejs umożliwia narysowanie cyfry, przesłanie jej do FPGA oraz wyświetlenie otrzymanego wyniku. Jednocześnie wykonywana jest klasyfikacja programowa z wykorzystaniem identycznego zbioru 512 wzorców i takiej samej kwantyzacji pikseli.

Aplikacja wyświetla również trzech najbliższych sąsiadów wyznaczonych przez model programowy wraz z ich odległościami od obrazu wejściowego.

Pozwala to na bezpośrednie porównanie wyniku implementacji sprzętowej z wynikiem implementacji programowej.

### Weryfikacja poprawności działania

Poprawność działania fizycznego układu można sprawdzić poprzez automatyczne przesłanie wszystkich 360 obrazów testowych za pomocą UART.

Program `tn4k_uart.py` dla każdego obrazu porównuje wynik otrzymany z FPGA z wynikiem modelu referencyjnego wykorzystującego ten sam zbiór wzorców.

Niezależnie sprawdzana jest zgodność otrzymanych wyników z prawdziwymi etykietami obrazów, co pozwala wyznaczyć dokładność klasyfikacji.

```mermaid
flowchart TD
    A["360 obrazów testowych"]
    B["FPGA – Tang Nano 4K"]
    C["Model referencyjny Python<br/>512 wzorców, 4 bity"]
    D["Porównanie odpowiedzi"]
    E["Prawdziwe etykiety"]
    F["Zgodność implementacji"]
    G["Dokładność klasyfikacji"]

    A --> B
    A --> C
    B --> D
    C --> D
    D --> F
    B --> G
    E --> G
```

Program podaje liczbę odpowiedzi zgodnych z modelem referencyjnym, dokładność klasyfikacji oraz średni czas obsługi pojedynczego zapytania wraz z transmisją UART.

Oczekiwanym wynikiem jest zgodność wszystkich 360 odpowiedzi układu z modelem referencyjnym.

#### Wyniki testu na fizycznym układzie FPGA

Po skompilowaniu projektu i zaprogramowaniu układu FPGA przeprowadzono test wszystkich 360 obrazów ze zbioru testowego.

```bash
python tn4k_uart.py /dev/ttyUSB0
```

Otrzymano następujący wynik:

```text
360/360 odpowiedzi płytki zgodnych z modelem płytki bit w bit
dokładność płytki: 347/360 = 96.39%  (pełny model 1437 x 5 b: 98.06%)
czas: 12.30 ms na zapytanie razem z UART
WYNIK: OK
```

| Parametr | Wynik |
| --- | ---: |
| Liczba obrazów testowych | 360 |
| Zgodność z modelem referencyjnym | 100% |
| Liczba poprawnie rozpoznanych cyfr | 347 |
| Liczba błędnie rozpoznanych cyfr | 13 |
| Dokładność klasyfikacji FPGA | 96,39% |
| Dokładność pełnego modelu programowego | 98,06% |
| Średni czas obsługi zapytania wraz z UART | 12,30 ms |

Uzyskano pełną zgodność wyników implementacji sprzętowej z modelem referencyjnym wykorzystującym 512 wzorców i piksele 4-bitowe. Potwierdza to poprawność działania klasyfikatora zaimplementowanego na fizycznym układzie FPGA dla wszystkich obrazów ze zbioru testowego.

Różnica w dokładności względem pełnego modelu programowego wynosi jedynie 1,67 punktu procentowego, pomimo zmniejszenia ilości pamięci potrzebnej do przechowywania wzorców o 71,5%.

Zmierzony czas obsługi zapytania obejmuje zarówno klasyfikację, jak i komunikację UART oraz obsługę transmisji po stronie komputera. Nie należy go utożsamiać z czasem działania samego klasyfikatora.