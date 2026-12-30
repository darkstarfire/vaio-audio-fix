# Equalizador, amplificador, painel e bandeja (1.1.0)

30/12/2026, Positivo VAIO VJFE41F11X, PipeWire 1.6.11, WirePlumber 0.5.18, PyQt6 6.11, sessão Glove (Wayland).

## Resultado
- Quem não mexer em nada ouve o mesmo de antes: *Vaio Limpo* difere da cadeia 1.0.0 em −106 dB.
- Pico máximo de −1,5 dBFS e 0 amostras clipadas em 38 ajustes × 6 sinais extremos, com EQ e amplificador no máximo.
- 64 trocas de predefinição com música tocando: todas aplicadas, sem buracos e com 0 xruns novos no filtro.
- Na placa real, o som medido após o filtro bate com a simulação em 0,1 dB, ligado e desligado (tons a −62 dBFS).
- Painel e bandeja: 77 verificações na sessão isolada e 6 no menu real do Glove. Pacote: 35. Nenhuma falha.
- Só com o ícone: 53 a 58 MB de memória e 0% de CPU parado.

## Defeito antigo corrigido: notebook mudo
Se o próprio filtro fosse escolhido como saída padrão (era o caso neste computador), `vaio-saida off` ou plugar um fone
cortava **todo** o som: com `filter.smart.disabled`, o WirePlumber solta a saída do filtro. Agora ele fica sempre no
caminho e, desligado, fica neutro (diferença de −154 dB, 2 ms de atraso, limitador em 0 dBFS). O teste toca um tom e confere que ele
chega à placa nos seis casos: fone, desligado e ligado, com cada uma das duas saídas padrão.

## Arquitetura
`EQ do usuário → graves/harmônicas → correção, nivelador e amplificador → limitador`, no mesmo processo de antes.

- **EQ antes dos harmônicos:** o alto-falante quase não emite abaixo de 250 Hz. Assim, subir 62 ou 125 Hz reforça as
  harmônicas que sugerem o grave.
- **Plugin próprio em vez dos biquads do PipeWire:** cada controle desliza em cerca de 40 ms, para não estalar.
- **`vaio-saida` é a única fonte da verdade:** guarda os ajustes, aplica com `pw-cli set-param` e refaz tudo se o filtro
  cair. O painel só o chama. Valores fora da faixa ou arquivo estragado são saneados na leitura.
- **PyQt6:** já vem no Slackware e fala o protocolo de bandeja do KDE, que o Glove também usa. Sem ele, o terminal faz tudo.
- **Instância única:** trava do sistema (`flock`) e soquete em `$XDG_RUNTIME_DIR`. Abrir de novo traz a janela existente.
- **Microfone:** desligar zera a supressão do filtro (`Max Attenuation`), sem trocar a fonte nem cortar gravações.

## Predefinições e volume
"Alta" é música sintética a −0,1 dBFS de pico; "baixa", a mesma 14 dB abaixo. Volume percebido (ponderação K) em
relação a *Vaio Limpo* no alto-falante e ao som original no fone. O alto-falante em si não entra na conta.

| Saída | Predefinição | Preamp (dB) | Nivelador | Volume: música alta | música baixa | Diferença alta−baixa | Limitador |
|---|---|---:|---:|---:|---:|---:|---:|
| Alto-falantes | Vaio Limpo | 0.0 | 1:1 | +0.0 | +0.0 | 14.0 | 0.6 |
| Alto-falantes | Música | -5.0 | 1:1 | -2.0 | -2.0 | 14.0 | 0.0 |
| Alto-falantes | Voz | -3.8 | 1.5:1 | -5.5 | -0.9 | 9.3 | 0.0 |
| Alto-falantes | Filme | -3.0 | 2:1 | -3.0 | +3.9 | 7.0 | 0.0 |
| Alto-falantes | Noturno | -2.5 | 4:1 | -3.6 | +6.9 | 3.5 | 1.8 |
| Fone de ouvido | Música | -5.0 | 1:1 | -1.7 | -1.5 | 13.7 | 0.6 |
| Fone de ouvido | Voz | -3.8 | 1.5:1 | -8.9 | -4.2 | 9.3 | 0.0 |
| Fone de ouvido | Filme | -3.0 | 2:1 | -5.6 | +1.4 | 7.0 | 1.0 |
| Fone de ouvido | Noturno | -2.5 | 4:1 | -8.7 | +2.0 | 3.4 | 3.4 |
| Fone de ouvido | Fone de Ouvido | -2.5 | 1:1 | -1.4 | -1.1 | 13.8 | 0.6 |
| Fone de ouvido | Direto | 0.0 | 1:1 | -0.7 | -0.0 | 13.3 | 1.4 |

## Amplificador

| Amplificador | Volume ganho: música alta | música baixa | Limitador (música alta) | THD+N 1 kHz a −20 dBFS | 450 Hz a 0 dBFS |
|---:|---:|---:|---:|---:|---:|
| +0 dB | +0.0 | +0.0 | 0.6 dB | -85 dB | -67 dB |
| +3 dB | +2.2 | +3.0 | 3.6 dB | -85 dB | -67 dB |
| +6 dB | +3.5 | +6.0 | 6.6 dB | -85 dB | -67 dB |
| +9 dB | +4.7 | +9.0 | 9.6 dB | -85 dB | -67 dB |
| +12 dB | +5.8 | +12.0 | 12.6 dB | -85 dB | -67 dB |

Em música já no máximo, +12 dB rendem só +5,8 dB: o resto o limitador segura. Em som baixo, o ganho é inteiro.
No fone o máximo é +6 dB, para proteger o ouvido.

## Trocas sem estalo
Ruído acima de 5 kHz durante a troca, em relação ao som que toca: de −111 a −68 dB nas predefinições e no amplificador, e −62 dB
no pior caso possível (todas as bandas de −12 a +12 de uma vez).

## Microfone
Plugin e configuração idênticos ao backup. Na mesma gravação de 20 s, o resultado ao vivo e o do plugin do backup
coincidem segundo a segundo. Hoje a ventoinha estava mais forte (−31 dBFS, contra −50 na primeira medição): o piso caiu
24 dB, mas **só depois de uns 5 s** do início da gravação. É o tempo de adaptação já conhecido do RNNoise.

## Reversão
`revert.sh`, `revert.sh saida` e `revert.sh painel` testados na sessão isolada: nenhum arquivo ou processo restante, e os
ajustes do usuário são guardados em `backups/`. Se o microfone estava desligado, é religado antes de remover o controle.
Na sessão real, só a instalação foi executada.

## Depende de você
- **Ouvir as predefinições.** Foram definidas por medida e simulação, não de ouvido.
- **Fone de verdade no P2:** a troca foi testada simulando a porta.
- **Ver a janela no Glove:** foi testada e fotografada numa tela virtual (X11), com fonte e tema de lá.
- **KDE, X11 e outros ambientes:** a bandeja usa o protocolo padrão, mas só o Glove foi testado de verdade.
- **Ícone depois de um login real**, e `installpkg` como root.
- Usar +9 a +12 dB por muito tempo aquece mais o alto-falante. O pico é limitado; a potência média sobe.

## Repetir
`scripts/validate_eq.py /tmp/eq` (~40 s, sem som) e `scripts/validate_painel.py /tmp/img` (~60 s, sessão isolada).
Registros em `logs/eq/`.
