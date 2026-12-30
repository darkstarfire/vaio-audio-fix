#!/usr/bin/env python3
"""Valida a cadeia de saida em tempo real, em silencio: copia da configuracao real ligada a um
sink nulo, com captura depois do processamento. Uso: validate_output.py PASTA"""
import json, re, sys, threading, time
from outputlib import *
from benchmark_mic import record
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); W = sys.argv[1]; os.makedirs(W + '/cfg/pipewire', exist_ok=True)
OB = [(20, 80), (80, 150), (150, 300), (300, 700), (700, 1400), (1400, 3000), (3000, 6000), (6000, 16000)]
sh = lambda *a: subprocess.run(a, capture_output=True, text=True, check=True).stdout

def save2(p, x): subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '2', '-i', '-', '-c:a', 'pcm_f32le', p], input=x.astype('<f4').tobytes(), check=True)
def obands(x):
    f, P = psd(x.mean(1)); return [db(P[(f >= a) & (f < b)].sum()) for a, b in OB]
def errs():
    r = {}
    for l in sh('pw-top', '-b', '-n', '2').splitlines():
        m = re.match(r'\s*[A-Z!]\s+(\d+)\s+\d+\s+\d+\s+\S+\s+\S+\s+\S+\s+\S+\s+(\d+)\s', l)
        if m: r[l.split()[-1]] = int(m[2])
    return r

t = np.arange(2 * SR) / SR; st = lambda v: np.stack([v, v], 1)
sigs = {'musica sintetica (pico -0,1 dBFS)': music(8), 'ruido rosa (-14 dBFS RMS)': pink(4),
        'pior caso: quadrada 90 Hz a 0 dBFS': st(np.sign(np.sin(2 * np.pi * 90 * t))), 'pior caso: seno 450 Hz a 0 dBFS': st(np.sin(2 * np.pi * 450 * t)),
        'seno 1 kHz a -20 dBFS': st(.1 * np.sin(2 * np.pi * 1000 * t))}
gap = np.zeros((SR // 2, 2)); play = [gap]; at = {}
for k, v in sigs.items(): at[k] = (sum(map(len, play)), len(v)); play += [v, gap]
play = np.concatenate(play); save2(f'{W}/play.wav', play)

c = open(f'{ROOT}/configs/vaio-output.conf').read(); c = re.sub(r'\n\s*filter\.smart[^\n]*', '', c)
for a, b in (('"vaio_speaker"', '"vaiotest_spk"'), ('"vaio_speaker_out"', '"vaiotest_spk_out"\n target.object = "vaiotest_null"')):
    assert a in c; c = c.replace(a, b)
open(f'{W}/cfg/pipewire/t.conf', 'w').write(c)
mod = sh('pactl', 'load-module', 'module-null-sink', 'sink_name=vaiotest_null', 'rate=48000', 'sink_properties=priority.session=1').strip()
p = subprocess.Popen(['pipewire', '-c', 't.conf'], env=dict(os.environ, XDG_CONFIG_HOME=f'{W}/cfg', LADSPA_PATH=f'{ROOT}/src'))
try:
    time.sleep(1.5); e0 = errs()
    r = threading.Thread(target=record, args=({f'{W}/out.wav': ('vaiotest_null.monitor', 2)}, len(play) / SR + 2)); r.start(); time.sleep(.6)
    q = subprocess.Popen(['pw-play', '--target', 'vaiotest_spk', f'{W}/play.wav']); time.sleep(4)
    top = sh('pw-top', '-b', '-n', '2'); q.wait(); r.join(); e1 = errs()
finally: p.terminate(); p.wait(); subprocess.run(['pactl', 'unload-module', mod])
o = load(f'{W}/out.wav', 2); EQS = [('bq_peaking', 450, .9, 8.), ('bq_peaking', 1000, 1.6, -7.), ('bq_peaking', 3200, .8, 3.), ('bq_highshelf', 6000, .7, 3.)]
sim, _ = chain(play, EQS, -3, -10); L = lag(sim[:, 0], o[:, 0], 3 * SR); o = o[L:]
n = min(len(o), len(sim)); res = dict(diferenca_simulacao_dB=rms(o[:n] - sim[:n]) - rms(sim[:n]), sinais={})
print(f"tempo real x simulacao: {res['diferenca_simulacao_dB']:.0f} dB de diferenca (perdas/estalos apareceriam aqui)\n")
print('| Sinal | Pico antes | Pico depois | Amostras no teto digital | RMS antes | RMS depois |\n|---|---:|---:|---:|---:|---:|')
for k, (i, m) in at.items():
    a, b = play[i:i + m], o[i:i + m]; clip = int(np.sum(np.abs(b) >= .999))
    res['sinais'][k] = dict(pico=[peak(a), peak(b)], rms=[rms(a), rms(b)], clip=clip, bandas=[obands(a), obands(b)])
    print(f'| {k} | {peak(a):.1f} | {peak(b):.1f} | {clip} | {rms(a):.1f} | {rms(b):.1f} |')
k = 'seno 1 kHz a -20 dBFS'; i, m = at[k]; y = o[i + SR // 2:i + m - SR // 4, 0]; tt = np.arange(len(y)) / SR
A = np.stack([np.sin(2e3 * np.pi * tt), np.cos(2e3 * np.pi * tt)], 1); res['thdn_1k'] = rms(y - A @ np.linalg.lstsq(A, y, rcond=None)[0]) - rms(y)
print(f"\nTHD+N em 1 kHz: {res['thdn_1k']:.0f} dB\n\n| Faixa (Hz) | Música: antes | depois | dif. | Ruído rosa: dif. |\n|---|---:|---:|---:|---:|")
M, R = (res['sinais'][x]['bandas'] for x in list(sigs)[:2])
for j, (a, b) in enumerate(OB): print(f'| {a}–{b} | {M[0][j]:.1f} | {M[1][j]:.1f} | {M[1][j] - M[0][j]:+.1f} | {R[1][j] - R[0][j]:+.1f} |')
res['xruns_novos'] = {k: e1[k] - e0.get(k, 0) for k in e1 if e1[k] > e0.get(k, 0)}; print('\nxruns novos:', res['xruns_novos'] or 0)
print('\n'.join(l for l in top.splitlines() if 'vaiotest' in l)); json.dump(res, open(f'{W}/result.json', 'w'), indent=1, ensure_ascii=False)
