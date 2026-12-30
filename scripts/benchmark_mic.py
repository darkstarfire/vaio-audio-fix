#!/usr/bin/env python3
"""Compara o microfone bruto e o filtrado gravados ao mesmo tempo.
Uso: benchmark_mic.py [segundos] [pasta_saida]   (fique em silencio: mede o ruido)"""
import os, subprocess, sys, tempfile
from audiolib import *
RAW = 'alsa_input.pci-0000_00_1f.3.analog-stereo'; CLEAN = 'vaio_mic_clean'

def record(targets, seconds):
    """{caminho: (alvo, canais)} gravados em paralelo"""
    ps = []
    for f, (t, c) in targets.items():
        # "x.monitor" = saida do sink x
        mon = ['-P', '{ stream.capture.sink = true }'] if t.endswith('.monitor') else []
        ps.append(subprocess.Popen(['timeout', '-s', 'INT', str(seconds), 'pw-record', '--target', t.removesuffix('.monitor'), *mon,
                                    '--rate', str(SR), '--channels', str(c), '--format', 'f32', f]))
    for p in ps: p.wait()

def measure(x):
    return dict(rms=rms(x), pico=peak(x), piso=floor(x), bandas=bands(x))

def table(a, b, na='Antes', nb='Depois'):
    rows = [('RMS (dBFS)', a['rms'], b['rms']), ('Pico (dBFS)', a['pico'], b['pico']), ('Piso de ruído p10 (dBFS)', a['piso'], b['piso'])]
    rows += [(f'{l}–{h} Hz (dBFS)', p, q) for (l, h), p, q in zip(BANDS, a['bandas'], b['bandas'])]
    return '\n'.join([f'| Medida | {na} | {nb} | Diferença |', '|---|---:|---:|---:|'] +
                     [f'| {n} | {p:.1f} | {q:.1f} | {q - p:+.1f} |' for n, p, q in rows])

def live(seconds, d):
    f = {os.path.join(d, 'raw.wav'): (RAW, 2), os.path.join(d, 'clean.wav'): (CLEAN, 1)}
    record(f, seconds)
    raw = load(os.path.join(d, 'raw.wav'), 2)[SR:, 0]; clean = load(os.path.join(d, 'clean.wav'))[SR:]
    return raw, clean

if __name__ == '__main__':
    s = float(sys.argv[1]) if len(sys.argv) > 1 else 10
    with tempfile.TemporaryDirectory() as t:
        d = sys.argv[2] if len(sys.argv) > 2 else t
        os.makedirs(d, exist_ok=True)
        raw, clean = live(s, d)
        print(table(measure(raw), measure(clean), 'Bruto', 'Filtrado'))
