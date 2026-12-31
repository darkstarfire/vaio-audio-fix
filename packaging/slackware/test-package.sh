#!/bin/bash
# Testa o pacote sem root e sem tocar no sistema: overlays de /usr, /etc e do banco do pkgtools
# num user namespace, com installpkg/upgradepkg/removepkg reais e sessoes PipeWire isoladas.
# Uso: test-package.sh PACOTE.txz          sessoes isoladas, com sinks falsos (sem /dev/snd)
#      test-package.sh PACOTE.txz real     filtros do pacote no PipeWire da sua sessao; pare antes
#                                          os filtros por usuario. Grava o microfone por ~10 s.
set -u
SELF=$(readlink -f "$0"); HERE=$(dirname "$SELF"); ROOT=$(cd "$HERE/../.." && pwd)
FAILS=0
ok() { if [ "$2" = "$3" ]; then echo "ok     $1"; else echo "FALHA  $1: obtido '$2', esperado '$3'"; FAILS=$((FAILS + 1)); fi; }
nodes() { pw-cli ls Node 2>/dev/null | grep -c "\"$1\""; }
login() { # executa o que o autostart executaria
	for f in /etc/xdg/autostart/vaio-*.desktop; do $(sed -n 's/^Exec=//p' "$f") > "$HOME/$(basename "$f").log" 2>&1 & done
}

case "${1:-}" in
--session) # dentro do namespace, ja como o usuario comum. $2 = cenario
	mkdir -p "$HOME" "$XDG_RUNTIME_DIR/pulse"; chmod 700 "$XDG_RUNTIME_DIR"; cd "$HOME"
	P=()
	trap 'vaio-painel --sair >/dev/null 2>&1; for n in vaio-mic vaio-output; do daemon --pidfiles=$HOME/.run --name=$n --stop 2>/dev/null; done; kill "${P[@]}" 2>/dev/null; wait 2>/dev/null' EXIT
	case $2 in
	novo) # usuario sem configuracao; o PipeWire sobe 5 s depois do autostart
		mkdir -p .config/pipewire/pipewire.conf.d .config/wireplumber/wireplumber.conf.d
		cat > .config/pipewire/pipewire.conf.d/falso.conf <<-X
		context.objects = [
		 { factory = adapter args = { factory.name = support.null-audio-sink media.class = Audio/Sink object.linger = true audio.position = [ FL FR ]
		   node.name = "alsa_output.pci-0000_00_1f.3.analog-stereo" priority.session = 1000 } }
		 { factory = adapter args = { factory.name = support.null-audio-sink media.class = Audio/Source/Virtual object.linger = true audio.position = [ FL FR ]
		   node.name = "alsa_input.pci-0000_00_1f.3.analog-stereo" priority.session = 2000 } } ]
		X
		echo 'wireplumber.profiles = { main = { monitor.alsa = disabled monitor.alsa-midi = disabled monitor.bluez = disabled monitor.bluez-midi = disabled monitor.v4l2 = disabled monitor.libcamera = disabled } }' > .config/wireplumber/wireplumber.conf.d/x.conf
		login; login; sleep 5 # duas vezes: o Glove repete o autostart se o compositor reinicia
		pipewire > pw.log 2>&1 & P+=($!); sleep .5; wireplumber > wp.log 2>&1 & P+=($!); pipewire-pulse > pp.log 2>&1 & P+=($!)
		for i in $(seq 40); do [ "$(nodes vaio_speaker)$(nodes vaio_mic_clean)" = 11 ] && break; sleep .25; done; sleep 2
		ok "filtro do microfone sobe com PipeWire atrasado, 1 so vez" "$(nodes vaio_mic_clean)" 1
		ok "filtro da saida sobe com PipeWire atrasado, 1 so vez" "$(nodes vaio_speaker)" 1
		ok "microfone filtrado e a fonte padrao de um usuario novo" "$(pactl get-default-source)" vaio_mic_clean
		ok "sink padrao continua sendo a placa" "$(pactl get-default-sink)" alsa_output.pci-0000_00_1f.3.analog-stereo
		ok "comando vem do pacote" "$(command -v vaio-saida)" /usr/bin/vaio-saida
		vaio-saida off > /dev/null; ok "'off' grava so no HOME do usuario" "$(ls .config/pipewire/vaio-output.off)" .config/pipewire/vaio-output.off; vaio-saida on > /dev/null
		daemon --pidfiles="$HOME/.run" --name=vaio-output --stop; sleep 1
		sed 's/(graves e clareza)/(copia pessoal)/' /usr/share/pipewire/vaio-output.conf > .config/pipewire/vaio-output.conf; vaio-saida start > /dev/null
		# painel numa tela e num D-Bus proprios, sem bandeja: o icone desiste e a janela abre mesmo assim
		vaio-saida preset noturno > /dev/null; ok "predefinicao chega ao filtro do pacote" "$(vaio-saida status --json | python3 -c 'import json,sys; print(json.load(sys.stdin)["preset"])')" noturno
		dbus-run-session -- env QT_QPA_PLATFORM=offscreen vaio-painel > painel.log 2>&1 & P+=($!)
		for i in $(seq 50); do vaio-painel --estado > e.json 2>/dev/null && grep -q '"audio": {' e.json && break; sleep .1; done
		ok "painel abre e le o estado" "$(python3 -c 'import json; e = json.load(open("e.json")); print(e["janela"], e["audio"]["preset"], e["erro"])')" "True noturno "
		vaio-painel --sair > /dev/null; ok "painel encerra" "$(vaio-painel --estado > /dev/null; echo $?)" 1
		ok "copia em ~/.config tem prioridade" "$(pactl list sinks | grep -q 'copia pessoal' && echo sim)" sim
		ok "xruns" "$(pw-top -b -n 2 | awk '$1 ~ /^[A-Z]$/ && $2 ~ /^[0-9]+$/ && $9 > 0' | wc -l)" 0
		;;
	pulse) # PulseAudio de verdade no lugar do PipeWire, com um sink de mesmo nome
		pulseaudio -n --daemonize=no --exit-idle-time=-1 --use-pid-file=no -L "module-native-protocol-unix" \
			-L "module-null-sink sink_name=alsa_output.pci-0000_00_1f.3.analog-stereo" > pa.log 2>&1 & P+=($!)
		sleep 2; ok "servidor de teste e PulseAudio" "$(LC_ALL=C pactl info | grep -c '^Server Name: pulseaudio')" 1
		T=$SECONDS; vaio-saida start > s.log; R=$?; ok "com PulseAudio, saida desiste sem erro" "$R $((SECONDS - T < 5))" "0 1"
		ok "nenhum processo em segundo plano" "$(ls .run 2>/dev/null | wc -l)" 0
		;;
	outro) # hardware diferente (product_name trocado por bind mount)
		vaio-mic-start > a.log; A=$?; vaio-saida start > b.log; B=$?; DISPLAY=:1 vaio-painel --bandeja > c.log; B=$((B + $?))
		ok "outro hardware: filtros e painel saem sem erro" "$A $B" "0 0"; ok "outro hardware: nada iniciado" "$(ls .run 2>/dev/null | wc -l)" 0
		;;
	real) # hardware e PipeWire verdadeiros; HOME limpo
		login; for i in $(seq 40); do [ "$(nodes vaio_speaker)$(nodes vaio_mic_clean)" = 11 ] && break; sleep .25; done; sleep 2
		ok "microfone (pacote)" "$(nodes vaio_mic_clean)" 1; ok "saida (pacote)" "$(nodes vaio_speaker)" 1
		vaio-saida status; ok "filtro de saida ligado no alto-falante" "$(vaio-saida status | grep -c ^LIGADO)" 1
		ps -eo args | grep -E 'pipewire -c vaio' | grep -v grep
		(cd "$ROOT/scripts" && PYTHONDONTWRITEBYTECODE=1 python3 benchmark_mic.py 9 | head -5)
		ok "xruns" "$(pw-top -b -n 2 | awk '$1 ~ /^[A-Z]$/ && $2 ~ /^[0-9]+$/ && $9 > 0' | wc -l)" 0
		;;
	esac
	exit $FAILS ;;
--inside) # root do namespace. $2 pacote, $3 modo, $4 pasta temporaria
	PKG=$2; W=$4; mount -t tmpfs t "$W" || exit 1
	for d in usr etc var/log $(cd / && find var/lib/pkgtools -mindepth 1 -maxdepth 1 -type d ! -name setup); do
		mkdir -p "$W/$d/u" "$W/$d/w"
		# diretorios da camada superior sao nossos, logo gravaveis; o conteudo se funde com o real
		case $d in
		usr|etc) (cd "$W/$d/u" && { tar -tJf "$PKG" | sed -n "s|^$d/\(..*\)/\$|\1|p" | grep -vE 'doc/vaio|ladspa'; [ $d = usr ] || echo pipewire; } | xargs mkdir -p) ;;
		var/log) mkdir -p "$W/$d/u"/pkgtools/{removed_packages,removed_scripts,removed_uninstall_scripts} ;;
		esac
		mount -t overlay o -o "lowerdir=/$d,upperdir=$W/$d/u,workdir=$W/$d/w" "/$d" || exit 1
	done
	mount -t tmpfs t /var/lib/pkgtools/setup; mkdir -m 700 /var/lib/pkgtools/setup/tmp # tem um submonte: overlay nao serve
	mkdir -p "$W/lock"; export INSTLOCKDIR="$W/lock"
	BASE=$(basename "$PKG" .txz)
	session() { env -i PATH=/usr/bin:/bin:/usr/sbin:/sbin LANG=pt_BR.UTF-8 USER="$RUSER" LOGNAME="$RUSER" HOME="$W/h-$1" XDG_RUNTIME_DIR="${2:-$W/r-$1}" ${3:-} \
		unshare -U --map-user="$RUID" --map-group="$RGID" bash "$SELF" --session "$1"; }
	installed() { tar -tJf "$PKG" | grep -v '/$' | grep -v '^install/' | while read -r f; do [ -e "/$f" ] && echo "$f"; done | wc -l; }
	N=$(tar -tJf "$PKG" | grep -v '/$' | grep -vc '^install/')
	/sbin/installpkg --terse "$PKG" || FAILS=$((FAILS + 1)); ok "installpkg: arquivos no lugar" "$(installed)" "$N"
	if [ "$3" = real ]; then session real "$RRUN"; exit $((FAILS + $?)); fi
	mount -t tmpfs t /dev/snd # as sessoes isoladas nao podem tocar na placa
	mkdir -p /etc/pipewire; echo '# ajuste do administrador' > /etc/pipewire/vaio-output.conf.d-teste
	session pulse > "$W/pulse.txt" 2>&1 & A=$!; session novo "" "DBUS_SESSION_BUS_ADDRESS=disabled:" > "$W/novo.txt" 2>&1 & B=$!
	wait $A; FAILS=$((FAILS + $?)); wait $B; FAILS=$((FAILS + $?)); cat "$W/novo.txt" "$W/pulse.txt"
	echo Outro-Notebook > "$W/dmi"; mount --bind "$W/dmi" "$(readlink -f /sys/class/dmi/id/product_name)"
	session outro; FAILS=$((FAILS + $?))
	# doinst.sh: sem as ferramentas nao falha; com elas atualiza o cache existente; nunca cria um
	mkdir -p "$W/raiz"; tar -C "$W/raiz" -xJf "$PKG"; I=usr/share/icons/hicolor
	doinst() { (cd "$W/raiz" && bash -e install/doinst.sh 2>&1); echo "$?"; }
	ok "doinst.sh nao cria cache de icones" "$(doinst)$(doinst)$(ls "$W/raiz/$I"/icon-theme.cache 2>/dev/null)" 00
	cp /$I/index.theme "$W/raiz/$I/"; : > "$W/raiz/$I/icon-theme.cache" # o GTK exige o index.theme, que e do pacote hicolor-icon-theme
	ok "doinst.sh atualiza cache existente, 2 vezes" "$(doinst)$(doinst) $(grep -c vaio-painel "$W/raiz/$I/icon-theme.cache")" "00 1"
	(	for f in update-desktop-database gtk-update-icon-cache; do mount --bind /dev/null /usr/bin/$f; done
		ok "doinst.sh sem as ferramentas" "$(doinst)" 0; umount /usr/bin/update-desktop-database /usr/bin/gtk-update-icon-cache; exit $FAILS ); FAILS=$?
	# instalacao em outra raiz (ROOT=), sem tocar no resto
	/sbin/installpkg --terse --root "$W/raiz2" "$PKG" > "$W/raiz.log" 2>&1; ok "installpkg --root" "$? $(cd "$W/raiz2" && tar -tJf "$PKG" | grep -v '/$' | grep -v '^install/' | xargs ls | wc -l)" "0 $N"
	/sbin/upgradepkg --reinstall "$PKG" > "$W/up.log" 2>&1; ok "upgradepkg --reinstall" "$? $(installed)" "0 $N"
	/sbin/removepkg "$BASE" > "$W/rm.log" 2>&1; ok "removepkg: nenhum arquivo restante" "$? $(installed)" "0 0"
	ok "diretorios vazios removidos" "$(ls -d /usr/lib64/ladspa /usr/doc/vaio-audio-fix* 2>/dev/null | wc -l)" 0
	ok "arquivo do administrador preservado" "$(cat /etc/pipewire/vaio-output.conf.d-teste)" '# ajuste do administrador'
	ok "outros pacotes intactos (pipewire.conf, autostart)" "$(ls /usr/share/pipewire/pipewire.conf /etc/xdg/autostart/pipewire.desktop | wc -l)" 2
	echo "Sobras no sistema (fora do historico do pkgtools e do teste):"
	(cd "$W" && find usr/u etc/u -type f | grep -vE 'vaio-output.conf.d-teste|/(ld\.so|mimeinfo)\.cache$' || echo "  nenhuma")
	echo "Falhas: $FAILS"; exit $FAILS ;;
esac

PKG=$(readlink -f "${1:?pacote}")
echo "== estatico"
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; tar -C "$T" -xJf "$PKG"
ok "dono root:root em tudo" "$(tar --numeric-owner -tvJf "$PKG" | awk '$2 != "0/0"' | wc -l)" 0
ok "sem setuid nem escrita por outros" "$(find "$T" \( -perm /6000 -o -perm -o+w \) ! -type l | wc -l)" 0
ok "sem caminhos pessoais" "$(grep -rlE '/home/|@HOME@' "$T/usr/bin" "$T/usr/share" "$T/usr/lib64" "$T/etc" | wc -l)" 0
ok "nao colide com arquivos de outros pacotes" "$(tar -tJf "$PKG" | grep -v '/$' | grep -v '^install/' | while read -r f; do grep -lxF "$f" /var/lib/pkgtools/packages/* | grep -v '/vaio-audio-fix-'; done | wc -l)" 0
sh -n "$T/usr/bin/vaio-mic-start"; ok "sintaxe sh" $? 0
for f in vaio-saida vaio-painel; do python3 -c 'import ast,sys; ast.parse(open(sys.argv[1]).read())' "$T/usr/bin/$f"; ok "sintaxe python $f" $? 0; done
for f in "$T"/usr/share/pipewire/*.conf; do spa-json-dump "$f" | python3 -c 'import json,sys; assert len(json.load(sys.stdin)["context.modules"]) == 5'; ok "SPA-JSON $(basename "$f")" $? 0; done
desktop-file-validate "$T"/etc/xdg/autostart/*.desktop "$T"/usr/share/applications/*.desktop; ok "desktop-file-validate" $? 0
ok "slack-desc: 11 linhas, ate 70 colunas" "$(grep -c '^vaio-audio-fix:' "$T/install/slack-desc") $(sed -n 's/^vaio-audio-fix: //p' "$T/install/slack-desc" | awk 'length > 70' | wc -l)" "11 0"
ok "slack-desc: regua alinhada com os dois-pontos" "$(grep -n 'handy-ruler' "$T/install/slack-desc" | cut -d: -f2 | awk '{print index($0, "|")}')" 15
ok "instalador: so slack-desc e doinst.sh" "$(ls "$T/install" | tr '\n' ' ')" "doinst.sh slack-desc "; sh -n "$T/install/doinst.sh"; ok "sintaxe doinst.sh" $? 0
ok "permissoes 755/644" "$(find "$T" -type d ! -perm 755 -o -type f ! -perm 644 ! -perm 755 | wc -l)" 0
D=$(echo "$T"/usr/doc/*); ok "documentacao: licenca, SlackBuild e links do README" "$(cd "$D" && ls LICENSE README.md README.slackware vaio-audio-fix.SlackBuild $(grep -o '](reports/[^)]*)' README.md | tr -d ']()') > /dev/null 2>&1; echo $?)" 0
ok "sem .la, .a, __pycache__ ou restos de build" "$(find "$T" -name '*.la' -o -name '*.a' -o -name '*.o' -o -name '*.pyc' -o -name '__pycache__' | wc -l)" 0
ok "bibliotecas sem simbolos de depuracao" "$(file "$T"/usr/lib64/ladspa/*.so | grep -c 'not stripped')" 0
ok "bibliotecas resolvidas" "$(ldd "$T"/usr/lib64/ladspa/*.so | grep -c 'not found')" 0
ok "mesmos nomes de autostart da instalacao por usuario" "$(cd "$T/etc/xdg/autostart" && ls | tr '\n' ' ')" "$(cd "$ROOT/configs" && ls ./*.desktop | sed 's|./||' | tr '\n' ' ')"
echo "== instalacao (overlay)"; mkdir "$T/w"
export RUID=$(id -u) RGID=$(id -g) RUSER=$(id -un) RRUN=${XDG_RUNTIME_DIR:-}
unshare -rm bash "$SELF" --inside "$PKG" "${2:-isolado}" "$T/w"; R=$?
[ $((R + FAILS)) = 0 ] && echo "TUDO OK" || { echo "HOUVE FALHAS"; exit 1; }
