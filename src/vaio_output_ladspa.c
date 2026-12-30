/* LADSPA estereo para alto-falantes pequenos (48 kHz):
 *  vaio_bass    - preamp, graves "virtuais" (harmonicas da fundamental que o
 *                 alto-falante nao reproduz) e corte do que so gastaria excursao
 *  vaio_limiter - limitador com antecipacao, ligado em estereo: nunca passa do teto */
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include "ladspa.h"

enum { INL, INR, OUTL, OUTR, C0, C1, C2, NPORTS };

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

static inline float ctl(LADSPA_Data *p, float def) { return p ? *p : def; }
static inline float lin(float db) { return powf(10.0f, db / 20.0f); }
static inline float ok(float x) { return isfinite(x) ? x : 0.0f; }

/* ---- graves ---- */
typedef struct {
	LADSPA_Data *port[NPORTS];
	float sr, env, att, rel, cut;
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
}

static void bass_run(LADSPA_Handle h, unsigned long n)
{
	Bass *p = h;
	const float pre = lin(ctl(p->port[C0], -3)), hdb = ctl(p->port[C1], -60);
	const float hg = hdb <= -60 ? 0 : lin(hdb), fc = ctl(p->port[C2], 150);
	if (fc != p->cut && fc >= 20 && fc <= 500)
		set_cut(p, fc);
	for (unsigned long i = 0; i < n; i++) {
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
		p->port[OUTL][i] = bq(&p->hp[0][1], bq(&p->hp[0][0], l)) + y;
		p->port[OUTR][i] = bq(&p->hp[1][1], bq(&p->hp[1][0], r)) + y;
	}
}

/* ---- limitador ---- */
#define LOOK 96 /* 2 ms */
typedef struct {
	LADSPA_Data *port[NPORTS];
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
	if (i < NPORTS)
		((LADSPA_Data **)h)[i] = d; /* port[] e o primeiro membro das duas structs */
}

#define AI (LADSPA_PORT_INPUT | LADSPA_PORT_AUDIO)
#define AO (LADSPA_PORT_OUTPUT | LADSPA_PORT_AUDIO)
#define CI (LADSPA_PORT_INPUT | LADSPA_PORT_CONTROL)
#define CO (LADSPA_PORT_OUTPUT | LADSPA_PORT_CONTROL)
#define RANGE (LADSPA_HINT_BOUNDED_BELOW | LADSPA_HINT_BOUNDED_ABOVE)
static const LADSPA_PortDescriptor bass_pd[] = { AI, AI, AO, AO, CI, CI, CI }, lim_pd[] = { AI, AI, AO, AO, CI, CO, CO };
static const char *const bass_pn[] = { "In L", "In R", "Out L", "Out R", "Preamp (dB)", "Harmonics (dB)", "Low Cut (Hz)" };
static const char *const lim_pn[] = { "In L", "In R", "Out L", "Out R", "Ceiling (dB)", "Reduction (dB)", "latency" };
static const LADSPA_PortRangeHint bass_ph[NPORTS] = { [C0] = { RANGE, -24, 0 }, [C1] = { RANGE, -60, 12 }, [C2] = { RANGE, 20, 500 } };
static const LADSPA_PortRangeHint lim_ph[NPORTS] = { [C0] = { RANGE, -24, 0 } };

static const LADSPA_Descriptor desc[] = {
	{ .UniqueID = 0x56414f, .Label = "vaio_bass", .Properties = LADSPA_PROPERTY_HARD_RT_CAPABLE, .Name = "VAIO Bass",
	  .Maker = "vaio-audio-fix", .Copyright = "MIT", .PortCount = NPORTS, .PortDescriptors = bass_pd, .PortNames = bass_pn,
	  .PortRangeHints = bass_ph, .instantiate = bass_new, .connect_port = connect_port, .activate = bass_reset, .run = bass_run, .cleanup = free },
	{ .UniqueID = 0x564150, .Label = "vaio_limiter", .Properties = LADSPA_PROPERTY_HARD_RT_CAPABLE, .Name = "VAIO Limiter",
	  .Maker = "vaio-audio-fix", .Copyright = "MIT", .PortCount = NPORTS, .PortDescriptors = lim_pd, .PortNames = lim_pn,
	  .PortRangeHints = lim_ph, .instantiate = lim_new, .connect_port = connect_port, .activate = lim_reset, .run = lim_run, .cleanup = free },
};

const LADSPA_Descriptor *ladspa_descriptor(unsigned long i) { return i < 2 ? &desc[i] : NULL; }
