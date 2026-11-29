@echo off
rem Bitstream dla Tang Nano 4K bez Gowin EDA (darmowe narzędzia z pip).
rem Jednorazowo:  pip install yowasp-yosys yowasp-nextpnr-himbaechel-gowin apycula
rem Wynik: knn_tn4k.fs  -> Gowin Programmer (SRAM Program) albo: openFPGALoader -b tangnano4k knn_tn4k.fs

py tn4k_hw.py || exit /b 1
yowasp-yosys -p "read_verilog knn_tn4k.v; synth_gowin -top knn_tn4k -json knn_tn4k.json" > synth.log || exit /b 1
yowasp-nextpnr-himbaechel-gowin --json knn_tn4k.json --write knn_tn4k_pnr.json --device GW1NSR-LV4CQN48PC6/I5 --vopt family=GW1NS-4 --vopt cst=knn_tn4k.cst --freq 27 > pnr.log 2>&1 || (echo BLAD place and route - zobacz pnr.log & exit /b 1)
gowin_pack -d GW1NS-4 -o knn_tn4k.fs knn_tn4k_pnr.json || exit /b 1
findstr /C:"BSRAM:" /C:"LUT4:" /C:"DFF:" /C:"Max frequency" pnr.log
echo Gotowe: knn_tn4k.fs
