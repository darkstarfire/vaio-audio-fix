#!/bin/sh
# Volta ao estado original: para os filtros, remove os arquivos instalados e
# recarrega o mixer ALSA do backup. Nao reinicia o PipeWire.
# Uso: revert.sh           desfaz tudo
#      revert.sh saida     desfaz so a saida (microfone e mixer ficam como estao)
set -u
R=$(cd "$(dirname "$0")/.." && pwd)
B=$(readlink -f "$R/backups/original")
CFG=${XDG_CONFIG_HOME:-$HOME/.config}
WHAT=${1:-tudo}
case $WHAT in saida|tudo) ;; *) echo "Uso: revert.sh [saida]"; exit 1;; esac
[ -f "$B/alsa.state" ] || { echo "Backup nao encontrado: $B"; exit 1; }

stop() { D="daemon --pidfiles=$HOME/.run --name=$1"; if $D --running; then $D --stop; fi; }

stop vaio-output
rm -f "$CFG/pipewire/vaio-output.conf" "$CFG/pipewire/vaio-output.off" "$CFG/autostart/vaio-output.desktop" \
	"$HOME/.local/lib/ladspa/vaio_output_ladspa.so" "$HOME/.local/bin/vaio-saida"
if [ "$WHAT" = tudo ]; then
	stop vaio-mic
	rm -f "$CFG/pipewire/filter-chain.conf.d/50-vaio-mic-rnnoise.conf" "$CFG/autostart/vaio-mic.desktop" \
		"$HOME/.local/lib/ladspa/vaio_rnnoise_ladspa.so" "$HOME/.local/bin/vaio-mic-start"
fi
# so remove diretorios que ficaram vazios
rmdir "$CFG/pipewire/filter-chain.conf.d" "$CFG/pipewire" "$HOME/.local/lib/ladspa" 2>/dev/null
sleep 1
left() { pw-cli ls Node | grep -q "\"$1\""; }
if left vaio_speaker; then echo "ERRO: o filtro de saida ainda esta ativo"; exit 1; fi
if [ "$WHAT" = saida ]; then echo "Saida revertida (direta). Microfone intacto."; exit 0; fi

/usr/sbin/alsactl -f "$B/alsa.state" restore && echo "Mixer ALSA restaurado do backup"
# Nunca alterados por este projeto: apenas confere.
diff -r "$B/etc/modprobe.d" /etc/modprobe.d && diff "$B/etc/asound.conf" /etc/asound.conf && echo "/etc identico ao backup"
if left vaio_mic_clean; then echo "ERRO: o filtro do microfone ainda esta ativo"; exit 1; fi
echo "Revertido. Fonte padrao: $(pactl get-default-source)"
