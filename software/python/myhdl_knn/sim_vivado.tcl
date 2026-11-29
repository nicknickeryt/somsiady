# Symulacja knn.v w Vivado (xsim) z testbenchem tb_knn.v - bez klikania.
#
# W konsoli Tcl Vivado (projekt otwarty):
#   source {C:/Users/DELL/Documents/AGH/VII semestr/ESL/somsiady/Software/Python/myhdl_knn/sim_vivado.tcl}
#
# Wcześniej w tym folderze:  py knn_hw.py   i   py gen_tb_data.py
# Wynik: w konsoli linia "WYNIK: OK ..." albo "WYNIK: BLAD ...".
# Liczba zapytań: parametr NQ w tb_knn.v (domyślnie 20, każde ok. 96 tys. taktów).

set here [file normalize [file dirname [info script]]]

# układ (jeśli jeszcze nie ma go w projekcie)
if {[llength [get_files -quiet "$here/knn.v"]] == 0} {
    add_files -norecurse [list "$here/knn.v"]
}

# testbench i pliki z danymi; .mem w zbiorze sim_1 Vivado kopiuje do katalogu symulacji,
# więc $readmemh("queries.mem") je znajdzie
foreach f {tb_knn.v queries.mem expected.mem} {
    if {[llength [get_files -quiet "$here/$f"]] == 0} {
        add_files -fileset sim_1 -norecurse [list "$here/$f"]
    }
}

set_property top tb_knn [get_filesets sim_1]
set_property top_lib xil_defaultlib [get_filesets sim_1]
set_property -name {xsim.simulate.runtime} -value {-all} -objects [get_filesets sim_1]
update_compile_order -fileset sim_1

launch_simulation
