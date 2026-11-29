# Synteza i implementacja bloku knn w Vivado bez projektu (tryb wsadowy, bez GUI).
#
#   cd software/fpga/vivado
#   vivado -mode batch -source synth_ooc.tcl
#   vivado -mode batch -source synth_ooc.tcl -tclargs knn_tn4k   (inny top, plik z gowin_knn)
#   vivado -mode batch -source synth_ooc.tcl -tclargs knn_p4     (wariant v1/v2: knn_p1, knn_p2, knn_p4, knn_p8)
#   run_variants.bat                                              (wszystkie warianty po kolei)
#
# Tryb out-of-context: porty bloku nie są przypisywane do pinów (port query ma 320 bitów,
# więcej niż nóżek układu). Wyniki w reports/: zasoby, czas (WNS -> fclk), log.
# Punkty kontrolne (.dcp) w build/ - otwiera się je w GUI: File > Checkpoint > Open.
# Układ: Artix-7 xc7a100t (Zynq nie jest zainstalowany w tej instalacji Vivado).

set here [file normalize [file dirname [info script]]]
set top  [expr {[llength $argv] > 0 ? [lindex $argv 0] : "knn"}]
set part xc7a100tcsg324-1

switch -- $top {
    knn       { set src "$here/../../python/myhdl_knn/knn.v" }
    knn_tn4k  { set src "$here/../gowin_knn/knn_tn4k.v" }
    knn_top   { set src "$here/../gowin_knn/knn_top.v" }
    knn_p1 - knn_p2 - knn_p4 - knn_p8 { set src "$here/../../python/myhdl_knn/$top.v" }
    default   { error "nieznany top: $top" }
}
set rep "$here/reports"
set bld "$here/build"
file mkdir $rep $bld

read_verilog [list [file normalize $src]]
read_xdc     [list "$here/knn_ooc.xdc"]
synth_design -top $top -part $part -mode out_of_context
report_utilization -file "$rep/${top}_utilization_synth.rpt"
write_checkpoint -force "$bld/${top}_synth.dcp"

opt_design
place_design
route_design
report_utilization    -file "$rep/${top}_utilization_impl.rpt"
report_timing_summary -file "$rep/${top}_timing_impl.rpt"
write_checkpoint -force "$bld/${top}_routed.dcp"     ;# do otwarcia w GUI: open_checkpoint

set wns [get_property SLACK [get_timing_paths -max_paths 1 -setup]]
set fmax [expr {1000.0 / (10.0 - $wns)}]
set f [open "$rep/${top}_summary.txt" w]
puts $f "top=$top part=$part vivado=[version -short]"
puts $f "WNS przy 100 MHz: $wns ns -> fmax ok. [format %.1f $fmax] MHz"
close $f
puts "WNS = $wns ns, fmax ok. [format %.1f $fmax] MHz; raporty w $rep"
