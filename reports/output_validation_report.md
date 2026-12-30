# Relatório da saída (alto-falantes) — 2026-12-30

Antes = saída direta. Depois = filtro "Alto-falantes (graves e clareza)" ligado.

## 1. O que o alto-falante consegue reproduzir
Medido com o microfone interno, no volume que já estava (40%), com sinais baixos.
- **Abaixo de ~250 Hz quase nada sai.** Com a mesma entrada, 316 Hz chega ~32 dB abaixo de 800 Hz, e
  100–200 Hz ficam no nível do ruído.
- **Ressonância em ~1 kHz**, cerca de 5 dB acima das faixas de 1/3 de oitava vizinhas. É o timbre metálico.

Um reforço clássico em 90–160 Hz só gastaria headroom e excursão, por isso não foi usado.

## 2. Acústico: notas graves
Tons de 1 s a −8 dBFS com detecção síncrona. Valor = fundamental + harmônicas 2 a 7, em dBFS no microfone.

| Nota (Hz) | Antes | Depois | Diferença |
|---:|---:|---:|---:|
| 80 | -76.7 | -68.1 | +8.6 |
| 100 | -83.3 | -64.0 | +19.3 |
| 126 | -85.5 | -55.0 | +30.5 |
| 160 | -79.4 | -50.8 | +28.7 |
| 200 | -79.0 | -52.8 | +26.2 |
| 250 | -56.5 | -56.4 | +0.0 |
| 316 | -61.0 | -59.1 | +1.9 |
| 400 | -66.0 | -60.1 | +6.0 |
| 500 | -55.7 | -51.2 | +4.4 |

O ganho em 80–200 Hz vem de **harmônicas criadas pelo filtro**, não da nota fundamental, que este
alto-falante não reproduz. O ouvido associa essas harmônicas ao grave.

## 3. Acústico: médios e agudos
Varredura a −20 dBFS, em 1/3 de oitava:

| Hz | Antes (dB) | Depois (dB) | Diferença |
|---:|---:|---:|---:|
| 800 | -21.5 | -24.9 | -3.4 |
| 1000 | -17.4 | -23.9 | -6.5 |
| 1250 | -21.7 | -27.0 | -5.3 |
| 1600 | -27.0 | -29.9 | -2.9 |
| 2000 | -29.2 | -30.9 | -1.7 |
| 2500 | -33.4 | -34.1 | -0.7 |
| 3150 | -36.6 | -36.6 | +0.0 |
| 4000 | -42.0 | -41.9 | +0.1 |
| 6300 | -45.8 | -46.0 | -0.2 |
| 10000 | -39.1 | -39.0 | +0.1 |

A ressonância desce em relação ao resto. Os agudos ficam iguais em nível absoluto e, portanto, mais
presentes em relação aos médios.

## 4. Digital: clipping, distorção e estabilidade
Cadeia real em tempo real, capturada depois do processamento num sink nulo.

| Sinal | Pico antes | Pico depois | Amostras no teto digital | RMS antes | RMS depois |
|---|---:|---:|---:|---:|---:|
| musica sintetica (pico -0,1 dBFS) | -0.1 | -1.5 | 0 | -10.0 | -16.8 |
| ruido rosa (-14 dBFS RMS) | -0.2 | -1.7 | 0 | -14.0 | -15.2 |
| pior caso: quadrada 90 Hz a 0 dBFS | 0.0 | -1.5 | 0 | -0.0 | -11.1 |
| pior caso: seno 450 Hz a 0 dBFS | 0.0 | -1.5 | 0 | -3.0 | -4.5 |
| seno 1 kHz a -20 dBFS | -20.0 | -22.4 | 0 | -23.0 | -30.2 |

THD+N em 1 kHz: -80 dB

| Faixa (Hz) | Música: antes | depois | dif. | Ruído rosa: dif. |
|---|---:|---:|---:|---:|
| 20–80 | -11.6 | -43.8 | -32.2 | -35.5 |
| 80–150 | -16.8 | -32.1 | -15.3 | -10.6 |
| 150–300 | -22.9 | -20.7 | +2.3 | -0.4 |
| 300–700 | -26.5 | -19.7 | +6.8 | +3.5 |
| 700–1400 | -35.6 | -36.7 | -1.1 | -4.7 |
| 1400–3000 | -38.9 | -41.1 | -2.2 | -1.5 |
| 3000–6000 | -45.6 | -46.0 | -0.3 | -0.1 |
| 6000–16000 | -38.5 | -38.5 | -0.1 | +0.0 |

xruns novos: 0

- O resultado em tempo real difere −105 dB da simulação: não houve perdas nem estalos.
- O limitador só garante o teto de −1,5 dBFS; na simulação com música ele reduz em média menos de 0,3 dB.

## 5. Comportamento

| Teste | Resultado |
|---|---|
| Troca para a porta de fone | filtro sai sozinho; volta ao retornar para o alto-falante |
| Processo encerrado à força | áudio segue direto; filtro religa em segundos |
| `off` continua valendo depois de reiniciar o processo | sim |
| `revert.sh saida` | saída direta, microfone no mesmo processo |
| `revert.sh` | tudo removido, mixer ALSA igual ao backup |
| Microfone após tudo | plugin e configuração idênticos; −25 dB de ruído (`logs/output/mic-regressao.txt`) |

## 6. Limites
- O microfone interno fica no próprio chassi e não é calibrado. As **diferenças** antes/depois são confiáveis;
  a resposta absoluta que você ouve na sua posição pode ser outra.
- Nada foi medido em volume alto, nem ouvido por uma pessoa.
- A troca para fone foi simulada mudando a porta, sem um fone físico.
- O início automático no login não foi testado com um login real.
