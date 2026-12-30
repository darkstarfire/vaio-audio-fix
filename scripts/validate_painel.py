#!/usr/bin/env python3
"""Testa EQ, painel, bandeja, instalacao e reversao numa sessao isolada: HOME, PipeWire, D-Bus e tela
proprios, sem acesso a placa de som. Uso: validate_painel.py [PASTA]   (PASTA recebe as imagens da janela)"""
import json, os, re, shutil, signal, subprocess, sys, tempfile, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); SINK = 'alsa_output.pci-0000_00_1f.3.analog-stereo'; FAILS = 0

def ok(name, got, want=True):
    global FAILS; good = got == want; FAILS += not good
    print(('ok     ' if good else 'FALHA  ') + name + ('' if good else f': obtido {got!r}, esperado {want!r}'), flush=True)
def sh(*a, **k): return subprocess.run(a, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60, **k)
def until(f, t=8):
    e = time.monotonic() + t
    while time.monotonic() < e:
        try:
            if r := f(): return r
        except (ValueError, KeyError, TypeError, subprocess.SubprocessError): pass
        time.sleep(.1)
    return False

def inner(shots):
    H = os.environ['HOME']; B = f'{H}/.local/bin'; C = f'{H}/.config'; W = os.path.dirname(H); ps = []
    def bg(*a, **k): p = subprocess.Popen(a, stdin=subprocess.DEVNULL, stdout=open(f'{W}/{os.path.basename(a[0])}.log', 'a'), stderr=subprocess.STDOUT, **k); ps.append(p); return p
    for d in (f'{C}/pipewire/pipewire.conf.d', f'{C}/wireplumber/wireplumber.conf.d', os.environ['XDG_RUNTIME_DIR'] + '/pulse', f'{W}/bin'): os.makedirs(d, exist_ok=True)
    node = lambda n, c: '{ factory = adapter args = { factory.name = support.null-audio-sink media.class = %s object.linger = true audio.position = [ FL FR ] node.name = "%s" priority.session = 1000 } }' % (c, n)
    open(f'{C}/pipewire/pipewire.conf.d/falso.conf', 'w').write(f'context.objects = [ {node(SINK, "Audio/Sink")} {node(SINK.replace("output", "input"), "Audio/Source/Virtual")} ]')
    open(f'{C}/wireplumber/wireplumber.conf.d/x.conf', 'w').write('wireplumber.profiles = { main = { monitor.alsa = disabled monitor.alsa-midi = disabled monitor.bluez = disabled monitor.bluez-midi = disabled monitor.v4l2 = disabled monitor.libcamera = disabled } }')
    # os sinks falsos nao tem portas: este pw-dump acrescenta a que o teste escolher
    port = lambda p: open(f'{W}/porta', 'w').write(p)
    open(f'{W}/bin/pw-dump', 'w').write(f'''#!/usr/bin/python3
import json, subprocess
o = json.loads(subprocess.run(['/usr/bin/pw-dump'], capture_output=True, text=True).stdout or '[]')
for x in o:
    p = (x.get('info') or {{}}).get('props') or {{}}
    if p.get('node.name') == '{SINK}': p['device.id'] = 99999
print(json.dumps(o + [dict(id=99999, info=dict(props={{}}, params=dict(Route=[dict(name=open('{W}/porta').read(), direction='Output')])))]))
'''); os.chmod(f'{W}/bin/pw-dump', 0o755); os.environ['PATH'] = f'{W}/bin:' + os.environ['PATH']; port('analog-output-speaker')
    bg('Xvfb', ':77', '-screen', '0', '1280x1000x24', '-nolisten', 'tcp'); bg('pipewire'); time.sleep(.5); bg('wireplumber'); bg('pipewire-pulse')
    until(lambda: SINK in sh('pactl', 'list', 'short', 'sinks').stdout); V = f'{B}/vaio-saida'; P = f'{B}/vaio-painel'
    before = sorted(os.path.join(d, f) for d, _, fs in os.walk(H) for f in fs if '/state/' not in d and 'pulse' not in d)
    js = lambda: json.loads(sh(V, 'status', '--json').stdout); run = lambda *a: sh(V, *a)
    def ctl():
        sys.path.insert(0, f'{ROOT}/scripts'); from outputlib import script
        return script('vaio-saida').look()
    try:
        host(bg)
        r = sh(f'{ROOT}/scripts/apply.sh'); ok('apply.sh instala tudo', r.returncode, 0)
        if r.returncode: print(r.stdout, r.stderr); return
        print('       ' + r.stdout.strip().replace('\n', '\n       ')); sh(f'{ROOT}/scripts/apply.sh')
        n = lambda: len([p for p in os.listdir('/proc') if p.isdigit() and 'vaio-painel' in open(f'/proc/{p}/cmdline').read() and H in open(f'/proc/{p}/cmdline').read()])
        ok('apply.sh de novo: 1 painel', n(), 1); ok('nada instalado aponta para fora do HOME de teste', '@' in open(f'{C}/autostart/vaio-painel.desktop').read(), False)

        def heard():
            """toca um tom no caminho normal e le o que chega a placa: sem som em nenhum caso e regressao grave"""
            tone = f'{H}/tom.wav'; os.path.exists(tone) or sh('ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=1000:r=48000:d=3', '-af', 'volume=12dB', '-ac', '2', tone)
            for sink in (SINK, 'vaio_speaker'):
                sh('pactl', 'set-default-sink', sink); time.sleep(.4); q = subprocess.Popen(['pw-play', tone]); time.sleep(.5); r = subprocess.Popen(['timeout', '1.2', 'pw-record', '--raw', '-P', '{ node.name = ouvido node.autoconnect = false }', '--format', 'f32', '--channels', '2', f'{H}/o.raw'])
                until(lambda: sh('pw-link', f'{SINK}:monitor_FL', 'ouvido:input_FL').returncode == 0, 1); r.wait(); q.terminate(); q.wait(); import array; a = array.array('f'); a.frombytes((lambda b: b[:len(b) // 4 * 4])(open(f'{H}/o.raw', 'rb').read())); p = max(a[::2], default=0)
                ok(f'ha som na placa (saida padrao: {sink.split(".")[0]}; {js()["saida"]}, {"ligado" if js()["ligado"] else "desligado"})', p > .1)
            sh('pactl', 'set-default-sink', SINK); os.remove(f'{H}/o.raw'); os.remove(tone)
        # ---- terminal ----
        ok('comeca no padrao, ligado', (js()['preset'], js()['amp'], js()['ligado']), ('padrao', 0, True))
        for k in ('musica', 'voz', 'filme', 'noturno', 'padrao'): run('preset', k); ok(f'preset {k} chega ao filtro', [round(ctl()['saida'][1][f'eq:{b}'], 2) for b in ('62 Hz', '2 kHz')], [js()['bandas'][i] for i in (0, 5)])
        ok('preset de fone recusado no alto-falante', run('preset', 'fone').returncode, 1); ok('amplificador acima do limite recusado', run('amp', '13').returncode, 1); ok('banda acima do limite recusada', run('eq', *['13'] * 8).returncode, 1)
        run('eq', '3', '2', '1', '0', '0', '1', '2', '3'); ok('EQ manual', (js()['preset'], js()['bandas']), ('manual', [3, 2, 1, 0, 0, 1, 2, 3]))
        run('salvar', 'Minha sala'); run('preset', 'padrao'); run('preset', 'Minha sala'); ok('salva e reaplica um ajuste com nome', (js()['preset'], js()['bandas'][0]), ('meu:Minha sala', 3))
        run('amp', '9'); ok('amplificador chega ao filtro', ctl()['saida'][1]['tone:Amplifier (dB)'], 9)
        port('analog-output-headphones'); run('preset', 'fone'); d = ctl()['saida'][1]; ok('no fone: ajuste proprio, sem correcao do alto-falante nem o amplificador dele', (js()['preset'], d['bass:Correction'], d['tone:Correction'], d['tone:Amplifier (dB)'], js()['ligado']), ('fone', 0, 0, 0, True))
        run('resetar'); ok('fone volta a "direto": neutro', (js()['preset'], js()['ligado'], ctl()['saida'][1]['eq:62 Hz']), ('direto', False, 0)); heard()
        port('analog-output-speaker'); run('status'); sh(V, 'amp', '9'); ok('de volta ao alto-falante, o ajuste dele retorna', (js()['preset'], js()['amp'], ctl()['saida'][1]['tone:Correction']), ('meu:Minha sala', 9, 1))
        run('off'); d = ctl()['saida'][1]; ok('off: neutro, limitador em 0 dBFS', (js()['ligado'], d['tone:Correction'], d['tone:Amplifier (dB)'], d['eq:62 Hz'], d['lim:Ceiling (dB)']), (False, 0, 0, 0, 0))
        heard(); run('on'); ok('on: ajuste volta', ctl()['saida'][1]['eq:62 Hz'], 3); heard()
        run('mic', 'off'); ok('microfone: reducao desligada', (js()['mic_ligado'], ctl()['mic'][1]['nr:Max Attenuation (dB)']), (False, 0))
        run('reiniciar'); ok('reiniciar filtros mantem ajuste e microfone desligado', (until(lambda: js()['carregado'] and js()['mic_carregado']), js()['bandas'][0], ctl()['saida'][1]['eq:62 Hz'], js()['mic_ligado']), (True, 3, 3, False))
        run('mic', 'on'); ok('microfone: volta a 24 dB', ctl()['mic'][1]['nr:Max Attenuation (dB)'], 24)
        old = ctl()['saida'][0]; sh('pkill', '-9', '-f', '-U', str(os.getuid()), '^/usr/bin/pipewire -c vaio-output.conf') if os.environ.get('VAIO_ISOLADO') else None
        ok('filtro morto volta sozinho com o ajuste', until(lambda: (x := ctl()['saida']) and x[0] != old and x[1]['eq:62 Hz'] == 3 and js()['ligado'], 15))
        good = open(f'{C}/vaio-audio/ajustes.json').read()
        for bad in ('{', '[]', '{"alto-falante":{"preset":["x"],"amp":"NaN"}}', '{"alto-falante":{"preset":"manual","amp":900,"bandas":[99,"a",null,1e999,0,0,0,0],"nivelador":-5}}'):
            open(f'{C}/vaio-audio/ajustes.json', 'w').write(bad); s = js(); ok(f'arquivo de ajustes invalido nao passa da faixa: {bad[:34]}', s['amp'] <= 12 and all(abs(x) <= 12 for x in s['bandas']) and 1 <= s['nivelador'] <= 6)
        open(f'{C}/vaio-audio/ajustes.json', 'w').write(good)
        qs = [subprocess.Popen([V, 'salvar', f'p{i}'], stdout=subprocess.DEVNULL) for i in range(8)]; [q.wait() for q in qs]
        ok('8 gravacoes ao mesmo tempo: nenhuma se perde', sum(f'p{i}' in json.load(open(f'{C}/vaio-audio/ajustes.json'))['meus'] for i in range(8)), 8)
        for i in range(8): run('apagar', f'p{i}')
        run('resetar')

        # ---- bandeja e instancia unica ----
        st = lambda: json.loads(sh(P, '--estado').stdout); ok('painel ativo, com icone na bandeja e sem janela', (until(lambda: st()['bandeja']), st()['janela']), (True, False)); sh(P, '--sair'); bg(P, '--bandeja'); until(lambda: st()['bandeja']); pid = st()['pid']
        qs = [subprocess.Popen([P] + a, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for a in ([], [], ['--bandeja'], [], ['--bandeja'])]; rc = [q.wait(20) for q in qs]
        ok('5 aberturas simultaneas: mesma instancia, 1 processo, 1 icone', (rc, st()['pid'], n(), len(tray('itens'))), ([0] * 5, pid, 1, 1)); ok('e a janela abriu', st()['janela'])
        L = tray('menu'); print('       menu: ' + ' | '.join(x for x in L if x))
        for item, chk, want in (('Noturno', lambda: js()['preset'], 'noturno'), ('+6 dB', lambda: js()['amp'], 6), ('Processamento da saída', lambda: js()['desligado_por_voce'], True), ('Processamento da saída', lambda: js()['ligado'], True),
                                ('Redução de ruído do microfone', lambda: js()['mic_ligado'], False), ('Redução de ruído do microfone', lambda: js()['mic_ligado'], True)):
            tray('clique', item); ok(f'menu: {item} -> {want}', until(lambda: chk() == want))
        run('preset', 'voz'); ok('mudanca no terminal aparece no painel e no menu', until(lambda: st()['audio']['preset'] == 'voz' and tray('marcado', 'Voz')))
        old = ctl()['saida'][0]; tray('clique', 'Reiniciar filtros'); ok('menu: Reiniciar filtros', until(lambda: (x := ctl()['saida']) and x[0] != old and x[1]['eq:62 Hz'] == -8 and st()['audio']['ligado'], 20))
        tray('clique', 'Sair'); ok('menu: Sair encerra e tira o icone', until(lambda: n() == 0 and not tray('itens'))); ok('filtros continuam sem o painel', js()['ligado']); ok('--estado sem painel', sh(P, '--estado').returncode, 1)
        for s in (signal.SIGTERM, signal.SIGKILL):
            q = subprocess.Popen([P, '--bandeja'], stderr=subprocess.PIPE); until(lambda: st()['bandeja']); subs = lambda: sum(1 for p in os.listdir('/proc') if p.isdigit() and open(f'/proc/{p}/stat').read().split(')')[-1].split()[1] == str(q.pid)) if q.poll() is None else 0
            q.send_signal(s); q.wait(10)
            if s == signal.SIGTERM: ok('SIGTERM: saida limpa', (q.returncode, q.stderr.read().decode(), os.path.exists(os.environ['XDG_RUNTIME_DIR'] + '/vaio-painel.sock')), (0, '', False))
        q = bg(P, '--bandeja'); ok('depois de morto a forca, abre de novo', until(lambda: st()['bandeja'])); time.sleep(1); m = int(re.search(r'VmRSS:\s+(\d+)', open(f'/proc/{q.pid}/status').read())[1]) // 1024
        t0 = sum(map(int, open(f'/proc/{q.pid}/stat').read().split(')')[-1].split()[11:13])); time.sleep(5); t1 = sum(map(int, open(f'/proc/{q.pid}/stat').read().split(')')[-1].split()[11:13])); print(f'       so com o icone: {m} MB, {(t1 - t0) / 5:.1f}% de CPU'); sh(P, '--sair'); q.wait(10)
        run('resetar'); r = sh(sys.executable, __file__, '--janela', shots, env=dict(os.environ, PAINEL=P)); print(r.stdout, end=''); print(r.stderr, end='')
        global FAILS; FAILS += r.returncode if r.returncode >= 0 else 1; ok('teste da janela terminou', r.returncode >= 0)

        # ---- reversao ----
        sh('setsid', '-f', P, '--bandeja', stdout=None) if False else subprocess.Popen([P, '--bandeja'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); until(lambda: st()['bandeja'])
        r = sh(f'{ROOT}/scripts/revert.sh', 'painel'); ok('revert.sh painel: so o painel sai', (r.returncode, n(), js()['ligado'], os.path.exists(P)), (0, 0, True, False))
        sh(f'{ROOT}/scripts/apply.sh', 'painel'); run('preset', 'musica'); run('mic', 'off'); keep = set(os.listdir(f'{ROOT}/backups'))
        r = sh(f'{ROOT}/scripts/revert.sh', 'saida'); ok('revert.sh saida: saida e painel saem, microfone fica ligado', (r.returncode, n(), bool(ctl()['saida']), ctl()['mic'][1]['nr:Max Attenuation (dB)']), (0, 0, False, 24))
        new = [f'{ROOT}/backups/{x}' for x in set(os.listdir(f'{ROOT}/backups')) - keep]; ok('ajustes guardados em backups/', [json.load(open(x))['alto-falante']['preset'] for x in new], ['musica']); [os.remove(x) for x in new]
        sh(f'{ROOT}/scripts/apply.sh'); ok('reaplicar comeca limpo', (js()['preset'], js()['ligado']), ('padrao', True)); r = sh(f'{ROOT}/scripts/revert.sh')
        after = sorted(os.path.join(d, f) for d, _, fs in os.walk(H) for f in fs if '/state/' not in d and 'pulse' not in d); left = [x for x in after if x not in before]
        ok('revert.sh completo: nenhum arquivo nem processo restante', (left, n(), ctl()['saida'], ctl()['mic']), ([], 0, None, None)); ok('sink padrao de volta a placa', sh('pactl', 'get-default-sink').stdout.strip(), SINK)
        [os.remove(f'{ROOT}/backups/{x}') for x in set(os.listdir(f'{ROOT}/backups')) - keep]
    finally:
        if os.path.exists(f'{W}/vaio-painel.log') and (e := open(f'{W}/vaio-painel.log').read()): print('--- saida do painel:\n' + e); ok('painel sem mensagens de erro', False)
        if os.path.exists(P): sh(P, '--sair')
        for x in ('vaio-output', 'vaio-mic'): sh('daemon', f'--pidfiles={H}/.run', f'--name={x}', '--stop')
        for p in reversed(ps): p.terminate()
        for p in ps:
            try: p.wait(5)
            except subprocess.TimeoutExpired: p.kill()

# ---- bandeja falsa: um StatusNotifierWatcher minimo, e um cliente do menu ----
def host(bg): bg(sys.executable, __file__, '--host'); until(lambda: 'true' in sh('dbus-send', '--session', '--print-reply', '--dest=org.freedesktop.DBus', '/', 'org.freedesktop.DBus.NameHasOwner', 'string:org.kde.StatusNotifierWatcher').stdout)
def serve():
    import dbus, dbus.service, dbus.mainloop.glib; from gi.repository import GLib
    dbus.mainloop.glib.DBusGMainLoop(set_as_default=True); b = dbus.SessionBus(); N = 'org.kde.StatusNotifierWatcher'; items = []
    class W(dbus.service.Object):
        @dbus.service.method(N, in_signature='s', sender_keyword='s')
        def RegisterStatusNotifierItem(self, x, s=None): items.append(x if x.startswith(':') or '.' in x else s)
        @dbus.service.method('org.freedesktop.DBus.Properties', in_signature='ss', out_signature='v')
        def Get(self, i, k): return {'IsStatusNotifierHostRegistered': True, 'ProtocolVersion': 0, 'RegisteredStatusNotifierItems': dbus.Array(items, signature='s')}[k]
    b.watch_name_owner; b.add_signal_receiver(lambda n, o, w: w or [items.remove(x) for x in items[:] if x == n], 'NameOwnerChanged', 'org.freedesktop.DBus')
    name = dbus.service.BusName(N, b); w = W(b, '/StatusNotifierWatcher'); GLib.MainLoop().run()  # noqa: F841
def tray(cmd, label=None):
    import dbus; b = dbus.SessionBus(private=True)
    try:
        it = [str(x) for x in b.get_object('org.kde.StatusNotifierWatcher', '/StatusNotifierWatcher').Get('org.kde.StatusNotifierWatcher', 'RegisteredStatusNotifierItems', dbus_interface='org.freedesktop.DBus.Properties')]
        if cmd == 'itens': return it
        n = it[0].split('/')[0]; o = b.get_object(n, '/StatusNotifierItem'); m = dbus.Interface(b.get_object(n, o.Get('org.kde.StatusNotifierItem', 'Menu', dbus_interface='org.freedesktop.DBus.Properties')), 'com.canonical.dbusmenu')
        def walk(n):
            yield n
            for c in n[2]: yield from walk(c)
        for _ in range(2): nodes = [(int(n[0]), str(n[1].get('label', '')).replace('_', ''), n[1]) for n in walk(m.GetLayout(0, -1, [])[1])]; [m.AboutToShow(i) for i, l, p in nodes if p.get('children-display')]
        if cmd == 'menu': return [l for _, l, _ in nodes]
        i, _, p = next(n for n in nodes if n[1] == label)
        if cmd == 'marcado': return p.get('toggle-state') == 1
        m.Event(i, 'clicked', dbus.String('', variant_level=1), dbus.UInt32(0))
    finally: b.close()

def window(shots):
    """a janela por dentro: widgets de verdade, eventos de mouse e teclado do Qt"""
    import importlib.machinery, importlib.util; sys.argv = ['vaio-painel']
    s = importlib.util.spec_from_loader('painel', importlib.machinery.SourceFileLoader('painel', os.environ['PAINEL'])); G = importlib.util.module_from_spec(s); s.loader.exec_module(G)
    from PyQt6.QtCore import QPoint, QPointF, QEvent, Qt; from PyQt6.QtTest import QTest; from PyQt6.QtGui import QMouseEvent, QPalette, QColor; from PyQt6.QtWidgets import QApplication, QLabel, QAbstractButton
    os.makedirs(shots, exist_ok=True); a = G.App(); a.open(); w = a.win; V = G.V
    def idle(f=lambda: True, t=6):
        e = time.monotonic() + t
        while time.monotonic() < e:
            QTest.qWait(50)
            if not a.audio.pending() and not w.send_eq.isActive() and not w.send_amp.isActive() and f(): return True
        return False
    def drag(s, v0, v1):
        up = s.upright(); at = lambda v: QPointF(s.width() / 2, s.pos_of(v)) if up else QPointF(s.pos_of(v), s.height() / 2); L = Qt.MouseButton.LeftButton
        ev = lambda t, v, b: QApplication.sendEvent(s, QMouseEvent(t, at(v), s.mapToGlobal(at(v)), b, L if t != QEvent.Type.MouseButtonRelease else Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier))
        ev(QEvent.Type.MouseButtonPress, v0, L); n = 40
        for i in range(n + 1): ev(QEvent.Type.MouseMove, round(v0 + (v1 - v0) * i / n), Qt.MouseButton.NoButton); QTest.qWait(8)
        ev(QEvent.Type.MouseButtonRelease, v1, L)
    ok('janela: le o estado', idle(lambda: w.tiles and w.tiles['padrao'].isChecked())); shot = lambda n: (QTest.qWait(150), w.grab().save(f'{shots}/{n}.png'))
    ctl = lambda: V.look()['saida'][1]
    QTest.mouseClick(w.tiles['musica'], Qt.MouseButton.LeftButton); idle(lambda: w.eq[0].value() == 10); ok('janela: clicar em Música aplica e move as bandas', (round(ctl()['eq:62 Hz'], 2), w.eq[0].value()), (5, 10)); shot('claro')
    drag(w.eq[3], 0, 12); idle(lambda: a.st['preset'] == 'manual'); ok('janela: arrastar 500 Hz ate +6 vira Manual', (round(ctl()['eq:500 Hz'], 2), w.eqv[3].text(), w.tiles['manual'].isChecked()), (6, '+6', True))
    drag(w.amp, 0, 18); idle(lambda: a.st['amp'] == 9); ok('janela: amplificador em +9 com aviso', (ctl()['tone:Amplifier (dB)'], w.lb_amp.text(), 'comprimido' in w.tip.text()), (9, '+9 dB', True)); shot('amplificador')
    QTest.keyClick(w.amp, Qt.Key.Key_Left); idle(lambda: a.st['amp'] == 8.5); ok('janela: teclado (seta) no amplificador', ctl()['tone:Amplifier (dB)'], 8.5); QTest.mouseDClick(w.eq[3], Qt.MouseButton.LeftButton, pos=QPoint(17, 20)); idle(lambda: a.st['bandas'][3] == 0); ok('janela: duplo clique zera a banda', ctl()['eq:500 Hz'], 0)
    w.save('Cozinha'); idle(lambda: 'meu:Cozinha' in w.tiles); ok('janela: salvar como', (a.st['preset'], w.b_del.isVisible()), ('meu:Cozinha', True)); shot('ajuste-salvo')
    w.save('Música'); idle(lambda: w.msg.text()); ok('janela: nome repetido e recusado com aviso', 'ja e uma' in w.msg.text())
    QTest.mouseClick(w.sw_out, Qt.MouseButton.LeftButton); idle(lambda: a.st['desligado_por_voce']); ok('janela: desligar a saida trava os controles', (a.st['ligado'], w.amp.isEnabled(), w.sw_out.isEnabled()), (False, False, True)); shot('desligado')
    QTest.mouseClick(w.sw_out, Qt.MouseButton.LeftButton); idle(lambda: a.st['ligado']); QTest.mouseClick(w.sw_mic, Qt.MouseButton.LeftButton); idle(lambda: not a.st['mic_ligado']); ok('janela: microfone', a.st['mic_ligado'], False); QTest.mouseClick(w.sw_mic, Qt.MouseButton.LeftButton); idle(lambda: a.st['mic_ligado'])
    QTest.mouseClick(w.b_reset, Qt.MouseButton.LeftButton); idle(lambda: a.st['preset'] == 'padrao'); ok('janela: voltar ao padrao', (a.st['amp'], w.amp.value(), sum(x.value() for x in w.eq)), (0, 0, 0))
    # medidor, com som no sink falso
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'sine=1000:r=48000:d=4', '-af', 'volume=17.9dB', '-ac', '2', '/'.join((os.environ['HOME'], 't.wav'))]); p = subprocess.Popen(['pw-play', '--target', 'vaio_speaker', os.environ['HOME'] + '/t.wav'])
    idle(lambda: w.meter.top > -20, 5); ok('janela: medidor mostra o nivel', -20 < w.meter.top <= -1.4); ok('janela: medidor le depois do filtro', 'monitor_FL' in subprocess.run('pw-link -l | grep -A1 vaio_medidor:input_FL', shell=True, capture_output=True, text=True).stdout and '|<- alsa_output' in subprocess.run('pw-link -l | grep -A1 vaio_medidor:input_FL', shell=True, capture_output=True, text=True).stdout); print('       medidor', w.meter.lv, w.meter.proc and w.meter.proc.state(), subprocess.run('pw-link -l; pw-cli ls Node | grep node.name', shell=True, capture_output=True, text=True).stdout if w.meter.top <= -20 else ''); QTest.qWait(300); shot('medidor'); p.terminate(); p.wait(); os.remove(os.environ['HOME'] + '/t.wav'); m = w.meter.proc.processId()
    w.close(); QTest.qWait(400); ok('fechar a janela para o medidor e mantem a bandeja', (w.meter.proc, os.path.exists(f'/proc/{m}'), a.tray is not None and a.tray.isVisible()), (None, False, True)); a.open(); idle()
    # nada cortado, em tamanhos e temas diferentes
    def cut(): return [x.text() for x in w.findChildren(QLabel) if x.isVisible() and not x.wordWrap() and x.sizeHint().width() > x.width() + 1] + [x.text() for x in w.findChildren(QAbstractButton) if x.isVisible() and x.text() and x.sizeHint().width() > x.width() + 1]
    from PyQt6.QtWidgets import QScrollArea; area = w.findChild(QScrollArea)
    for W_, H_ in ((420, 700), (560, 800), (1000, 900)): w.resize(W_, H_); QTest.qWait(150); ok(f'janela {W_}x{H_}: sem texto cortado nem rolagem lateral', (cut(), area.horizontalScrollBar().maximum()), ([], 0)); shot(f'{W_}')
    q = QPalette(); q.setColor(QPalette.ColorRole.Window, QColor('#202020')); q.setColor(QPalette.ColorRole.WindowText, QColor('#eeeeee')); G.theme = lambda: G.DARK; w.resize(560, 800); w.style_up(); w.audio.edit('preset', 'alto-falante', 'preset', name='filme'); idle(); shot('escuro')
    def lum(h): v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]; v = [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in v]; return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]
    con = lambda x, y: (max(lum(x), lum(y)) + .05) / (min(lum(x), lum(y)) + .05)
    ok('contraste do texto >= 4,5 nos dois temas', min(con(t[x], t[y]) for t in (G.LIGHT, G.DARK) for x in ('text', 'dim', 'warn') for y in ('card', 'bg')) >= 4.5)
    w.audio.edit('x', 'alto-falante', 'apagar', name='Cozinha'); w.audio.edit('tudo', 'alto-falante', 'resetar'); idle(); a.quit(); ok('janela: sem erros internos', a.error in ('', '"Música" ja e uma predefinicao'))

if __name__ == '__main__':
    A = sys.argv[1:]
    if A[:1] == ['--host']: serve()
    elif A[:1] == ['--janela']: window(A[1]); sys.exit(FAILS)
    elif A[:1] == ['--dentro']: inner(A[1]); print('TUDO OK' if not FAILS else f'FALHAS: {FAILS}'); sys.exit(bool(FAILS))
    else:
        T = tempfile.mkdtemp(prefix='vaio-'); os.makedirs(f'{T}/home'); os.makedirs(f'{T}/run', 0o700); shots = os.path.abspath(A[0]) if A else f'{T}/img'; os.makedirs(shots, exist_ok=True)
        E = dict(PATH='/usr/bin:/bin:/usr/sbin', LANG='pt_BR.UTF-8', HOME=f'{T}/home', XDG_RUNTIME_DIR=f'{T}/run', DISPLAY=':77', QT_QPA_PLATFORM='xcb', USER=os.environ.get('USER', 'u'), PYTHONDONTWRITEBYTECODE='1', VAIO_ISOLADO='1', PYTHONFAULTHANDLER='1', QT_LOGGING_RULES='qt.qpa.*=false')
        # /dev/snd vazio: nada aqui alcanca a placa. PIDs proprios: nada escapa nem atinge a sessao real.
        ins = f'mount -t tmpfs t /dev/snd && mount -t tmpfs t /tmp/.X11-unix 2>/dev/null; exec unshare -U --map-user={os.getuid()} --map-group={os.getgid()} dbus-run-session -- "$@"'
        r = subprocess.run(['unshare', '-rm', '--pid', '--fork', '--mount-proc', '--kill-child', 'sh', '-c', ins, 'sh', sys.executable, os.path.abspath(__file__), '--dentro', shots], env=E); shutil.rmtree(T, ignore_errors=True); sys.exit(r.returncode)
