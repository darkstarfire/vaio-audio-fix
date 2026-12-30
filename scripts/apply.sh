#!/bin/sh
# Compila, instala no $HOME e ativa o filtro. Nao precisa de root nem reinicia o PipeWire.
set -eu
R=$(cd "$(dirname "$0")/.." && pwd)
CFG=${XDG_CONFIG_HOME:-$HOME/.config}
make -s -C "$R/src"
mkdir -p "$CFG/pipewire/filter-chain.conf.d" "$CFG/autostart" "$HOME/.local/lib/ladspa" "$HOME/.local/bin"
# install(1) troca o arquivo sem sobrescrever uma .so em uso
install -m 755 "$R/src/vaio_rnnoise_ladspa.so" "$HOME/.local/lib/ladspa/"
install -m 755 "$R/scripts/vaio-mic-start" "$HOME/.local/bin/"
install -m 644 "$R/configs/50-vaio-mic-rnnoise.conf" "$CFG/pipewire/filter-chain.conf.d/"
sed "s|@HOME@|$HOME|" "$R/configs/vaio-mic.desktop" > "$CFG/autostart/vaio-mic.desktop"
daemon --pidfiles="$HOME/.run" --name=vaio-mic --running && { daemon --pidfiles="$HOME/.run" --name=vaio-mic --stop; sleep 1; }
"$HOME/.local/bin/vaio-mic-start"
sleep 1 # o WirePlumber leva um instante para trocar o padrao
echo "Ativo: vaio_mic_clean. Fonte padrao: $(pactl get-default-source)"
