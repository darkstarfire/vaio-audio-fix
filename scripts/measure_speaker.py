#!/usr/bin/env python3
"""Mede alto-falante -> microfone interno com varreduras exponenciais (metodo de Farina).
TOCA SOM no volume atual. Uso: measure_speaker.py PASTA [nivel_dBFS=-20] [repeticoes=2] [sink]"""
import sys, time
from benchmark_mic import *
F1, F2, T = 50.0, 20000.0, 8.0
CENTERS = [63, 80, 100, 125, 160, 200, 250, 315, 400, 500, 630, 800, 1000, 1250, 1600, 2000, 2500, 3150, 4000, 5000, 6300, 8000, 10000, 12500, 16000]

def sweep(level):
    t = np.arange(int(T * SR)) / SR; L = T / np.log(F2 / F1)
    x = np.sin(2 * np.pi * F1 * L * (np.exp(t / L) - 1)); n = SR // 20
    w = np.ones(len(x)); w[:n] = np.sin(np.linspace(0, np.pi / 2, n)) ** 2; w[-n:] = w[:n][::-1]
    return x * w * 10 ** (level / 20), L

def ir(y, x):
    """deconvolucao regularizada fora da banda da varredura"""
    n = 1 << int(np.ceil(np.log2(len(y) + len(x)))); X = np.fft.rfft(x, n); P = np.abs(X) ** 2
    return np.fft.irfft(np.fft.rfft(y, n) * np.conj(X) / (P + 1e-4 * P.max() * 1e-2), n)

def third(h):
    H = np.abs(np.fft.rfft(h, 1 << 17)) ** 2; f = np.fft.rfftfreq(1 << 17, 1 / SR)
    return np.array([db(H[(f >= c * 2 ** (-1 / 6)) & (f < c * 2 ** (1 / 6))].mean()) for c in CENTERS])

def analyse(y, x, L):
    h = ir(y, x); k = int(np.argmax(np.abs(h[:3 * SR]))); h = np.roll(h, SR - k)
    a, b = int(.003 * SR), int(.12 * SR)
    lin = h[SR - a:SR + b].copy(); noise = h[3 * SR // 1 + SR // 2:][:a + b]
    out = dict(lin=third(lin), ruido=third(noise))
    for o in (2, 3):   # resposta da harmonica o chega L*ln(o) antes
        c = SR - int(round(L * np.log(o) * SR)); s = np.take(h, np.arange(c - a, c + b), mode='wrap')
        H = np.abs(np.fft.rfft(s, 1 << 17)) ** 2; f = np.fft.rfftfreq(1 << 17, 1 / SR)
        out[f'h{o}'] = np.array([db(H[(f >= o * q * 2 ** (-1 / 6)) & (f < o * q * 2 ** (1 / 6))].mean()) if o * q < 20000 else np.nan for q in CENTERS])
    return out

if __name__ == '__main__':
    W = sys.argv[1]; os.makedirs(W, exist_ok=True)
    lev = float(sys.argv[2]) if len(sys.argv) > 2 else -20.0; rep = int(sys.argv[3]) if len(sys.argv) > 3 else 2
    sink = sys.argv[4] if len(sys.argv) > 4 else 'alsa_output.pci-0000_00_1f.3.analog-stereo'
    x, L = sweep(lev); save(f'{W}/sweep.wav', x); rs = []
    for i in range(rep):
        p = subprocess.Popen(['timeout', '-s', 'INT', str(T + 3), 'pw-record', '--target', RAW, '--rate', str(SR), '--channels', '2', '--format', 'f32', f'{W}/rec{i}.wav'])
        time.sleep(1); subprocess.run(['pw-play', '--target', sink, f'{W}/sweep.wav'], check=True); p.wait()
        y = load(f'{W}/rec{i}.wav', 2)[:, 0]; print(f'rec {i}: pico {peak(y):.1f} dBFS'); rs.append(analyse(y, x, L))
    print('   Hz   nivel  ruido    H2%    H3%   dif. entre repeticoes')
    for j, c in enumerate(CENTERS):
        m = {k: np.mean([r[k][j] for r in rs]) for k in rs[0]}
        print(f"{c:6} {m['lin']:6.1f} {m['ruido']:6.1f} {100 * 10 ** ((m['h2'] - m['lin']) / 20):6.2f} {100 * 10 ** ((m['h3'] - m['lin']) / 20):6.2f}   {rs[0]['lin'][j] - rs[-1]['lin'][j]:5.1f}")
