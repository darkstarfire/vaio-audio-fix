#!/usr/bin/env python3
"""Tons isolados de baixa frequencia com deteccao sincrona: nivel, H2-H7 e compressao.
TOCA SOM (baixo) no volume atual. Uso: measure_bass.py PASTA [sink]"""
import sys, time
from benchmark_mic import *
FREQS = [80, 100, 126, 160, 200, 250, 316, 400, 500, 630, 800]; LEVELS = (-20, -8); D = SR  # 1 s por tom
W = sys.argv[1]; os.makedirs(W, exist_ok=True)
sink = sys.argv[2] if len(sys.argv) > 2 else 'alsa_output.pci-0000_00_1f.3.analog-stereo'
plan = [(f, l) for l in LEVELS for f in FREQS if l == LEVELS[0] or f <= 500]
n = np.arange(D); env = np.minimum(1, np.minimum(n, D - 1 - n) / (SR * .03))
mark = .1 * np.sin(2 * np.pi * (800 * n[:SR // 2] / SR + 600 * (n[:SR // 2] / SR) ** 2)) * np.hanning(SR // 2)  # chirp p/ alinhar
sig = np.concatenate([mark, np.zeros(SR // 2)] + [env * 10 ** (l / 20) * np.sin(2 * np.pi * f * n / SR) for f, l in plan] + [np.zeros(SR)])
save(f'{W}/bass.wav', sig)
p = subprocess.Popen(['timeout', '-s', 'INT', str(len(sig) / SR + 2.5), 'pw-record', '--target', RAW, '--rate', str(SR), '--channels', '2', '--format', 'f32', f'{W}/bass_rec.wav'])
time.sleep(1); subprocess.run(['pw-play', '--target', sink, f'{W}/bass.wav'], check=True); p.wait()
y = load(f'{W}/bass_rec.wav', 2)[:, 0]; k = lag(mark, y[:4 * SR], 3 * SR); y = y[k:]
w = np.hanning(int(.8 * SR)); w /= w.sum(); t = np.arange(len(w)) / SR
amp = lambda s, f: 2 * abs(np.sum(s * w * np.exp(-2j * np.pi * f * t)))
print(f'atraso {k / SR:.3f} s'); print('   Hz  ent.  saida  ruido |  harmonicas 2..7 (dB rel. fundamental)')
for i, (f, l) in enumerate(plan):
    s = y[SR + i * D + int(.15 * SR):][:len(w)]
    a = amp(s, f); nz = np.median([amp(s, f + d) for d in (-17, -13, -9, 9, 13, 17)])
    print(f'{f:5} {l:5} {20*np.log10(a):6.1f} {20*np.log10(nz):6.1f} | ' + ' '.join(f'{20*np.log10(amp(s, f*h)/a):6.1f}' for h in range(2, 8)))
