# Relatório de validação — 2026-12-29

## 1. Microfone ao vivo: bruto × filtrado
Gravados **ao mesmo tempo**, portanto com o mesmo ruído da ventoinha. Três repetições de 9 s:

| Repetição | RMS bruto | RMS filtrado | Diferença | Piso p10 bruto | Piso p10 filtrado | Diferença |
|---|---:|---:|---:|---:|---:|---:|
| 1 | -50.0 | -74.1 | -24.1 | -50.7 | -74.9 | -24.2 |
| 2 | -49.7 | -73.7 | -24.0 | -50.1 | -74.6 | -24.5 |
| 3 | -49.7 | -74.1 | -24.4 | -50.2 | -74.5 | -24.4 |

Por faixa (repetição 3):

| Medida | Bruto | Filtrado | Diferença |
|---|---:|---:|---:|
| RMS (dBFS) | -49.7 | -74.1 | -24.4 |
| Pico (dBFS) | -37.9 | -61.2 | -23.2 |
| Piso de ruído p10 (dBFS) | -50.2 | -74.5 | -24.4 |
| 20–80 Hz (dBFS) | -67.7 | -99.4 | -31.7 |
| 80–250 Hz (dBFS) | -66.0 | -92.7 | -26.7 |
| 250–500 Hz (dBFS) | -54.4 | -78.0 | -23.6 |
| 500–1000 Hz (dBFS) | -53.0 | -77.6 | -24.6 |
| 1000–2000 Hz (dBFS) | -58.4 | -83.8 | -25.4 |
| 2000–4000 Hz (dBFS) | -69.6 | -95.8 | -26.2 |
| 4000–8000 Hz (dBFS) | -84.9 | -104.6 | -19.7 |
| 8000–20000 Hz (dBFS) | -80.8 | -93.6 | -12.7 |

Valores em dBFS. Piso = percentil 10 do RMS em janelas de 50 ms.

**Pior caso observado.** Numa quarta gravação (`logs/after/validation.json`) o ruído caía de
nível aos poucos e tinha tons espalhados entre 516 e 574 Hz, provavelmente a ventoinha mudando de rotação.
O piso caiu 23 dB, mas o RMS só 11 dB. O filtro reduziu de 7 a 15 dB nos primeiros ~5 s e
chegou a ~22 dB depois.

## 2. Voz com ruído, pela cadeia real
Voz (amostras humanas do alsa-utils + espeak-ng pt-BR) somada ao ruído real gravado, tocada num sink
nulo e processada em tempo real por uma cópia da cadeia.

| SNR de entrada | SI-SDR antes | SI-SDR depois | Ganho aplicado à voz | Ruído nas pausas antes | depois |
|---:|---:|---:|---:|---:|---:|
| 5 dB | 4.9 | 11.4 | -0.59 dB | -48.4 | -72.5 |
| 15 dB | 14.9 | 15.3 | -0.27 dB | -48.4 | -72.5 |

A voz não fica muda nem perde nível. Com SNR de 5 dB a fidelidade sobe 6,5 dB. Com 15 dB quase não muda
(+0,4 dB): ali o ganho está no silêncio entre as falas.

## 3. Saída
- Tom de 1 kHz em sink nulo: nível 0,00 dB, THD+N −155 dB, sem falhas em 5,5 s.
- Resampler 44,1→48 kHz na qualidade padrão (4): resíduo −144 dB; 19 kHz com −0,6 dB.
- `power_save=0`, 48 kHz, quantum 1024. Mixer: Master −23 dB, Speaker 0 dB, sem ganho acima de 0 dB.
- xruns novos: 0. O filtro usa ~3% do tempo de cada ciclo (`logs/after/pw-top.txt`).

**Não medido:** o som acústico dos alto-falantes e do fone. Os testes cobrem só o caminho digital.

## 4. Instalação
Testados: apply, revert (mixer ALSA idêntico ao backup), reapply, segunda execução sem duplicar e
religamento automático após o processo ser encerrado. Não testado: um novo login de verdade. A leitura de
`~/.config/autostart` pelo Glove foi confirmada no código-fonte.

---
Saída (alto-falantes): ver [output_validation_report.md](output_validation_report.md).
