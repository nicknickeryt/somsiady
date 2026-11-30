#!/usr/bin/env bash
# Umieść obok knn_tn4k.cst. Uruchom: bash build_tn4k.sh [v1|v0]
# Buduje z gotowego Veriloga. Po edycji MyHDL odtwórz .v przez tn4k_hw.py.
set -euo pipefail
cd -- "$(dirname -- "$0")"

case "${1:-v1}" in
    v1) top=knn_tn4k_v1 ;;
    v0) top=knn_tn4k ;;
    *) echo "Użycie: bash build_tn4k.sh [v1|v0]" >&2; exit 2 ;;
esac
if (( $# > 1 )); then
    echo "Podaj tylko jeden wariant: v1 lub v0." >&2
    exit 2
fi

for src in "$top.v" knn_tn4k.cst; do
    if [[ ! -r "$src" ]]; then
        echo "Brak pliku $src. Umieść skrypt w software/fpga/gowin/." >&2
        exit 1
    fi
done
# pip przy instalacji użytkownika zapisuje polecenia w USER_BASE/bin.
# Dopisanie na końcu zachowuje pierwszeństwo aktywnego venv.
if python_user_base=$(python3 -m site --user-base 2>/dev/null) && [[ -d "$python_user_base/bin" ]]; then
    export PATH="$PATH:$python_user_base/bin"
fi
# Natywny Yosys wykonuje etap ABC9 bez Wasmtime.
if command -v yosys >/dev/null; then
    synth=yosys
else
    synth=yowasp-yosys
fi
for tool in "$synth" yowasp-nextpnr-himbaechel-gowin gowin_pack; do
    if ! command -v "$tool" >/dev/null; then
        echo "Brak narzędzia $tool. W aktywnym venv wykonaj:" >&2
        echo "python -m pip install yowasp-yosys yowasp-nextpnr-himbaechel-gowin apycula" >&2
        exit 1
    fi
done

# Każda próba ma własne pliki robocze. Gotowy .fs podmieniamy po udanym pakowaniu.
tmp=$(mktemp -d ./build_tn4k.XXXXXXXX)
trap 'rm -rf -- "$tmp"' EXIT

echo "Synteza: $(command -v "$synth")"
"$synth" -p "read_verilog $top.v; synth_gowin -top $top -json $tmp/synth.json"
yowasp-nextpnr-himbaechel-gowin \
    --device GW1NSR-LV4CQN48PC6/I5 \
    --vopt family=GW1NS-4 --vopt cst=knn_tn4k.cst --freq 27 \
    --json "$tmp/synth.json" --write "$tmp/pnr.json"
gowin_pack -d GW1NS-4 -o "$tmp/$top.fs" "$tmp/pnr.json"
mv -- "$tmp/$top.fs" "$top.fs"
echo "Gotowy plik: $PWD/$top.fs"
