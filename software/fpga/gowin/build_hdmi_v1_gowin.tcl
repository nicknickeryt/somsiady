# Build v1 z HDMI narzędziami Gowin EDA (konsola): gw_sh build_hdmi_v1_gowin.tcl
# Wynik: impl/pnr/knn_hdmi_v1_gowin.fs (impl/ jest w .gitignore).
# Najpierw: py hdmi_hw.py v1  (-> knn_hdmi_core_v1.v)
# Cel: sprawdzić, czy błędy v1 na płytce (344/360) to wina yosys/apicula przy BSRAM x9.
# Jeśli Gowin odrzuci PLLVR: w knn_hdmi_top.v .DEVICE("GW1NS-4") -> .DEVICE("GW1NSR-4C").
set_device -name GW1NSR-4C GW1NSR-LV4CQN48PC6/I5
add_file knn_hdmi_core_v1.v
add_file knn_hdmi_top.v
add_file knn_hdmi_gowin.cst
set_option -top_module knn_hdmi_top
set_option -output_base_name knn_hdmi_v1_gowin
set_option -verilog_std v2001
set_option -use_sspi_as_gpio 1
set_option -use_mspi_as_gpio 1
set_option -use_ready_as_gpio 1
set_option -use_done_as_gpio 1
set_option -use_reconfign_as_gpio 1
run all
