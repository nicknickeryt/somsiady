# Ograniczenia dla syntezy out-of-context bloku knn (bez przypisania pinów):
# tylko zegar, 100 MHz. Zapas (WNS) w raporcie czasowym mówi, ile szybciej może chodzić.
create_clock -period 10.000 -name clk [get_ports clk]
