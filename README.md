# vaio-audio-fix

Áudio do Positivo VAIO VJFE41F11X em Slackware -current: microfone interno sem o ruído da ventoinha e
alto-falantes com mais corpo nos graves e menos ressonância.

**Somente para este modelo.** O ajuste dos alto-falantes foi medido nele e pioraria o som em outro. Em qualquer
outro computador os filtros não iniciam. Requer PipeWire e WirePlumber.

Duas formas de instalar: [só para você](#uso), no `$HOME` e sem root, ou [para todos os usuários](#pacote-slackware),
com um pacote. Nenhuma altera arquivos de outros pacotes.

| Hardware / software | |
|---|---|
| Áudio | Intel Sunrise Point-LP HD Audio, codec Realtek ALC256 (`snd_hda_intel`) |
| Pilha | PipeWire 1.6.11, WirePlumber 0.5.18, pipewire-pulse, kernel 6.18.44 |

## Microfone

| Medida (ruído ambiente, sem voz) | Bruto | Filtrado |
|---|---:|---:|
| RMS | −50 dBFS | −74 dBFS |
| Piso de ruído | −50 dBFS | −75 dBFS |
| Mudança no nível da voz | — | −0,3 a −0,6 dB |

Detalhes e limites em [reports/validation_report.md](reports/validation_report.md).

### O que foi encontrado
- **Microfone:** o ruído tem harmônicos de ~78 Hz (compatível com a ventoinha a ~4700 RPM), concentrados entre 250 e
  2000 Hz, dentro da faixa da voz. Um passa-alta sozinho não resolve. Os dois *Mic Boost* já estavam em 0 dB.

### O que foi feito
Nova fonte **"Microfone interno (sem ruído)"** (`vaio_mic_clean`):
média dos dois canais → passa-alta 80 Hz → RNNoise com supressão limitada a 24 dB.

- `src/`: plugin LADSPA pequeno sobre a `librnnoise` do Slackware, que não traz um pronto.
- O filtro é um processo separado, supervisionado por `daemon(1)` e iniciado por `~/.config/autostart`.
  Se falhar, o áudio normal continua.
- Atraso: 30 ms, mais o buffer do PipeWire. O microfone só abre quando algum programa grava.

## Alto-falantes

| Medida | Direta | Filtrada |
|---|---:|---:|
| Notas de 100–200 Hz (nível audível no microfone) | — | +19 a +30 dB |
| Ressonância de 1 kHz | — | −6,5 dB |
| Pico com música no máximo | −0,1 dBFS | −1,5 dBFS |
| Amostras clipadas / xruns novos | — | 0 / 0 |

Detalhes e limites em [reports/output_validation_report.md](reports/output_validation_report.md).

Estes alto-falantes quase não emitem nada abaixo de 250 Hz, então reforçar 90–160 Hz não adiantaria. A cadeia é:
1. preamp de −3 dB (headroom)
2. harmônicas que fazem o ouvido perceber o grave, e corte abaixo de 150 Hz para poupar o alto-falante
3. corpo: +8 dB em 450 Hz
4. ressonância: −7 dB em 1 kHz
5. clareza: +3 dB em 3,2 kHz e acima de 6 kHz
6. limitador com teto de −1,5 dBFS

O sink padrão e as teclas de volume continuam os mesmos: o WirePlumber insere o filtro antes da placa.
Com **fone** no P2 o filtro sai sozinho e o som vai direto. HDMI e Bluetooth não passam por ele.

```sh
vaio-saida off      # saída direta, sem filtro (a escolha fica salva)
vaio-saida on       # graves e clareza
vaio-saida status
```
No mesmo volume o som pode parecer um pouco mais baixo (2 a 3 dB, estimado), porque 1 kHz é justo onde o alto-falante grita.

Para ajustar, edite `configs/vaio-output.conf` e rode `scripts/apply.sh saida`. `Harmonics (dB)` controla os
graves (−60 desliga; perto de 0 fica artificial) e o `Gain` de `body_l`/`body_r`, o corpo.

## Uso
```sh
scripts/apply.sh           # instala e ativa tudo (ou: apply.sh mic | apply.sh saida)
scripts/revert.sh          # volta ao estado original
scripts/revert.sh saida    # desfaz só a saída
scripts/validate_output.py /tmp/saida   # valida a saída, sem som
scripts/measure_speaker.py /tmp/saida   # mede o alto-falante (toca som)
scripts/measure_bass.py /tmp/saida      # mede os graves (toca som)
scripts/benchmark_mic.py   # compara bruto e filtrado (10 s de silêncio)
scripts/validate.py /tmp/val /usr/share/sounds/alsa/Front_*.wav   # validação completa
```
O filtro do microfone é a fonte padrão enquanto você não escolher outra. Para alternar, use o seletor de entrada do
desktop ou `pactl set-default-source alsa_input.pci-0000_00_1f.3.analog-stereo` (bruto) / `vaio_mic_clean`.

Mais ou menos supressão: mude `Max Attenuation (dB)` em `configs/50-vaio-mic-rnnoise.conf` (0 a 60) e
rode `apply.sh`. Valores altos deixam o silêncio mais limpo e a voz um pouco menos natural.

## Pacote Slackware
Viável no Slackware64 -current, para qualquer usuário e ambiente que siga o autostart XDG. Testado em
simulação, **ainda não instalado de verdade**: veja o [relatório](reports/packaging_and_system_report.md).

```sh
# gerar (sem root; com root, basta rodar o SlackBuild)
OUTPUT=$PWD/dist TMP=$(mktemp -d) unshare -r packaging/slackware/vaio-audio-fix.SlackBuild
packaging/slackware/test-package.sh dist/vaio-audio-fix-*.txz   # testa sem tocar no sistema

# como root
installpkg dist/vaio-audio-fix-1.0.0-x86_64-1_dsf.txz     # ou upgradepkg
removepkg vaio-audio-fix
```
- Vale no próximo login. Para ativar já, como seu usuário: `vaio-mic-start; vaio-saida start`.
- A instalação por usuário tem prioridade sobre o pacote. Para trocar, rode antes `scripts/revert.sh`.
- Para ajustar, copie `/usr/share/pipewire/vaio-output.conf` ou `vaio-mic.conf` para `/etc/pipewire/` (todos) ou
  `~/.config/pipewire/` (só você). O pacote nunca toca nessas cópias.
- Depois do `removepkg`, saia e entre na sessão: os filtros já carregados continuam até lá.

## Limites
- Quando o ruído muda (ventoinha acelerando, por exemplo), o filtro pode levar alguns segundos para se adaptar.
- Um microfone no conector P2 usa a mesma entrada e também passa pelo filtro.

O backup original está em `backups/`. A parte pessoal (cookie do PulseAudio, estado do WirePlumber) e as
gravações ficam só nesta máquina, fora do git.
