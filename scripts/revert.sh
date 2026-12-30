#!/bin/sh
# Volta ao estado original: para os filtros, remove os arquivos instalados e
# recarrega o mixer ALSA do backup. Nao reinicia o PipeWire.
# Uso: revert.sh           desfaz tudo
#      revert.sh saida     desfaz so a saida e o painel (microfone e mixer ficam como estao)
#      revert.sh painel    desfaz so o painel e o icone da bandeja
# Os seus ajustes de equalizador vao para backups/ajustes-DATA.json.
set -u
R=$(cd "$(dirname "$0")/.." && pwd)
B=$(readlink -f "$R/backups/original")
CFG=${XDG_CONFIG_HOME:-$HOME/.config}
WHAT=${1:-tudo}
DATA=${XDG_DATA_HOME:-$HOME/.local/share}
case $WHAT in saida|painel|tudo) ;; *) echo "Uso: revert.sh [saida|painel]"; exit 1;; esac
[ -f "$B/alsa.state" ] || { echo "Backup nao encontrado: $B"; exit 1; }

stop() { D="daemon --pidfiles=$HOME/.run --name=$1"; if $D --running; then $D --stop; fi; }

if [ -x "$HOME/.local/bin/vaio-painel" ]; then "$HOME/.local/bin/vaio-painel" --sair; sleep 0.5; fi
rm -f "$HOME/.local/bin/vaio-painel" "$CFG/autostart/vaio-painel.desktop" "$DATA/applications/vaio-painel.desktop" \
	"$DATA/icons/hicolor/scalable/apps/vaio-painel.svg"
if [ "$WHAT" = painel ]; then echo "Painel removido. Filtros intactos."; exit 0; fi

# sem o vaio-saida nao haveria como religar a reducao de ruido
if [ -f "$CFG/pipewire/vaio-mic.off" ]; then "$HOME/.local/bin/vaio-saida" mic on >/dev/null; rm -f "$CFG/pipewire/vaio-mic.off"; fi
stop vaio-output
if [ -f "$CFG/vaio-audio/ajustes.json" ]; then
	A=$R/backups/ajustes-$(date +%Y%m%d-%H%M%S).json
	mv "$CFG/vaio-audio/ajustes.json" "$A" && echo "Seus ajustes foram guardados em $A"
fi
rm -f "$CFG/vaio-audio/.trava" "$CFG/vaio-audio/ajustes.json.novo"; rmdir "$CFG/vaio-audio" 2>/dev/null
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
