"""Funcoes comuns de medicao (somente numpy + ffmpeg)."""
import ctypes as C, os, subprocess
import numpy as np
SR = 48000
BANDS = [(20, 80), (80, 250), (250, 500), (500, 1000), (1000, 2000), (2000, 4000), (4000, 8000), (8000, 20000)]
PLUGIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'vaio_rnnoise_ladspa.so')

def load(path, ch=1):
    b = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-f', 'f32le', '-ac', str(ch), '-ar', str(SR), '-'],
                       capture_output=True, check=True).stdout
    x = np.frombuffer(b, '<f4').astype(np.float64)
    return x if ch == 1 else x.reshape(-1, ch)

def save(path, x):
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '1', '-i', '-', '-c:a', 'pcm_f32le', path],
                   input=np.asarray(x, '<f4').tobytes(), check=True)

def db(p): return 10 * np.log10(max(float(p), 1e-20))
def rms(x): return db(np.mean(np.square(x)))
def peak(x): return 2 * db(np.max(np.abs(x))) if np.max(np.abs(x)) > 0 else -200.0

def frames_db(x, ms=50):
    n = SR * ms // 1000
    return 10 * np.log10(np.mean(x[:len(x) // n * n].reshape(-1, n) ** 2, 1) + 1e-20)

def floor(x): return float(np.percentile(frames_db(x), 10))

def psd(x, n=8192):
    w = np.hanning(n)
    X = np.array([np.abs(np.fft.rfft(x[i:i + n] * w)) ** 2 for i in range(0, len(x) - n + 1, n // 2)])
    return np.fft.rfftfreq(n, 1 / SR), X.mean(0) * 2 / (n * np.sum(w ** 2))

def bands(x):
    f, P = psd(x)
    return [db(P[(f >= a) & (f < b)].sum()) for a, b in BANDS]

def lag(ref, y, maxlag=24000):
    n = 1 << int(np.ceil(np.log2(len(ref) + len(y))))
    c = np.fft.irfft(np.fft.rfft(y, n) * np.conj(np.fft.rfft(ref, n)), n)
    return int(np.argmax(np.abs(c[:maxlag])))

def highpass(x, fc, q=0.707):
    """biquad RBJ, igual ao bq_highpass do PipeWire, aplicado em frequencia"""
    w = 2 * np.pi * fc / SR; a = np.sin(w) / (2 * q); c = np.cos(w)
    n = len(x) + SR; z = np.exp(-1j * 2 * np.pi * np.fft.rfftfreq(n))
    H = ((1 + c) / 2 * (1 - 2 * z + z ** 2)) / ((1 + a) - 2 * c * z + (1 - a) * z ** 2)
    return np.fft.irfft(np.fft.rfft(x, n) * H, n)[:len(x)]

class _D(C.Structure):
    _fields_ = [('id', C.c_ulong), ('label', C.c_char_p), ('props', C.c_int), ('name', C.c_char_p), ('maker', C.c_char_p),
                ('copyright', C.c_char_p), ('nports', C.c_ulong), ('pd', C.c_void_p), ('pn', C.c_void_p), ('ph', C.c_void_p),
                ('impl', C.c_void_p), ('instantiate', C.CFUNCTYPE(C.c_void_p, C.c_void_p, C.c_ulong)),
                ('connect', C.CFUNCTYPE(None, C.c_void_p, C.c_ulong, C.c_void_p)), ('activate', C.CFUNCTYPE(None, C.c_void_p)),
                ('run', C.CFUNCTYPE(None, C.c_void_p, C.c_ulong)), ('run_adding', C.c_void_p), ('set_gain', C.c_void_p),
                ('deactivate', C.c_void_p), ('cleanup', C.CFUNCTYPE(None, C.c_void_p))]

def denoise(x, att=24.0, block=1024):
    lib = C.CDLL(os.path.abspath(PLUGIN)); lib.ladspa_descriptor.restype = C.POINTER(_D)
    lib.ladspa_descriptor.argtypes = [C.c_ulong]
    p = lib.ladspa_descriptor(0); d = p.contents
    h = d.instantiate(C.cast(p, C.c_void_p), SR)
    buf = np.array(x, dtype=np.float32); a = C.c_float(att); l = C.c_float()
    d.connect(h, 2, C.addressof(a)); d.connect(h, 3, C.addressof(l)); d.activate(h)
    for i in range(0, len(buf), block):
        n = min(block, len(buf) - i); q = buf.ctypes.data + 4 * i
        d.connect(h, 0, q); d.connect(h, 1, q); d.run(h, n)
    d.cleanup(h)
    return buf.astype(np.float64), int(l.value)
