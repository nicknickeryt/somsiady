@echo off
rem Bitstream dla Tang Nano 4K z rdzeniem v1 (drzewo sumatorow, przyklad w 2 taktach) bez Gowin EDA.
rem Jednorazowo:  pip install yowasp-yosys yowasp-nextpnr-himbaechel-gowin apycula
rem Wynik: knn_tn4k_v1.fs  -> Gowin Programmer (SRAM Program) albo: openFPGALoader -b tangnano4k knn_tn4k_v1.fs
rem Piny te same co w wersji z wariantem 0 (knn_tn4k.cst).

py tn4k_hw.py v1 || exit /b 1
yowasp-yosys -p "read_verilog knn_tn4k_v1.v; synth_gowin -top knn_tn4k_v1 -json knn_tn4k_v1.json" > synth_v1.log || exit /b 1
yowasp-nextpnr-himbaechel-gowin --json knn_tn4k_v1.json --write knn_tn4k_v1_pnr.json --device GW1NSR-LV4CQN48PC6/I5 --vopt family=GW1NS-4 --vopt cst=knn_tn4k.cst --freq 27 > pnr_v1.log 2>&1 || (echo BLAD place and route - zobacz pnr_v1.log & exit /b 1)
gowin_pack -d GW1NS-4 -o knn_tn4k_v1.fs knn_tn4k_v1_pnr.json || exit /b 1
findstr /C:"BSRAM:" /C:"LUT4:" /C:"DFF:" /C:"Max frequency" pnr_v1.log
echo Gotowe: knn_tn4k_v1.fs
