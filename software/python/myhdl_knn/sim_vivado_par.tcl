# Symulacja wariantu v1/v2 (knn_p<P>.v) w Vivado (xsim) z testbenchem tb_knn_par.v.
#
# W konsoli Tcl Vivado (projekt otwarty, np. z create_project.tcl):
#   set P 4
#   source {C:/Users/DELL/Documents/AGH/VII semestr/ESL/somsiady/software/python/myhdl_knn/sim_vivado_par.tcl}
#
# Wcześniej w tym folderze:  py knn_par.py   i   py gen_tb_data.py
# Wynik: w konsoli linia "WYNIK: OK ..." albo "WYNIK: BLAD ..." (domyślnie wszystkie 360 zapytań).

set here [file normalize [file dirname [info script]]]
if {![info exists P]} { set P 1 }
set dut "knn_p$P"

if {[llength [get_files -quiet "$here/$dut.v"]] == 0} {
    add_files -norecurse [list "$here/$dut.v"]
}
foreach f {tb_knn_par.v queries.mem expected.mem} {
    if {[llength [get_files -quiet "$here/$f"]] == 0} {
        add_files -fileset sim_1 -norecurse [list "$here/$f"]
    }
}

set_property verilog_define [list "DUT=$dut"] [get_filesets sim_1]
set_property top tb_knn_par [get_filesets sim_1]
set_property top_lib xil_defaultlib [get_filesets sim_1]
set_property -name {xsim.simulate.runtime} -value {-all} -objects [get_filesets sim_1]
update_compile_order -fileset sim_1

launch_simulation
