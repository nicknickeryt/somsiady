# Build v1 z HDMI narzędziami Gowin EDA (konsola): gw_sh build_hdmi_v1_gowin.tcl
# Najpierw: python hdmi_hw.py v1   (-> knn_hdmi_core_v1.v; moduł w środku nazywa się knn_hdmi_core)
# Wynik: impl/hdmi_v1_gowin/impl/pnr/knn_hdmi_v1.fs (impl/ jest w .gitignore).
# Cel: sprawdzić, czy błędy v1 na płytce (344/360) to wina yosys/apicula przy BSRAM x9.
# Jeśli Gowin odrzuci PLLVR: w knn_hdmi_top.v .DEVICE("GW1NS-4") -> .DEVICE("GW1NSR-4C").
set src_dir [file dirname [file normalize [info script]]]
set build_dir [file join $src_dir impl hdmi_v1_gowin]
foreach name {knn_hdmi_core_v1.v knn_hdmi_top.v knn_hdmi_gowin.cst} {
    if {![file isfile [file join $src_dir $name]]} {
        error "Brak pliku $name. Uruchom najpierw: python hdmi_hw.py v1"
    }
}
file mkdir $build_dir
cd $build_dir
set_device GW1NSR-LV4CQN48PC6/I5
add_file [file join $src_dir knn_hdmi_core_v1.v]
add_file [file join $src_dir knn_hdmi_top.v]
add_file [file join $src_dir knn_hdmi_gowin.cst]
set_option -top_module knn_hdmi_top
set_option -output_base_name knn_hdmi_v1
set_option -global_freq 27
# Diody na pinach 47, 48 i 1 korzystają z pinów MSPI jako GPIO.
set_option -use_mspi_as_gpio 1
run all
