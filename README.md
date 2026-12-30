# vaio-audio-fix

Redução do ruído da ventoinha no microfone interno do Positivo VAIO VJFE41F11X, em Slackware -current.
Tudo fica no `$HOME`: nada em `/etc`, nenhum pacote alterado.

| Hardware / software | |
|---|---|
| Áudio | Intel Sunrise Point-LP HD Audio, codec Realtek ALC256 (`snd_hda_intel`) |
| Pilha | PipeWire 1.6.11, WirePlumber 0.5.18, pipewire-pulse, kernel 6.18.44 |

## Resultado

| Medida (ruído ambiente, sem voz) | Bruto | Filtrado |
|---|---:|---:|
| RMS | −50 dBFS | −74 dBFS |
| Piso de ruído | −50 dBFS | −75 dBFS |
| Mudança no nível da voz | — | −0,3 a −0,6 dB |

Detalhes e limites em [reports/validation_report.md](reports/validation_report.md).

## O que foi encontrado
- **Microfone:** o ruído tem harmônicos de ~78 Hz (compatível com a ventoinha a ~4700 RPM), concentrados entre 250 e
  2000 Hz, dentro da faixa da voz. Um passa-alta sozinho não resolve. Os dois *Mic Boost* já estavam em 0 dB.
- **Saída:** sem defeito mensurável no caminho digital. `power_save` já era 0 e o resampler já é
  transparente, então **nada foi alterado**.

## O que foi feito
Nova fonte **"Microfone interno (sem ruído)"** (`vaio_mic_clean`):
média dos dois canais → passa-alta 80 Hz → RNNoise com supressão limitada a 24 dB.

- `src/`: plugin LADSPA pequeno sobre a `librnnoise` do Slackware, que não traz um pronto.
- O filtro é um processo separado, supervisionado por `daemon(1)` e iniciado por `~/.config/autostart`.
  Se falhar, o áudio normal continua.
- Atraso: 30 ms, mais o buffer do PipeWire. O microfone só abre quando algum programa grava.

## Uso
```sh
scripts/apply.sh           # instala e ativa
scripts/revert.sh          # volta ao estado original
scripts/benchmark_mic.py   # compara bruto e filtrado (10 s de silêncio)
scripts/validate.py /tmp/val /usr/share/sounds/alsa/Front_*.wav   # validação completa
```
O filtro é a fonte padrão enquanto você não escolher outra. Para alternar, use o seletor de entrada do
desktop ou `pactl set-default-source alsa_input.pci-0000_00_1f.3.analog-stereo` (bruto) / `vaio_mic_clean`.

Mais ou menos supressão: mude `Max Attenuation (dB)` em `configs/50-vaio-mic-rnnoise.conf` (0 a 60) e
rode `apply.sh`. Valores altos deixam o silêncio mais limpo e a voz um pouco menos natural.

## Limites
- Quando o ruído muda (ventoinha acelerando, por exemplo), o filtro pode levar alguns segundos para se adaptar.
- Um microfone no conector P2 usa a mesma entrada e também passa pelo filtro.

O backup original está em `backups/`. A parte pessoal (cookie do PulseAudio, estado do WirePlumber) e as
gravações ficam só nesta máquina, fora do git.
