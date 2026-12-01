@echo off
rem Bitstream z HDMI z rdzeniem v1 (BEATS = 4: przykład w 4 kawałkach po 16 pikseli, 2055 taktów).
rem Przy BEATS = 2 (jak w knn_tn4k_v1) v1 + obraz się nie mieści. Parametr: HDMI_V1_BEATS w hdmi_hw.py.
rem Jednorazowo:  pip install yowasp-yosys yowasp-nextpnr-himbaechel-gowin apycula myhdl scikit-learn
rem Wynik: knn_hdmi_v1.fs -> Gowin Programmer (SRAM Program)

py hdmi_hw.py v1 || exit /b 1
yowasp-yosys -p "read_verilog knn_hdmi_core_v1.v knn_hdmi_top.v; synth_gowin -top knn_hdmi_top -json knn_hdmi_v1.json" > synth_hdmi_v1.log || exit /b 1
yowasp-nextpnr-himbaechel-gowin --json knn_hdmi_v1.json --write knn_hdmi_v1_pnr.json --device GW1NSR-LV4CQN48PC6/I5 --vopt family=GW1NS-4 --vopt cst=knn_hdmi_oss.cst --freq 27 > pnr_hdmi_v1.log 2>&1 || (echo BLAD place and route - zobacz pnr_hdmi_v1.log & exit /b 1)
gowin_pack -d GW1NS-4 -o knn_hdmi_v1.fs knn_hdmi_v1_pnr.json || exit /b 1
findstr /C:"BSRAM:" /C:"LUT4:" /C:"ALU:" /C:"DFF:" /C:"PLLVR:" /C:"Max frequency" pnr_hdmi_v1.log
echo Gotowe: knn_hdmi_v1.fs
