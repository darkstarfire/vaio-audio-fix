# Instalação no sistema todo e pacote Slackware — 2026-12-30

> As seções 1 a 5 são da versão 1.0.0, com as mudanças posteriores indicadas. A 1.1.0 está na seção 6. Equalizador,
> painel e bandeja: [eq_panel_report.md](eq_panel_report.md).

**Conclusão: é viável e seguro neste notebook.** O pacote `vaio-audio-fix` 1.0.0 instala, funciona para um
usuário sem configuração e é removido sem sobras, em simulação. Falta instalá-lo de fato, como root, e
fazer um login.

## 1. Como funciona no sistema

| Item | Local | Por quê |
|---|---|---|
| Plugins | `/usr/lib64/ladspa/` | caminho de busca padrão do PipeWire |
| Configuração de fábrica | `/usr/share/pipewire/vaio-{mic,output}.conf` | arquivos próprios; nenhum do pacote `pipewire` é alterado |
| Ajustes locais | `/etc/pipewire/` ou `~/.config/pipewire/` | têm prioridade e o pacote nunca escreve neles |
| Comandos | `/usr/bin/vaio-saida`, `/usr/bin/vaio-mic-start` | |
| Início | `/etc/xdg/autostart/vaio-{mic,output}.desktop` | mesmo mecanismo do `pipewire.desktop` do Slackware |

Cada usuário tem os próprios processos, como já ocorre com o PipeWire. Nada roda como root.

**Alternativas descartadas**
- `/etc/pipewire/pipewire.conf.d/`: o filtro rodaria dentro do daemon de áudio de todos, em qualquer hardware.
- `filter-chain.conf.d/` do sistema: mudaria o `filter-chain.conf` de quem já o usa.
- Serviço do systemd: o Slackware não usa systemd.
- `rc.d`: roda como root e antes de existir sessão.

## 2. Riscos e como foram tratados

| Risco | Tratamento |
|---|---|
| Outro notebook com o mesmo nome de placa (`pci-0000_00_1f.3` é comum em Intel) | só inicia se o DMI disser `VJFE41F11X` |
| Instância dupla com a instalação por usuário | mesmos nomes de `.desktop`: o de `~/.config/autostart` substitui o do sistema |
| Autostart repetido (o Glove faz isso se o compositor reinicia) | nome único no `daemon(1)` e checagem do nó |
| PipeWire sobe depois | espera de 60 s ou mais |
| PulseAudio no lugar do PipeWire | saída desiste na hora; microfone desiste após ~60 s; nada muda |
| Atualização do Slackware | não há arquivo em comum com outro pacote |
| Nova versão do WirePlumber/PipeWire mudar os *smart filters* | sem o filtro, o som sai direto. **Reteste após atualizações grandes** |
| Nova `librnnoise` incompatível | recompilar o pacote |

O `doinst.sh`, incluído na 1.1.0, só atualiza os caches do menu e dos ícones. Os `.desktop` não usam `.new` de propósito, pois o
`removepkg` deixaria para trás os arquivos renomeados. O `pipewire.desktop` do Slackware segue o mesmo padrão.
**Consequência:** edições em `/etc/xdg/autostart/vaio-*.desktop` se perdem na atualização. Para desativar,
use a cópia em `~/.config/autostart` com `Hidden=true`.

## 3. Testes
`packaging/slackware/test-package.sh` usa `installpkg`, `upgradepkg` e `removepkg` reais sobre overlays num
*user namespace*: o sistema não é alterado. Saída completa em `logs/packaging/`.

| Teste | Resultado |
|---|---|
| Dono, permissões, caminhos pessoais, colisão com outros pacotes | ok |
| Sintaxe de sh, Python, SPA-JSON, `.desktop` e `slack-desc` | ok |
| Usuário novo, PipeWire iniciado 5 s **depois** do autostart, autostart repetido | 1 instância de cada, microfone filtrado como padrão |
| Cópia em `~/.config` | tem prioridade |
| PulseAudio de verdade no lugar do PipeWire (só a saída) | desiste sem erro, nenhum processo |
| Outro hardware (DMI trocado) | nada inicia |
| `upgradepkg --reinstall`, `removepkg` | ok, sem sobras; arquivo em `/etc/pipewire` preservado |
| Filtros **do pacote** no hardware e PipeWire reais | ruído −24 dB, saída ligada, 0 xruns |
| Instalação por usuário restaurada depois | ruído −24 dB, 0 xruns |

## 4. Seguro agora × exige teste manual

**Seguro automatizar:** gerar e testar o pacote, instalar e remover.

**Exige você:**
- `installpkg` como root no sistema real e um login em seguida
- login no KDE (X11 e Wayland): deve funcionar pela regra XDG, mas só o código do Glove foi conferido
- dois usuários com sessões abertas ao mesmo tempo
- máquina limpa com Slackware -current

## 5. Pendências
- **Licença:** resolvida na 1.1.0 com o arquivo `LICENSE` (MIT, como os plugins já declaravam).
- **Repositório privado:** o `slack-desc` aponta para ele; outros usuários não conseguem abrir.
- **Alcance:** só o VJFE41F11X foi medido. Outros modelos VJFE podem ter alto-falantes diferentes.

## 6. Pacote 1.1.0
**O que mudou no empacotamento**

| Item | Agora |
|---|---|
| SlackBuild | `set -eu`, caminhos entre aspas, `chmod -R u+w,go-w,a+rX-st`, `chown root:root` |
| `SLKCFLAGS` | `-O2 -march=x86-64 -mtune=generic -fPIC`, as opções com que o Slackware -current compila |
| `doinst.sh` | menu e cache de ícones, só se a ferramenta existir e, nos ícones, só se já houver cache |
| `/usr/doc` | licença, SlackBuild e relatórios na árvore do repositório, para os links do README funcionarem |

**Testes** (46 verificações, 0 falhas; saída em `logs/packaging/test-isolado-1.1.0.txt`). Além dos da seção 3:
- pacote gerado a partir só dos arquivos do git, sem variáveis herdadas e com `umask 077`
- `doinst.sh` duas vezes seguidas, com e sem as ferramentas, com e sem cache de ícones
- `installpkg --root`, permissões, régua do `slack-desc`, documentação e ausência de restos de build
- painel e predefinições usando os filtros do pacote

O modo `real` do teste (filtros do pacote na placa de verdade) só foi executado na 1.0.0.

**Escolhas que fogem do SlackBuilds.org**
- O código-fonte está no mesmo repositório, então o SlackBuild compila a cópia local em vez de um `.tar.gz` baixado.
- Não há arquivo `.info`. O SlackBuilds.org aceita só a versão estável do Slackware e exige download público; este
  projeto é para o -current e o repositório é privado.
