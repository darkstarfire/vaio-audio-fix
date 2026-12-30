#!/bin/sh
# Compila, instala no $HOME e ativa. Nao precisa de root nem reinicia o PipeWire.
# Uso: apply.sh [mic|saida|painel]   (sem argumento: tudo; o painel precisa do PyQt6)
set -eu
R=$(cd "$(dirname "$0")/.." && pwd)
CFG=${XDG_CONFIG_HOME:-$HOME/.config}
BIN=$HOME/.local/bin
LIB=$HOME/.local/lib/ladspa
WHAT=${1:-tudo}
CHANGED=
DATA=${XDG_DATA_HOME:-$HOME/.local/share}
case $WHAT in mic|saida|painel|tudo) ;; *) echo "Uso: apply.sh [mic|saida|painel]"; exit 1;; esac

put() { # modo origem destino; so troca se mudou, sem sobrescrever uma .so em uso
	cmp -s "$2" "$3" && return 0
	install -m "$1" "$2" "$3"
	CHANGED=1
}
desktop() { # origem destino
	sed "s|@HOME@|$HOME|; s|@BIN@|$BIN|" "$1" > "$2"
}
stop() {
	if daemon --pidfiles="$HOME/.run" --name="$1" --running; then
		daemon --pidfiles="$HOME/.run" --name="$1" --stop
		sleep 1
	fi
}

make -s -C "$R/src"
mkdir -p "$CFG/pipewire/filter-chain.conf.d" "$CFG/autostart" "$LIB" "$BIN"

if [ "$WHAT" = mic ] || [ "$WHAT" = tudo ]; then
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
if [ "$WHAT" != mic ]; then # o painel tambem precisa da saida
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
if [ "$WHAT" = painel ] || [ "$WHAT" = tudo ]; then
	if ! /usr/bin/python3 -c 'import PyQt6.QtWidgets, PyQt6.QtDBus' 2>/dev/null; then
		echo "Painel: pulado, falta o PyQt6. O comando vaio-saida faz tudo pelo terminal."
		[ "$WHAT" = tudo ]; exit
	fi
	CHANGED=
	mkdir -p "$DATA/applications" "$DATA/icons/hicolor/scalable/apps"
	put 755 "$R/gui/vaio-painel" "$BIN/vaio-painel"
	put 644 "$R/gui/vaio-painel.svg" "$DATA/icons/hicolor/scalable/apps/vaio-painel.svg"
	desktop "$R/gui/vaio-painel.desktop" "$DATA/applications/vaio-painel.desktop"
	desktop "$R/configs/vaio-painel.desktop" "$CFG/autostart/vaio-painel.desktop"
	[ -z "$CHANGED" ] || "$BIN/vaio-painel" --sair >/dev/null
	setsid "$BIN/vaio-painel" --bandeja </dev/null >/dev/null 2>&1 &
	i=0
	until "$BIN/vaio-painel" --estado >/dev/null 2>&1 || [ $i -ge 50 ]; do i=$((i + 1)); sleep 0.1; done
	if "$BIN/vaio-painel" --estado >/dev/null 2>&1; then echo "Painel: icone na bandeja. Para abrir a janela: vaio-painel"
	else echo "Painel: instalado, mas nao ha sessao grafica aqui. Ele inicia no proximo login."; fi
fi
