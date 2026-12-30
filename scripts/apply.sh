#!/bin/sh
# Compila, instala no $HOME e ativa. Nao precisa de root nem reinicia o PipeWire.
# Uso: apply.sh [mic|saida]   (sem argumento: os dois)
set -eu
R=$(cd "$(dirname "$0")/.." && pwd)
CFG=${XDG_CONFIG_HOME:-$HOME/.config}
BIN=$HOME/.local/bin
LIB=$HOME/.local/lib/ladspa
WHAT=${1:-tudo}
CHANGED=
case $WHAT in mic|saida|tudo) ;; *) echo "Uso: apply.sh [mic|saida]"; exit 1;; esac

put() { # modo origem destino; so troca se mudou, sem sobrescrever uma .so em uso
	cmp -s "$2" "$3" && return 0
	install -m "$1" "$2" "$3"
	CHANGED=1
}
desktop() { # origem destino
	sed "s|@HOME@|$HOME|" "$1" > "$2"
}
stop() {
	if daemon --pidfiles="$HOME/.run" --name="$1" --running; then
		daemon --pidfiles="$HOME/.run" --name="$1" --stop
		sleep 1
	fi
}

make -s -C "$R/src"
mkdir -p "$CFG/pipewire/filter-chain.conf.d" "$CFG/autostart" "$LIB" "$BIN"

if [ "$WHAT" != saida ]; then
	CHANGED=
	put 755 "$R/src/vaio_rnnoise_ladspa.so" "$LIB/vaio_rnnoise_ladspa.so"
	put 755 "$R/scripts/vaio-mic-start" "$BIN/vaio-mic-start"
	put 644 "$R/configs/50-vaio-mic-rnnoise.conf" "$CFG/pipewire/filter-chain.conf.d/50-vaio-mic-rnnoise.conf"
	desktop "$R/configs/vaio-mic.desktop" "$CFG/autostart/vaio-mic.desktop"
	[ -z "$CHANGED" ] || stop vaio-mic
	"$BIN/vaio-mic-start"
	sleep 1 # o WirePlumber leva um instante para trocar o padrao
	echo "Microfone: ativo. Fonte padrao: $(pactl get-default-source)"
fi
if [ "$WHAT" != mic ]; then
	CHANGED=
	put 755 "$R/src/vaio_output_ladspa.so" "$LIB/vaio_output_ladspa.so"
	put 755 "$R/scripts/vaio-saida" "$BIN/vaio-saida"
	put 644 "$R/configs/vaio-output.conf" "$CFG/pipewire/vaio-output.conf"
	desktop "$R/configs/vaio-output.desktop" "$CFG/autostart/vaio-output.desktop"
	[ -z "$CHANGED" ] || stop vaio-output
	"$BIN/vaio-saida" start
	sleep 1
	echo "Saida: $("$BIN/vaio-saida" status)"
fi
