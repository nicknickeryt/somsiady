@echo off
rem Bitstream z HDMI (knn_hdmi_top + knn_hdmi_core) bez Gowin EDA, rdzeń wariant 0 (knn_narrow).
rem Rdzeń v1 z HDMI się nie mieści (LUT + ALU ok. 98% układu, place and route nie znajduje miejsca).
rem Jednorazowo:  pip install yowasp-yosys yowasp-nextpnr-himbaechel-gowin apycula myhdl scikit-learn
rem Wynik: knn_hdmi.fs -> Gowin Programmer (SRAM Program)

py hdmi_hw.py || exit /b 1
yowasp-yosys -p "read_verilog knn_hdmi_core.v knn_hdmi_top.v; synth_gowin -top knn_hdmi_top -json knn_hdmi.json" > synth_hdmi.log || exit /b 1
yowasp-nextpnr-himbaechel-gowin --json knn_hdmi.json --write knn_hdmi_pnr.json --device GW1NSR-LV4CQN48PC6/I5 --vopt family=GW1NS-4 --vopt cst=knn_hdmi_oss.cst --freq 27 > pnr_hdmi.log 2>&1 || (echo BLAD place and route - zobacz pnr_hdmi.log & exit /b 1)
gowin_pack -d GW1NS-4 -o knn_hdmi.fs knn_hdmi_pnr.json || exit /b 1
findstr /C:"BSRAM:" /C:"LUT4:" /C:"ALU:" /C:"DFF:" /C:"PLLVR:" /C:"Max frequency" pnr_hdmi.log
echo Gotowe: knn_hdmi.fs
