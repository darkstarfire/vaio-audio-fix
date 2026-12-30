#!/usr/bin/env python3
"""Valida predefinicoes, EQ, nivelador e amplificador, em silencio. Uso: validate_eq.py PASTA
Parte 1, simulacao com o plugin real: picos em casos extremos, estalos ao trocar, volume percebido.
Parte 2, tempo real: copia do filtro ligada a um sink nulo, trocando tudo com som tocando."""
import json, re, sys, threading, time
from concurrent.futures import ProcessPoolExecutor
from outputlib import *
from benchmark_mic import record
vs = script('vaio-saida'); ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); CEIL = -1.5; FAILS = 0
st = lambda v: np.stack([v, v], 1); NAMES = [(o, p) for o in vs.OUTS for p in vs.PRESETS if p not in vs.OUTS[o]['sem']]
def ok(n, good, extra=''):
    global FAILS; FAILS += not good; print(('ok     ' if good else 'FALHA  ') + n + (f': {extra}' if extra != '' else ''), flush=True)

def signals():
    t = np.arange(SR) / SR; rng = np.random.default_rng(5); burst = np.zeros(SR); burst[SR // 2:] = np.sign(np.sin(2 * np.pi * 440 * t[SR // 2:]))
    return {'musica': music(3), 'ruido branco 0 dBFS': np.clip(rng.standard_normal((SR, 2)), -1, 1), 'quadrada 90 Hz': st(np.sign(np.sin(2 * np.pi * 90 * t))), 'silencio e ataque a 0 dBFS': st(burst),
            'varredura 20 Hz-20 kHz': st(np.sin(2 * np.pi * 20 * np.log(1000) ** -1 * (1000 ** t - 1))), 'float acima de 0 dBFS (+12)': st(4 * np.sin(2 * np.pi * 450 * t))}

def worst(job):
    """maior pico, amostras clipadas e reducao do limitador para um ajuste"""
    o, p, amp, b, r = job; c = settings(vs, o, p, amp, b, r); w = (-200, '', 0, 0)
    for n, x in signals().items():
        y, red = full(x, c); w = max(w, (peak(y), n, int(np.sum(np.abs(y) >= .999)), red)) if np.isfinite(y).all() else (99, n + ' (nao finito)', 1, 0)
    return w

def click(job):
    """troca de ajuste no meio de um seno de 440 Hz: energia acima de 5 kHz que aparece so na troca,
    em relacao ao som que esta tocando (o mais alto entre antes e depois)"""
    a, b = job; t = np.arange(3 * SR) / SR; x = st(.2 * np.sin(2 * np.pi * 440 * t)); at = SR + 512
    y, _ = full(x, lambda i: b if i >= at else a, block=512); F = np.fft.rfftfreq(1024, 1 / SR) > 5000; w = np.hanning(1024)
    e = np.array([np.sum(np.abs(np.fft.rfft(y[i:i + 1024, 0] * w)[F]) ** 2) for i in range(SR // 2, len(y) - 1024, 256)]); E = max(np.sum(np.abs(np.fft.rfft(y[i:i + 1024, 0] * w)) ** 2) for i in (SR // 2, 5 * SR // 2))
    k = (at - SR // 2) // 256; return db(e[k - 6:k + 60].max() / E)

if __name__ == '__main__':
    W = sys.argv[1]; os.makedirs(f'{W}/cfg/pipewire', exist_ok=True); res = {}; rng = np.random.default_rng(9)
    jobs = [(o, p, a, None, 1.0) for o, p in NAMES for a in (0, vs.OUTS[o]['amp'])]
    jobs += [('alto-falante', None, 12, [12] * 8, 6.0), ('fone', None, 6, [12] * 8, 6.0), ('alto-falante', None, 12, [-12] * 8, 6.0), ('alto-falante', None, 12, [12, -12] * 4, 1.0)]
    jobs += [(o, None, vs.OUTS[o]['amp'], [round(float(v), 1) for v in rng.uniform(-12, 12, 8)], float(rng.uniform(1, 6))) for o in ('alto-falante', 'fone') for _ in range(6)]
    pick = {(o, p): settings(vs, o, p) for o, p in NAMES}; A = 'alto-falante'
    sw = {f'{a} -> {b}': (pick[A, a], pick[A, b]) for a, b in (('padrao', 'musica'), ('musica', 'noturno'), ('noturno', 'padrao'))}
    sw.update({'amplificador 0 -> 12': (pick[A, 'padrao'], settings(vs, A, 'padrao', 12)), 'amplificador 12 -> 0': (settings(vs, A, 'padrao', 12), pick[A, 'padrao']),
               'todas as bandas -12 -> +12': (settings(vs, A, None, 0, [-12] * 8), settings(vs, A, None, 0, [12] * 8)), 'alto-falante -> direto': (pick[A, 'padrao'], pick['fone', 'direto'])})
    with ProcessPoolExecutor(3) as ex:
        P = list(ex.map(worst, jobs)); K = dict(zip(sw, ex.map(click, sw.values()))); ref = ex.submit(click, (pick[A, 'padrao'],) * 2).result()
    top = max(P); ok(f'{len(jobs)} ajustes x 6 sinais extremos: pico nunca passa de {CEIL} dBFS', top[0] <= CEIL + .01, f'maior pico {top[0]:.2f} dBFS ({top[1]})'); ok('nenhuma amostra clipada', not sum(p[2] for p in P), 0)
    for k, v in K.items(): ok(f'sem estalo: {k}', v < -60, f'{v:.0f} dB (sem troca: {ref:.0f} dB)')
    ok('preamp automatico: EQ nunca passa de 0 dB', all(max(vs.response(j[3], f) for f in np.geomspace(20, 20000, 400)) + vs.headroom(j[3]) < .05 for j in jobs if j[3]))

    m = music(6); q = m * 10 ** (-14 / 20); print('\n| Saída | Predefinição | Preamp (dB) | Nivelador | Volume: música alta | música baixa | Diferença alta−baixa | Limitador |\n|---|---|---:|---:|---:|---:|---:|---:|')
    for o in vs.OUTS:
        base = [loudness(full(x, settings(vs, A, 'padrao'))[0]) if o == A else loudness(x) for x in (m, q)]
        for p in [p for a, p in NAMES if a == o]:
            c = settings(vs, o, p); (y, red), (z, _) = full(m, c), full(q, c); L = loudness(y), loudness(z); res[f'{o}/{p}'] = L
            print(f"| {vs.OUTS[o]['nome']} | {vs.PRESETS[p][0]} | {c['eq:Preamp (dB)']:.1f} | {vs.PRESETS[p][3]:g}:1 | {L[0] - base[0]:+.1f} | {L[1] - base[1]:+.1f} | {L[0] - L[1]:.1f} | {red:.1f} |")
    print('\n| Amplificador | Volume ganho: música alta | música baixa | Limitador (música alta) | THD+N 1 kHz a −20 dBFS | 450 Hz a 0 dBFS |\n|---:|---:|---:|---:|---:|---:|'); t = np.arange(2 * SR) / SR; b0 = [loudness(full(x, pick[A, 'padrao'])[0]) for x in (m, q)]
    def thd(f, g, c):
        y = full(st(g * np.sin(2 * np.pi * f * t)), c)[0][SR:, 0]; k = np.arange(len(y)) / SR; X = np.stack([np.sin(2 * np.pi * f * k), np.cos(2 * np.pi * f * k)], 1); return rms(y - X @ np.linalg.lstsq(X, y, rcond=None)[0]) - rms(y)
    for a in (0, 3, 6, 9, 12):
        c = settings(vs, A, 'padrao', a); (y, red), (z, _) = full(m, c), full(q, c); D = thd(1000, .1, c), thd(450, 1, c); print(f'| +{a} dB | {loudness(y) - b0[0]:+.1f} | {loudness(z) - b0[1]:+.1f} | {red:.1f} dB | {D[0]:.0f} dB | {D[1]:.0f} dB |'); ok_thd = max(D) < -40
    ok('distorcao no amplificador maximo < 1%', ok_thd)

    # ---- tempo real ----
    c = open(f'{ROOT}/configs/vaio-output.conf').read(); c = re.sub(r'\n\s*filter\.smart[^\n]*', '', c)
    for a, b in (('"vaio_speaker"', '"vaiotest_eq"'), ('"vaio_speaker_out"', '"vaiotest_eq_out"\n target.object = "vaiotest_nulo"')): assert a in c; c = c.replace(a, b)
    open(f'{W}/cfg/pipewire/t.conf', 'w').write(c); sh = lambda *a: subprocess.run(a, capture_output=True, text=True, check=True).stdout
    def errs():
        r = {}
        for l in sh('pw-top', '-b', '-n', '2').splitlines():
            g = re.match(r'\s*[A-Z!]\s+(\d+)\s+\d+\s+\d+\s+\S+\s+\S+\s+\S+\s+\S+\s+(\d+)\s', l)
            if g: r[l.split()[-1]] = int(g[2])
        return r
    seq = [(o, p, a) for o, p in NAMES for a in (0, vs.OUTS[o]['amp'])]; play = np.concatenate([music(8, 3), music(8, 4)]); N = len(play) / SR
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', '-', '-c:a', 'pcm_f32le', f'{W}/play.wav'], input=play.astype('<f4').tobytes(), check=True)
    mod = sh('pactl', 'load-module', 'module-null-sink', 'sink_name=vaiotest_nulo', 'rate=48000', 'sink_properties=priority.session=1').strip(); P = subprocess.Popen(['pipewire', '-c', 't.conf'], env=dict(os.environ, XDG_CONFIG_HOME=f'{W}/cfg', LADSPA_PATH=f'{ROOT}/src'))
    def node():
        for o in json.loads(sh('pw-dump')):
            i = o.get('info') or {}
            if (i.get('props') or {}).get('node.name') == 'vaiotest_eq': v = {}; [v.update(zip(x.get('params', [])[::2], x.get('params', [])[1::2])) for x in i['params'].get('Props', [])]; return o['id'], v
    try:
        time.sleep(1.5); e0 = errs(); R = threading.Thread(target=record, args=({f'{W}/out.wav': ('vaiotest_nulo.monitor', 2)}, N + 1)); R.start(); time.sleep(.5); q = subprocess.Popen(['pw-play', '--target', 'vaiotest_eq', f'{W}/play.wav']); time.sleep(.5); bad = []; n = 0; T0 = time.monotonic()
        while time.monotonic() - T0 < N - 2:
            o, p, a = seq[n % len(seq)]; w = settings(vs, o, p, a); vs.send(node(), w); got = node()[1]; bad += [k for k in w if abs(got[k] - w[k]) > 1e-3]; n += 1; time.sleep(.12)
        q.wait(); R.join(); e1 = errs()
    finally: P.terminate(); P.wait(); subprocess.run(['pactl', 'unload-module', mod])
    y = load(f'{W}/out.wav', 2); new = {k: e1[k] - e0.get(k, 0) for k in e1 if e1[k] > e0.get(k, 0) and 'vaiotest' in k}; body = frames_db(y[int(1.5 * SR):int((N - 1.5) * SR)].mean(1), 20)
    print(); ok(f'tempo real: {n} trocas de predefinicao com musica tocando, todas aplicadas', not bad, ''); ok('tempo real: pico', peak(y) <= CEIL + .01, f'{peak(y):.2f} dBFS'); ok('tempo real: amostras clipadas', not np.sum(np.abs(y) >= .999), 0)
    ok('tempo real: som sem buracos', body.min() > -60, f'trecho mais baixo {body.min():.0f} dBFS'); ok('tempo real: xruns novos no filtro', not new, new or 0); json.dump(res, open(f'{W}/result.json', 'w'), indent=1)
    print('TUDO OK' if not FAILS else f'FALHAS: {FAILS}'); sys.exit(bool(FAILS))
