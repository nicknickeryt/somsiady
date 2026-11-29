@echo off
rem Synteza i implementacja OOC wszystkich wariantow (wariant 0, v1, v2 P=2/4/8).
rem Najpierw w software\python\myhdl_knn:  py knn_hw.py  oraz  py knn_par.py
rem Wyniki: reports\<top>_summary.txt, reports\<top>_utilization_impl.rpt, reports\<top>_timing_impl.rpt
set VIVADO=C:\Xilinx\Vivado\2024.1\bin\vivado.bat
cd /d "%~dp0"
for %%T in (knn knn_p1 knn_p2 knn_p4 knn_p8) do (
    call "%VIVADO%" -mode batch -nojournal -log reports\%%T_vivado.log -source synth_ooc.tcl -tclargs %%T
)
type reports\*_summary.txt
