# Odtwarza projekt Vivado (do symulacji w GUI) w katalogu build/ - projekt nie jest w gicie.
#
#   konsola Tcl Vivado:  source {.../software/fpga/vivado/create_project.tcl}
#   albo:                vivado -source create_project.tcl
#
# Potem: launch_simulation (top tb_knn, wynik "WYNIK: OK ..." w konsoli).

set here [file normalize [file dirname [info script]]]
set py   [file normalize "$here/../../python/myhdl_knn"]

create_project kNN "$here/build/kNN" -part xc7a100tcsg324-1 -force
add_files -norecurse [list "$py/knn.v"]
set_property top knn [get_filesets sources_1]
add_files -fileset sim_1 -norecurse [list "$py/tb_knn.v" "$py/queries.mem" "$py/expected.mem"]
set_property top tb_knn [get_filesets sim_1]
set_property top_lib xil_defaultlib [get_filesets sim_1]
set_property -name {xsim.simulate.runtime} -value {-all} -objects [get_filesets sim_1]
set_property -name {STEPS.SYNTH_DESIGN.ARGS.MORE OPTIONS} -value {-mode out_of_context} -objects [get_runs synth_1]
add_files -fileset constrs_1 -norecurse [list "$here/knn_ooc.xdc"]
update_compile_order -fileset sources_1
update_compile_order -fileset sim_1
puts "Projekt w $here/build/kNN; symulacja: launch_simulation"
