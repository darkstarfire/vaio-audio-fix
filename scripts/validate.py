#!/usr/bin/env python3
"""Validacao completa (~35 s), sem tocar nada nos alto-falantes.
Uso: validate.py PASTA_TRABALHO voz1.wav [voz2.wav ...]"""
from concurrent.futures import ThreadPoolExecutor
import contextlib, json, re, sys, threading, time
from benchmark_mic import *
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
W = sys.argv[1]; os.makedirs(W, exist_ok=True)
sh = lambda *a: subprocess.run(a, capture_output=True, text=True, check=True).stdout

@contextlib.contextmanager
def null_sink(name):
    i = sh('pactl', 'load-module', 'module-null-sink', f'sink_name={name}', 'rate=48000', 'sink_properties=priority.session=1').strip()
    try: yield
    finally: subprocess.run(['pactl', 'unload-module', i])

@contextlib.contextmanager
def test_chain(sink):
    """copia da configuracao real, com nomes proprios e entrada vinda do sink nulo"""
    c = open(f'{ROOT}/configs/50-vaio-mic-rnnoise.conf').read()
    for a, b in (('vaio_mic_capture', f'{sink}_cap'), ('vaio_mic_clean', f'{sink}_out'), ('2500', '1'),
                 ('"alsa_input.pci-0000_00_1f.3.analog-stereo"', f'"{sink}"\n stream.capture.sink = true')):
        assert a in c; c = c.replace(a, b)
    d = f'{W}/{sink}/pipewire/filter-chain.conf.d'; os.makedirs(d, exist_ok=True); open(f'{d}/t.conf', 'w').write(c)
    p = subprocess.Popen(['pipewire', '-c', 'filter-chain.conf'], env=dict(os.environ, XDG_CONFIG_HOME=f'{W}/{sink}', LADSPA_PATH=f'{ROOT}/src'))
    try:
        time.sleep(1.5); yield
    finally: p.terminate(); p.wait()

def play_record(sig, sink, recs):
    save(f'{W}/{sink}.wav', sig)
    t = threading.Thread(target=record, args=(recs, len(sig) / SR + 1.5)); t.start(); time.sleep(.5)
    subprocess.run(['pw-play', '--target', sink, f'{W}/{sink}.wav'], check=True); t.join()

def errs():
    """contador ERR (xruns) por no, do pw-top"""
    r = {}
    for l in sh('pw-top', '-b', '-n', '2').splitlines():
        m = re.match(r'\s*[A-Z!]\s+(\d+)\s+\d+\s+\d+\s+\S+\s+\S+\s+\S+\s+\S+\s+(\d+)\s', l)
        if m: r[l.split()[-1]] = int(m[2])
    return r

def tone_test():
    t = np.arange(6 * SR) / SR; x = 0.5 * np.sin(2 * np.pi * 1000 * t)
    with null_sink('vaiotest_tone'):
        save(f'{W}/tone.wav', x)
        r = threading.Thread(target=record, args=({f'{W}/tone_rec.wav': ('vaiotest_tone.monitor', 1)}, 7.5)); r.start(); time.sleep(.5)
        subprocess.run(['pw-play', '--target', 'vaiotest_tone', f'{W}/tone.wav'], check=True); r.join()
    y = load(f'{W}/tone_rec.wav'); on = np.flatnonzero(np.abs(y) > .1)
    if len(on) < 5 * SR: return dict(ok=False, erro=f'tom capturado curto: {len(on)}')
    y = y[on[0] + SR // 4:on[-1] - SR // 4]; t = np.arange(len(y)) / SR
    A = np.stack([np.sin(2 * np.pi * 1000 * t), np.cos(2 * np.pi * 1000 * t)], 1)
    k = np.linalg.lstsq(A, y, rcond=None)[0]; e = y - A @ k
    return dict(segundos=len(y) / SR, nivel_dB=20 * np.log10(np.hypot(*k) / .5), thdn_dB=rms(e) - rms(y),
                desvio_max=float(np.abs(e).max()), pico=peak(y))

def score(y, ref):
    k = np.dot(y, ref) / np.dot(ref, ref)
    return db(np.sum((k * ref) ** 2) / np.sum((y - k * ref) ** 2)), 20 * np.log10(abs(k))

e0 = errs(); res = {}
tone = {}; th = threading.Thread(target=lambda: tone.update(tone_test())); th.start()
raw, clean = live(11, W); th.join()
res['ao_vivo'] = dict(bruto=measure(raw), filtrado=measure(clean)); res['tom_1kHz'] = tone

# voz + ruido real recem-gravado, SNR de 5 e 15 dB, pela cadeia real em tempo real
noise = load(f'{W}/raw.wav', 2)[SR:, 0]
v = np.concatenate([load(p) / np.std(load(p)) for p in sys.argv[2:]])[:12 * SR]

def inject(snr):
    ref = np.r_[np.zeros(2 * SR), v * 10 ** ((rms(noise) + snr) / 20)]
    k = f'vaiotest_{snr}'; fi, fo = f'{W}/{k}_in.wav', f'{W}/{k}_out.wav'
    with null_sink(k), test_chain(k):
        play_record(ref + np.resize(noise, len(ref)), k, {fi: (f'{k}.monitor', 1), fo: (f'{k}_out', 1)})
        xr.append(errs())
    inp, out = load(fi), load(fo); hp = highpass(ref, 80)
    inp = inp[lag(ref, inp, 2 * SR):]; out = out[lag(hp, out, 2 * SR):]
    s = slice(2 * SR, len(ref) - SR // 2); q = slice(SR, 2 * SR - 4800)
    si, _ = score(inp[s], ref[s]); so, g = score(out[s], hp[s])
    return dict(snr=snr, sisdr_antes=si, sisdr_depois=so, ganho_voz_dB=g, ruido_pausa_antes=rms(inp[q]), ruido_pausa_depois=rms(out[q]),
                pico_depois=peak(out[s]), nao_finitos=int(np.sum(~np.isfinite(out))))

xr = []
with ThreadPoolExecutor() as ex: res['injecao'] = list(ex.map(inject, (5, 15)))
e1 = {k: max(d.get(k, 0) for d in xr) for d in xr for k in d}
res['xruns_novos'] = {k: e1[k] - e0.get(k, 0) for k in e1 if e1[k] - e0.get(k, 0)}
json.dump(res, open(f'{W}/result.json', 'w'), indent=1, ensure_ascii=False)
print(table(res['ao_vivo']['bruto'], res['ao_vivo']['filtrado'], 'Bruto', 'Filtrado')); print(json.dumps({k: v for k, v in res.items() if k != 'ao_vivo'}, indent=1))
