/* LADSPA estereo para alto-falantes pequenos (48 kHz):
 *  vaio_bass    - preamp, graves "virtuais" (harmonicas da fundamental que o
 *                 alto-falante nao reproduz) e corte do que so gastaria excursao
 *  vaio_eq      - equalizador do usuario, 8 bandas
 *  vaio_tone    - correcao do alto-falante, nivelador e amplificador
 *  vaio_limiter - limitador com antecipacao, ligado em estereo: nunca passa do teto
 * Todo controle muda aos poucos (~30 ms): da para mexer com som tocando, sem estalos. */
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "ladspa.h"

enum { INL, INR, OUTL, OUTR, C0, C1, C2, NPORTS };
#define NBANDS 8
#define MAXPORTS (C0 + NBANDS + 1)
#define STEP 16 /* de quantas em quantas amostras os controles andam */
#define GLIDE 0.020f /* s, em cada um dos dois polos */

typedef struct { float b0, b1, b2, a1, a2, z1, z2; } Biquad;

static void bq_set(Biquad *q, int high, float fc, float Q, float sr)
{
	float w = 2 * (float)M_PI * fc / sr, c = cosf(w), al = sinf(w) / (2 * Q), a0 = 1 + al;
	float k = high ? (1 + c) : (1 - c);
	q->b0 = q->b2 = k / 2 / a0;
	q->b1 = (high ? -k : k) / a0;
	q->a1 = -2 * c / a0;
	q->a2 = (1 - al) / a0;
}

static inline float bq(Biquad *q, float x)
{
	float y = q->b0 * x + q->z1;
	q->z1 = q->b1 * x - q->a1 * y + q->z2;
	q->z2 = q->b2 * x - q->a2 * y;
	return y;
}

/* controle que anda em S ate o alvo (dois polos): sem quina na partida, logo sem estalo */
typedef struct { float mid, v; } Param;
static int glide(Param *p, float to, float k)
{
	if (p->v == to && p->mid == to)
		return 0;
	p->mid += (to - p->mid) * k;
	p->v += (p->mid - p->v) * k;
	if (fabsf(to - p->mid) < 1e-3f && fabsf(to - p->v) < 1e-3f)
		p->mid = p->v = to;
	return 1;
}

/* RBJ, iguais aos do PipeWire: -1 low shelf, 0 peaking, 1 high shelf */
static void bq_gain(Biquad *q, int type, float fc, float Q, float db, float sr)
{
	float A = powf(10, db / 40), w = 2 * (float)M_PI * fc / sr, c = cosf(w), al = sinf(w) / (2 * Q), a0;
	if (!type) {
		a0 = 1 + al / A;
		q->b0 = (1 + al * A) / a0;
		q->b1 = q->a1 = -2 * c / a0;
		q->b2 = (1 - al * A) / a0;
		q->a2 = (1 - al / A) / a0;
		return;
	}
	c *= type; /* o low shelf e o high shelf com cos e termos impares de sinal trocado */
	float s = 2 * sqrtf(A) * al, p = A + 1, m = A - 1;
	a0 = p - m * c + s;
	q->b0 = A * (p + m * c + s) / a0;
	q->b1 = -2 * type * A * (m + p * c) / a0;
	q->b2 = A * (p + m * c - s) / a0;
	q->a1 = 2 * type * (m - p * c) / a0;
	q->a2 = (p - m * c - s) / a0;
}

static inline float ctl(LADSPA_Data *p, float def) { return p ? *p : def; }
static inline float lin(float db) { return powf(10.0f, db / 20.0f); }
static inline float ok(float x) { return isfinite(x) ? x : 0.0f; }

/* ---- graves ---- */
typedef struct {
	LADSPA_Data *port[MAXPORTS];
	float sr, env, att, rel, cut, k;
	Param amount;
	int fresh;
	Biquad sub, lp[2], hhp[2], hlp[2], hp[2][2];
} Bass;

static void set_cut(Bass *p, float fc)
{
	static const float Q[2] = { 0.5412f, 1.3066f }; /* Butterworth de 4a ordem */
	for (int c = 0; c < 2; c++)
		for (int s = 0; s < 2; s++)
			bq_set(&p->hp[c][s], 1, fc, Q[s], p->sr);
	p->cut = fc;
}

static LADSPA_Handle bass_new(const LADSPA_Descriptor *d, unsigned long rate)
{
	Bass *p = calloc(1, sizeof *p);
	if (!p)
		return NULL;
	p->sr = rate;
	p->att = 1 - expf(-1.0f / (0.002f * rate));
	p->rel = 1 - expf(-1.0f / (0.060f * rate));
	p->k = 1 - expf(-1.0f / (GLIDE * rate));
	bq_set(&p->sub, 1, 40, 0.707f, rate);
	for (int s = 0; s < 2; s++) {
		bq_set(&p->lp[s], 0, 170, s ? 1.3066f : 0.5412f, rate);
		bq_set(&p->hhp[s], 1, 230, s ? 1.3066f : 0.5412f, rate);
		bq_set(&p->hlp[s], 0, 750, s ? 1.3066f : 0.5412f, rate);
	}
	set_cut(p, 150);
	return p;
}

static void bass_reset(LADSPA_Handle h)
{
	Bass *p = h;
	Biquad *all[] = { &p->sub, &p->lp[0], &p->lp[1], &p->hhp[0], &p->hhp[1], &p->hlp[0], &p->hlp[1],
			  &p->hp[0][0], &p->hp[0][1], &p->hp[1][0], &p->hp[1][1] };
	for (size_t i = 0; i < sizeof all / sizeof *all; i++)
		all[i]->z1 = all[i]->z2 = 0;
	p->env = 0;
	p->fresh = 1;
}

static void bass_run(LADSPA_Handle h, unsigned long n)
{
	Bass *p = h;
	const float pre1 = lin(ctl(p->port[C0], -3)), hdb = ctl(p->port[C1], -60);
	const float hg1 = hdb <= -60 ? 0 : lin(hdb), fc = ctl(p->port[C2], 150);
	const float to = fmaxf(0, fminf(1, ctl(p->port[C2 + 1], 1))); /* 0 = passa direto */
	if (p->fresh)
		p->amount.mid = p->amount.v = to;
	p->fresh = 0;
	if (fc != p->cut && fc >= 20 && fc <= 500)
		set_cut(p, fc);
	for (unsigned long i = 0; i < n; i++) {
		glide(&p->amount, to, p->k);
		const float w = p->amount.v, pre = 1 + (pre1 - 1) * w, hg = hg1 * w;
		float l = ok(p->port[INL][i]) * pre, r = ok(p->port[INR][i]) * pre;
		float b = bq(&p->lp[1], bq(&p->lp[0], bq(&p->sub, 0.5f * (l + r)))), a = fabsf(b), y = 0;
		p->env += (a - p->env) * (a > p->env ? p->att : p->rel);
		if (hg > 0 && p->env > 1e-5f) {
			/* polinomios de Chebyshev: T_k(cos x) = cos kx, harmonicas 3 a 8,
			 * com nivel proporcional ao do grave original */
			float u = fmaxf(-1, fminf(1, b / p->env)), t0 = u, t1 = 2 * u * u - 1, g = 1;
			for (int k = 3; k <= 8; k++) {
				float t = 2 * u * t1 - t0;
				t0 = t1; t1 = t;
				y += g * t;
				g *= 0.75f;
			}
			y *= p->env * hg;
		}
		y = bq(&p->hlp[1], bq(&p->hlp[0], bq(&p->hhp[1], bq(&p->hhp[0], y))));
		p->port[OUTL][i] = w * bq(&p->hp[0][1], bq(&p->hp[0][0], l)) + (1 - w) * l + y;
		p->port[OUTR][i] = w * bq(&p->hp[1][1], bq(&p->hp[1][0], r)) + (1 - w) * r + y;
	}
}

/* ---- equalizador do usuario ---- */
typedef struct { signed char type; float fc, Q; } Band;
static const Band eq_band[NBANDS] = { { -1, 62, 0.7f }, { 0, 125, 1.2f }, { 0, 250, 1.2f }, { 0, 500, 1.2f },
				      { 0, 1000, 1.2f }, { 0, 2000, 1.2f }, { 0, 4000, 1.2f }, { 1, 8000, 0.7f } };
typedef struct {
	LADSPA_Data *port[MAXPORTS];
	float sr;
	Param db[NBANDS], pre;
	Biquad q[2][NBANDS];
	int fresh;
} Eq;

static LADSPA_Handle eq_new(const LADSPA_Descriptor *d, unsigned long rate)
{
	Eq *p = calloc(1, sizeof *p);
	if (p)
		p->sr = rate;
	return p;
}

static void eq_reset(LADSPA_Handle h)
{
	Eq *p = h;
	memset(p->q, 0, sizeof p->q);
	p->fresh = 1;
}

static void eq_run(LADSPA_Handle h, unsigned long n)
{
	Eq *p = h;
	for (unsigned long i = 0, m; i < n; i += m) {
		m = n - i < STEP ? n - i : STEP;
		const float k = p->fresh ? 1 : 1 - expf(-(float)m / (GLIDE * p->sr));
		for (int b = 0; b < NBANDS; b++)
			if (glide(&p->db[b], fmaxf(-12, fminf(12, ctl(p->port[C0 + b], 0))), k) || p->fresh)
				for (int c = 0; c < 2; c++)
					bq_gain(&p->q[c][b], eq_band[b].type, eq_band[b].fc, eq_band[b].Q, p->db[b].v, p->sr);
		const float g0 = p->fresh ? lin(ctl(p->port[C0 + NBANDS], 0)) : lin(p->pre.v);
		glide(&p->pre, fmaxf(-24, fminf(0, ctl(p->port[C0 + NBANDS], 0))), k);
		const float dg = (lin(p->pre.v) - g0) / m;
		p->fresh = 0;
		for (int c = 0; c < 2; c++)
			for (unsigned long j = 0; j < m; j++) {
				float x = ok(p->port[INL + c][i + j]) * (g0 + dg * (j + 1));
				for (int b = 0; b < NBANDS; b++)
					if (p->db[b].v != 0)
						x = bq(&p->q[c][b], x);
				p->port[OUTL + c][i + j] = x;
			}
	}
}

/* ---- correcao do alto-falante, nivelador e amplificador ---- */
enum { T_BODY = C0, T_RES, T_PRES, T_AIR, T_CORR, T_RATIO, T_AMP, T_NPORTS };
static const Band tone_band[4] = { { 0, 450, 0.9f }, { 0, 1000, 1.6f }, { 0, 3200, 0.8f }, { 1, 6000, 0.7f } };
#define REF -14.0f	/* RMS em que o nivelador nao muda nada */
#define BOOST_MAX 12.0f /* o quanto ele pode levantar um trecho baixo */
typedef struct {
	LADSPA_Data *port[MAXPORTS];
	Param db[4], amp, ratio;
	float sr, ms, lev, gain, att, rel;
	Biquad q[2][4];
	int fresh;
} Tone;

static LADSPA_Handle tone_new(const LADSPA_Descriptor *d, unsigned long rate)
{
	Tone *p = calloc(1, sizeof *p);
	if (p) {
		p->sr = rate;
		p->att = 1 - expf(-1.0f / (0.010f * rate));
		p->rel = 1 - expf(-1.0f / (0.300f * rate));
	}
	return p;
}

static void tone_reset(LADSPA_Handle h)
{
	Tone *p = h;
	memset(p->q, 0, sizeof p->q);
	p->ms = p->lev = 0;
	p->gain = 1;
	p->fresh = 1;
}

static void tone_run(LADSPA_Handle h, unsigned long n)
{
	Tone *p = h;
	const float corr = fmaxf(0, fminf(1, ctl(p->port[T_CORR], 1)));
	for (unsigned long i = 0, m; i < n; i += m) {
		m = n - i < STEP ? n - i : STEP;
		const float k = p->fresh ? 1 : 1 - expf(-(float)m / (GLIDE * p->sr));
		for (int b = 0; b < 4; b++)
			if (glide(&p->db[b], corr * ctl(p->port[C0 + b], 0), k) || p->fresh)
				for (int c = 0; c < 2; c++)
					bq_gain(&p->q[c][b], tone_band[b].type, tone_band[b].fc, tone_band[b].Q, p->db[b].v, p->sr);
		glide(&p->ratio, fmaxf(1, fminf(6, ctl(p->port[T_RATIO], 1))), k);
		glide(&p->amp, fmaxf(0, fminf(12, ctl(p->port[T_AMP], 0))), k);
		for (unsigned long j = 0; j < m; j++) {
			float e = 0;
			for (int c = 0; c < 2; c++) {
				float x = ok(p->port[INL + c][i + j]);
				for (int b = 0; b < 4; b++)
					x = bq(&p->q[c][b], x);
				p->port[OUTL + c][i + j] = x;
				e += 0.5f * x * x;
			}
			p->ms += (e - p->ms) * (e > p->ms ? p->att : p->rel);
		}
		/* em silencio (abaixo de -60 dBFS) guarda o ultimo ganho, para nao levantar chiado */
		if (p->ms > 1e-6f)
			p->lev = 10 * log10f(p->ms);
		const float lv = fminf(BOOST_MAX, (REF - p->lev) * (1 - 1 / p->ratio.v));
		const float g0 = p->gain, g1 = lin(p->amp.v + lv), dg = (g1 - g0) / m;
		for (int c = 0; c < 2; c++)
			for (unsigned long j = 0; j < m; j++)
				p->port[OUTL + c][i + j] *= p->fresh ? g1 : g0 + dg * (j + 1);
		p->gain = g1;
		p->fresh = 0;
	}
}

/* ---- limitador ---- */
#define LOOK 96 /* 2 ms */
typedef struct {
	LADSPA_Data *port[MAXPORTS];
	float d[2][LOOK], req[LOOK], g[LOOK], cur, rel;
	int pos;
} Lim;

static void lim_reset(LADSPA_Handle h)
{
	Lim *p = h;
	memset(p->d, 0, sizeof p->d);
	for (int i = 0; i < LOOK; i++)
		p->req[i] = p->g[i] = 1;
	p->cur = 1;
	p->pos = 0;
}

static LADSPA_Handle lim_new(const LADSPA_Descriptor *d, unsigned long rate)
{
	Lim *p = calloc(1, sizeof *p);
	if (p) {
		p->rel = 1 - expf(-1.0f / (0.150f * rate));
		lim_reset(p);
	}
	return p;
}

static void lim_run(LADSPA_Handle h, unsigned long n)
{
	Lim *p = h;
	const float ceil = lin(fminf(ctl(p->port[C0], -1.5f), 0));
	float low = 1;
	for (unsigned long i = 0; i < n; i++) {
		float l = ok(p->port[INL][i]), r = ok(p->port[INR][i]), a = fmaxf(fabsf(l), fabsf(r));
		float m = 1, sum = 0;
		p->req[p->pos] = a > ceil ? ceil / a : 1;
		for (int k = 0; k < LOOK; k++)
			m = fminf(m, p->req[k]);
		p->cur = fminf(m, p->cur + (1 - p->cur) * p->rel);
		p->g[p->pos] = p->cur;
		for (int k = 0; k < LOOK; k++)
			sum += p->g[k];
		sum /= LOOK;
		p->d[0][p->pos] = l;
		p->d[1][p->pos] = r;
		p->pos = (p->pos + 1) % LOOK; /* agora aponta para a amostra mais antiga */
		p->port[OUTL][i] = fmaxf(-ceil, fminf(ceil, p->d[0][p->pos] * sum));
		p->port[OUTR][i] = fmaxf(-ceil, fminf(ceil, p->d[1][p->pos] * sum));
		low = fminf(low, sum);
	}
	if (p->port[C1])
		*p->port[C1] = -20 * log10f(low);
	if (p->port[C2])
		*p->port[C2] = LOOK - 1;
}

static void connect_port(LADSPA_Handle h, unsigned long i, LADSPA_Data *d)
{
	if (i < MAXPORTS)
		((LADSPA_Data **)h)[i] = d; /* port[] e o primeiro membro de todas as structs */
}

#define AI (LADSPA_PORT_INPUT | LADSPA_PORT_AUDIO)
#define AO (LADSPA_PORT_OUTPUT | LADSPA_PORT_AUDIO)
#define CI (LADSPA_PORT_INPUT | LADSPA_PORT_CONTROL)
#define CO (LADSPA_PORT_OUTPUT | LADSPA_PORT_CONTROL)
#define RANGE (LADSPA_HINT_BOUNDED_BELOW | LADSPA_HINT_BOUNDED_ABOVE)
static const LADSPA_PortDescriptor bass_pd[] = { AI, AI, AO, AO, CI, CI, CI, CI }, lim_pd[] = { AI, AI, AO, AO, CI, CO, CO };
static const char *const bass_pn[] = { "In L", "In R", "Out L", "Out R", "Preamp (dB)", "Harmonics (dB)", "Low Cut (Hz)", "Correction" };
static const char *const lim_pn[] = { "In L", "In R", "Out L", "Out R", "Ceiling (dB)", "Reduction (dB)", "latency" };
static const LADSPA_PortRangeHint bass_ph[] = { [C0] = { RANGE, -24, 0 }, [C1] = { RANGE, -60, 12 }, [C2] = { RANGE, 20, 500 },
	[C2 + 1] = { RANGE | LADSPA_HINT_DEFAULT_1, 0, 1 } };
static const LADSPA_PortRangeHint lim_ph[NPORTS] = { [C0] = { RANGE, -24, 0 } };

#define G12 { RANGE | LADSPA_HINT_DEFAULT_0, -12, 12 }
static const LADSPA_PortDescriptor eq_pd[] = { AI, AI, AO, AO, CI, CI, CI, CI, CI, CI, CI, CI, CI };
static const char *const eq_pn[] = { "In L", "In R", "Out L", "Out R", "62 Hz", "125 Hz", "250 Hz", "500 Hz", "1 kHz", "2 kHz", "4 kHz", "8 kHz", "Preamp (dB)" };
static const LADSPA_PortRangeHint eq_ph[] = { [C0] = G12, G12, G12, G12, G12, G12, G12, G12, { RANGE | LADSPA_HINT_DEFAULT_0, -24, 0 } };
static const LADSPA_PortDescriptor tone_pd[] = { AI, AI, AO, AO, CI, CI, CI, CI, CI, CI, CI };
static const char *const tone_pn[] = { "In L", "In R", "Out L", "Out R", "Body (dB)", "Resonance (dB)", "Presence (dB)", "Air (dB)", "Correction", "Leveler Ratio", "Amplifier (dB)" };
static const LADSPA_PortRangeHint tone_ph[] = { [T_BODY] = G12, G12, G12, G12, { RANGE | LADSPA_HINT_DEFAULT_1, 0, 1 },
	{ RANGE | LADSPA_HINT_DEFAULT_1, 1, 6 }, { RANGE | LADSPA_HINT_DEFAULT_0, 0, 12 } };

static const LADSPA_Descriptor desc[] = {
	{ .UniqueID = 0x56414f, .Label = "vaio_bass", .Properties = LADSPA_PROPERTY_HARD_RT_CAPABLE, .Name = "VAIO Bass",
	  .Maker = "vaio-audio-fix", .Copyright = "MIT", .PortCount = NPORTS + 1, .PortDescriptors = bass_pd, .PortNames = bass_pn,
	  .PortRangeHints = bass_ph, .instantiate = bass_new, .connect_port = connect_port, .activate = bass_reset, .run = bass_run, .cleanup = free },
	{ .UniqueID = 0x564150, .Label = "vaio_limiter", .Properties = LADSPA_PROPERTY_HARD_RT_CAPABLE, .Name = "VAIO Limiter",
	  .Maker = "vaio-audio-fix", .Copyright = "MIT", .PortCount = NPORTS, .PortDescriptors = lim_pd, .PortNames = lim_pn,
	  .PortRangeHints = lim_ph, .instantiate = lim_new, .connect_port = connect_port, .activate = lim_reset, .run = lim_run, .cleanup = free },
	{ .UniqueID = 0x564151, .Label = "vaio_eq", .Properties = LADSPA_PROPERTY_HARD_RT_CAPABLE, .Name = "VAIO Equalizer",
	  .Maker = "vaio-audio-fix", .Copyright = "MIT", .PortCount = C0 + NBANDS + 1, .PortDescriptors = eq_pd, .PortNames = eq_pn,
	  .PortRangeHints = eq_ph, .instantiate = eq_new, .connect_port = connect_port, .activate = eq_reset, .run = eq_run, .cleanup = free },
	{ .UniqueID = 0x564152, .Label = "vaio_tone", .Properties = LADSPA_PROPERTY_HARD_RT_CAPABLE, .Name = "VAIO Tone",
	  .Maker = "vaio-audio-fix", .Copyright = "MIT", .PortCount = T_NPORTS, .PortDescriptors = tone_pd, .PortNames = tone_pn,
	  .PortRangeHints = tone_ph, .instantiate = tone_new, .connect_port = connect_port, .activate = tone_reset, .run = tone_run, .cleanup = free },
};

const LADSPA_Descriptor *ladspa_descriptor(unsigned long i) { return i < sizeof desc / sizeof *desc ? &desc[i] : NULL; }
