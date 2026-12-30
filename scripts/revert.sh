#!/bin/sh
# Restaura o estado original: para o filtro, remove os arquivos instalados e
# recarrega o mixer ALSA do backup. Nao reinicia o PipeWire.
set -u
R=$(cd "$(dirname "$0")/.." && pwd)
B=$(readlink -f "$R/backups/original")
CFG=${XDG_CONFIG_HOME:-$HOME/.config}
[ -f "$B/alsa.state" ] || { echo "Backup nao encontrado: $B"; exit 1; }

D="daemon --pidfiles=$HOME/.run --name=vaio-mic"
$D --running && $D --stop
rm -f "$CFG/pipewire/filter-chain.conf.d/50-vaio-mic-rnnoise.conf" "$CFG/autostart/vaio-mic.desktop" \
	"$HOME/.local/lib/ladspa/vaio_rnnoise_ladspa.so" "$HOME/.local/bin/vaio-mic-start"
# so remove diretorios que ficaram vazios
rmdir "$CFG/pipewire/filter-chain.conf.d" "$CFG/pipewire" "$HOME/.local/lib/ladspa" 2>/dev/null
sleep 1
/usr/sbin/alsactl -f "$B/alsa.state" restore && echo "Mixer ALSA restaurado do backup"

# Nunca alterados por este projeto: apenas confere.
diff -r "$B/etc/modprobe.d" /etc/modprobe.d && diff "$B/etc/asound.conf" /etc/asound.conf && echo "/etc identico ao backup"
if pw-cli ls Node | grep -q '"vaio_mic_clean"'; then echo "ERRO: o filtro ainda esta ativo"; exit 1; fi
echo "Revertido. Fonte padrao: $(pactl get-default-source)"
