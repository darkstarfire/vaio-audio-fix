"""Simulacao offline da cadeia de saida (mesmo plugin e mesmos biquads RBJ do PipeWire)."""
from audiolib import *
OUT_SO = os.path.join(os.path.dirname(PLUGIN), 'vaio_output_ladspa.so')

def plugin(idx, x, ctl, block=1024):
    """x: (n, 2). idx 0 = vaio_bass, 1 = vaio_limiter, 2 = vaio_eq, 3 = vaio_tone. Devolve (saida, reducao do limitador)
    ctl: lista de valores, ou funcao(amostra) -> lista, para mudar os controles no meio"""
    f = ctl if callable(ctl) else None; ctl = f(0) if f else ctl
    lib = C.CDLL(os.path.abspath(OUT_SO)); lib.ladspa_descriptor.restype = C.POINTER(audiolib_D)
    lib.ladspa_descriptor.argtypes = [C.c_ulong]
    p = lib.ladspa_descriptor(idx); d = p.contents; h = d.instantiate(C.cast(p, C.c_void_p), SR)
    a = [np.array(x[:, i], np.float32) for i in (0, 1)]; o = [np.zeros_like(a[0]) for _ in a]; cv = [C.c_float(v) for v in ctl]
    for i, v in enumerate(cv): d.connect(h, 4 + i, C.addressof(v))
    d.activate(h); worst = 0.0
    for i in range(0, len(x), block):
        if f:
            for q, v in zip(cv, f(i)): q.value = v
        for k in (0, 1): d.connect(h, k, a[k].ctypes.data + 4 * i); d.connect(h, 2 + k, o[k].ctypes.data + 4 * i)
        d.run(h, min(block, len(x) - i)); worst = max(worst, cv[1].value if idx == 1 else 0)
    d.cleanup(h)
    return np.stack(o, 1).astype(np.float64), worst

import sys
import audiolib; audiolib_D = audiolib._D

def eq_response(f, eqs):
    """eqs: [(tipo, freq, Q, ganho_dB)]"""
    H = np.ones(len(f), complex); z = np.exp(-2j * np.pi * f / SR)
    for t, fc, Q, g in eqs:
        A = 10 ** (g / 40); w = 2 * np.pi * fc / SR; c = np.cos(w); al = np.sin(w) / (2 * Q); s = 2 * np.sqrt(A) * al
        if t == 'bq_peaking': b = (1 + al * A, -2 * c, 1 - al * A); a = (1 + al / A, -2 * c, 1 - al / A)
        elif t == 'bq_highshelf':
            b = (A * ((A + 1) + (A - 1) * c + s), -2 * A * ((A - 1) + (A + 1) * c), A * ((A + 1) + (A - 1) * c - s))
            a = ((A + 1) - (A - 1) * c + s, 2 * ((A - 1) - (A + 1) * c), (A + 1) - (A - 1) * c - s)
        else: raise ValueError(t)
        H *= (b[0] + b[1] * z + b[2] * z ** 2) / (a[0] + a[1] * z + a[2] * z ** 2)
    return H

def eq(x, eqs):
    n = len(x) + SR; H = eq_response(np.fft.rfftfreq(n, 1 / SR), eqs)
    return np.fft.irfft(np.fft.rfft(x, n, axis=0) * H[:, None], n, axis=0)[:len(x)]

def chain(x, eqs, pre=-3.0, harm=-6.0, cut=150.0, ceil=-1.5):
    y, _ = plugin(0, x, (pre, harm, cut)); y = eq(y, eqs)
    return plugin(1, y, (ceil, 0.0, 0.0))

def music(sec=8, seed=1):
    """trecho sintetico: bumbo, baixo, acordes e pratos, normalizado a -0,1 dBFS como master moderno"""
    rng = np.random.default_rng(seed); n = int(sec * SR); t = np.arange(n) / SR; L = np.zeros(n); R = np.zeros(n)
    for b in range(int(sec * 2)):
        i = b * SR // 2; m = min(SR // 2, n - i); q = np.arange(m) / SR
        k = np.sin(2 * np.pi * (50 * q + 60 * .03 * (1 - np.exp(-q / .03)))) * np.exp(-q / .13); L[i:i + m] += k; R[i:i + m] += k
        f = [55, 55, 73.4, 82.4][(b // 4) % 4]
        bass = sum(np.sin(2 * np.pi * f * h * q) / h ** 1.6 for h in range(1, 7)) * np.exp(-q / .4) * np.minimum(1, q / .005) * .6; L[i:i + m] += bass; R[i:i + m] += bass
        hat = np.diff(rng.standard_normal(m + 1)) * np.exp(-q / .04) * .12; L[i:i + m] += hat; R[i:i + m] += .7 * hat
        for j, r in enumerate((4, 5, 6, 8)):
            c = sum(np.sin(2 * np.pi * f * r * h * q + j) / h ** 1.3 for h in range(1, 9)) * np.exp(-q / .5) * .09 * np.minimum(1, q / .005)
            L[i:i + m] += c * (1 - .15 * j); R[i:i + m] += c * (.55 + .15 * j)
    x = np.stack([L, R], 1); x = np.tanh(1.5 * x / np.abs(x).max())
    return x * 10 ** (-.1 / 20) / np.abs(x).max()

def pink(sec=5, level=-14, seed=2):
    n = int(sec * SR); rng = np.random.default_rng(seed); f = np.fft.rfftfreq(n, 1 / SR); f[0] = 1
    x = np.stack([np.fft.irfft(np.fft.rfft(rng.standard_normal(n)) / np.sqrt(f) * (f > 20), n) for _ in (0, 1)], 1)
    return np.clip(x * 10 ** (level / 20) / np.std(x), -.99, .99)

# ---- cadeia completa (EQ + correcao + nivelador + amplificador), com os valores do vaio-saida ----
import importlib.machinery, importlib.util
def script(name):
    """carrega um script sem extensao como modulo"""
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), name); sys.dont_write_bytecode = True
    s = importlib.util.spec_from_loader(name.replace('-', '_'), importlib.machinery.SourceFileLoader(name.replace('-', '_'), p))
    m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m

def settings(vs, o='alto-falante', preset=None, amp=0.0, bandas=None, nivelador=1.0, bypass=False):
    s = {'meus': {}, **{k: vs.fresh(k) for k in vs.OUTS}}
    s[o].update(preset=preset or ('manual' if bandas else vs.OUTS[o]['padrao']), amp=amp, bandas=list(bandas or [0] * 8), nivelador=nivelador)
    return vs.controls(s, o, bypass)

def full(x, c, block=1024):
    """c: controles, ou funcao(amostra) -> controles"""
    g = c if callable(c) else lambda i: c; v = lambda *k: (lambda i: [g(i)[q] if isinstance(q, str) else q for q in k])
    y, _ = plugin(2, x, v(*[k for k in g(0) if k.startswith('eq:')]), block)
    y, _ = plugin(0, y, v(-3.0, -10.0, 150.0, 'bass:Correction'), block)
    y, _ = plugin(3, y, v(8.0, -7.0, 3.0, 3.0, 'tone:Correction', 'tone:Leveler Ratio', 'tone:Amplifier (dB)'), block)
    return plugin(1, y, v('lim:Ceiling (dB)', 0.0, 0.0), block)

def loudness(x):
    """volume percebido aproximado: energia com ponderacao K (BS.1770), sem portao"""
    n = len(x) + SR; f = np.fft.rfftfreq(n, 1 / SR); z = np.exp(-2j * np.pi * f / SR)
    H = (1.53512485958697 - 2.69169618940638 * z + 1.19839281085285 * z ** 2) / (1 - 1.69065929318241 * z + .73248077421585 * z ** 2)
    H *= (1 - 2 * z + z ** 2) / (1 - 1.99004745483398 * z + .99007225036621 * z ** 2)
    return -.691 + db(2 * np.mean(np.fft.irfft(np.fft.rfft(x, n, axis=0) * H[:, None], n, axis=0)[:len(x)] ** 2))
