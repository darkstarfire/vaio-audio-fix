# vaio-audio-fix

Áudio do Positivo VAIO VJFE41F11X em Slackware -current: microfone interno sem o ruído da ventoinha e
alto-falantes com mais corpo nos graves e menos ressonância, com equalizador, amplificador protegido, painel e ícone na
bandeja.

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
Com **fone** no P2 a correção do alto-falante sai sozinha e o som vai direto, a menos que você escolha uma predefinição
para o fone. HDMI e Bluetooth não passam pelo filtro.

```sh
vaio-saida off      # saída direta, sem filtro (a escolha fica salva)
vaio-saida on       # graves e clareza
vaio-saida status
```
No mesmo volume o som pode parecer um pouco mais baixo (2 a 3 dB, estimado), porque 1 kHz é justo onde o alto-falante grita.

Para mudar a correção de base, edite `configs/vaio-output.conf` e rode `scripts/apply.sh saida`. `Harmonics (dB)` controla
os graves (−60 desliga; perto de 0 fica artificial) e `Body (dB)`, o corpo. Para o dia a dia, use o equalizador.

## Equalizador, amplificador e painel
Abra **Áudio do VAIO** no menu, rode `vaio-painel` ou clique no ícone da bandeja. Toda mudança vale na hora, sem cortar o
som, e fica salva por usuário.

![Painel](reports/img/painel-claro.png)

| Predefinição | Para quê | O que faz |
|---|---|---|
| **Vaio Limpo** (`padrao`) | dia a dia | só a correção do alto-falante, igual às versões anteriores |
| **Música** (`musica`) | mais graves e brilho | +5 dB em 62 Hz, +2,5 dB em 8 kHz |
| **Voz** (`voz`) | podcast, vídeo, aulas | corta graves, realça 2 a 4 kHz, nivela um pouco |
| **Filme** (`filme`) | diálogos e efeitos | graves e voz à frente, aproxima trechos baixos e altos |
| **Noturno** (`noturno`) | volume baixo | nivela bastante: o baixo se ouve, o alto não assusta |
| **Fone de Ouvido** (`fone`) | P2 | ajuste leve, só para fone |
| **Direto** (`direto`) | P2 (padrão do fone) | sem processamento |
| **Manual** e os seus | qualquer | 8 bandas de ±12 dB; *Salvar como…* guarda com nome |

- **Alto-falante e fone têm ajustes separados**, trocados sozinhos ao plugar.
- **Amplificador:** 0 a +12 dB no alto-falante, 0 a +6 dB no fone, para proteger o ouvido. O limitador impede que passe de
  −1,5 dBFS. Acima de +6 dB, música já alta ganha pouco volume e fica mais comprimida; o ganho maior é em som baixo.
- **O EQ não distorce:** o que uma banda sobe, o preamp desconta. Por isso *Música* soa uns 2 dB mais baixa; compense no
  amplificador.
- **Bandeja:** predefinições, amplificador, saída, microfone, abrir painel, reiniciar filtros e sair. *Sair* fecha só o
  ícone; os filtros continuam. Ícone cinza = saída sem processamento.
- **Desligado, o filtro fica neutro** (o som passa sem alteração, com 2 ms de atraso), tanto no fone em *Direto* quanto em
  `vaio-saida off`.

No terminal, com o mesmo efeito:
```sh
vaio-saida preset              # lista; "vaio-saida preset filme" aplica
vaio-saida eq 4 3 0 0 0 1 2 2  # 62 125 250 500 1k 2k 4k 8k Hz, em dB
vaio-saida amp 6
vaio-saida salvar "Minha sala" # ou: apagar "Minha sala"
vaio-saida resetar             # padrão seguro da saída em uso
vaio-saida mic off             # microfone sem redução de ruído; "mic on" volta
vaio-saida reiniciar           # recarrega os filtros
vaio-painel --sair             # fecha painel e ícone
```
Os ajustes ficam em `~/.config/vaio-audio/ajustes.json`. O painel usa o PyQt6, que já vem no Slackware; sem ele, o
terminal faz tudo. Para não ter o ícone no login: `scripts/revert.sh painel`. Detalhes e medidas em
[reports/eq_panel_report.md](reports/eq_panel_report.md).

## Uso
```sh
scripts/apply.sh           # instala e ativa tudo (ou: apply.sh mic | saida | painel)
scripts/revert.sh          # volta ao estado original
scripts/revert.sh saida    # desfaz a saída e o painel
scripts/revert.sh painel   # desfaz só o painel e o ícone
scripts/validate_eq.py /tmp/eq   # valida predefinições, EQ e amplificador, sem som
scripts/validate_painel.py       # testa painel, bandeja, instalação e reversão numa sessão isolada
scripts/validate_output.py /tmp/saida   # valida a correção de base, sem som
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
Para **Slackware64 -current** (x86_64), para todos os usuários da máquina. Não foi testado no 15.0, que tem versões mais
antigas do PipeWire e do WirePlumber. Testado com as ferramentas reais do Slackware em ambiente isolado, **ainda não
instalado de verdade**: veja o [relatório](reports/packaging_and_system_report.md).

**Dependências**, todas do próprio Slackware: `pipewire`, `wireplumber`, `rnnoise`, `python3`, `daemon` e `pulseaudio` (só
pelo `pactl`). `PyQt6` é opcional, para o painel e a bandeja. O PipeWire precisa ser o servidor de áudio.

Baixe o `.txz` e o `.sha256` da [página de versões](https://github.com/darkstarfire/vaio-audio-fix/releases) e, na mesma
pasta:
```sh
sha256sum -c vaio-audio-fix-1.1.0-x86_64-1_dsf.txz.sha256

# como root
installpkg vaio-audio-fix-1.1.0-x86_64-1_dsf.txz     # primeira vez
upgradepkg vaio-audio-fix-1.1.0-x86_64-1_dsf.txz     # atualizar
removepkg vaio-audio-fix                             # remover
```

Para gerar o pacote você mesmo, numa cópia do repositório:
```sh
# como root: o pacote sai em /tmp
packaging/slackware/vaio-audio-fix.SlackBuild
# ou sem root
OUTPUT=$PWD/dist TMP=$(mktemp -d) unshare -r packaging/slackware/vaio-audio-fix.SlackBuild
packaging/slackware/test-package.sh dist/vaio-audio-fix-1.1.0-*.txz   # testa sem tocar no sistema
```
O SlackBuild aceita `VERSION`, `ARCH` (só `x86_64`), `BUILD`, `TAG`, `TMP`, `OUTPUT` e `PKGTYPE`. O `.txz` não fica no git.

- Vale no próximo login. Para ativar já, como seu usuário: `vaio-mic-start; vaio-saida start; vaio-painel`.
- A instalação por usuário tem prioridade sobre o pacote. Para trocar, rode antes `scripts/revert.sh`.
- Para ajustar, copie `/usr/share/pipewire/vaio-output.conf` ou `vaio-mic.conf` para `/etc/pipewire/` (todos) ou
  `~/.config/pipewire/` (só você). O pacote nunca toca nessas cópias.
- Depois do `removepkg`, saia e entre na sessão: os filtros já carregados continuam até lá.

## Limites
- Quando o ruído muda (ventoinha acelerando, por exemplo), o filtro pode levar alguns segundos para se adaptar.
- Um microfone no conector P2 usa a mesma entrada e também passa pelo filtro.

Ao reverter, seus ajustes de equalizador vão para `backups/ajustes-*.json`; para reaproveitar, copie de volta para
`~/.config/vaio-audio/ajustes.json`. O backup original está em `backups/`. A parte pessoal (cookie do PulseAudio, estado do WirePlumber) e as
gravações ficam só nesta máquina, fora do git.

## Licença
[MIT](LICENSE). A exceção é `src/ladspa.h`, da API LADSPA, sob LGPL 2.1 ou posterior e usado só na compilação. A
`librnnoise` não vem junto: é a do Slackware.
