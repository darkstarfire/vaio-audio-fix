/* LADSPA mono: supressao de ruido com a librnnoise do sistema (48 kHz).
 * "Max Attenuation (dB)" limita a supressao misturando o sinal original,
 * alinhado no tempo, para evitar voz metalica. */
#include <math.h>
#include <stdlib.h>
#include <string.h>
#include <rnnoise.h>
#include "ladspa.h"

#define FRAME 480
#define WET_DELAY 960 /* atraso interno da librnnoise 0.2, ver scripts/test_plugin.py */
#define SCALE 32768.0f

enum { P_IN, P_OUT, P_ATT, P_LAT, NPORTS };

typedef struct {
	DenoiseState *st;
	LADSPA_Data *port[NPORTS];
	float in[FRAME], out[FRAME], dry[WET_DELAY + FRAME];
	int pos;
} Plugin;

static void reset(LADSPA_Handle h)
{
	Plugin *p = h;
	rnnoise_init(p->st, NULL);
	memset(p->in, 0, sizeof p->in);
	memset(p->out, 0, sizeof p->out);
	memset(p->dry, 0, sizeof p->dry);
	p->pos = 0;
}

static LADSPA_Handle instantiate(const LADSPA_Descriptor *d, unsigned long rate)
{
	Plugin *p;
	if (rate != 48000 || rnnoise_get_frame_size() != FRAME)
		return NULL;
	if (!(p = calloc(1, sizeof *p)))
		return NULL;
	if (!(p->st = rnnoise_create(NULL))) {
		free(p);
		return NULL;
	}
	return p;
}

static void connect_port(LADSPA_Handle h, unsigned long i, LADSPA_Data *d)
{
	if (i < NPORTS)
		((Plugin *)h)->port[i] = d;
}

static void frame(Plugin *p, float dry_gain)
{
	float wet[FRAME];
	memmove(p->dry, p->dry + FRAME, WET_DELAY * sizeof(float));
	memcpy(p->dry + WET_DELAY, p->in, FRAME * sizeof(float));
	rnnoise_process_frame(p->st, wet, p->in);
	for (int i = 0; i < FRAME; i++)
		p->out[i] = ((1.0f - dry_gain) * wet[i] + dry_gain * p->dry[i]) / SCALE;
}

static void run(LADSPA_Handle h, unsigned long n)
{
	Plugin *p = h;
	const LADSPA_Data *in = p->port[P_IN];
	LADSPA_Data *out = p->port[P_OUT];
	float att = p->port[P_ATT] ? *p->port[P_ATT] : 24.0f;
	float g = att >= 60.0f ? 0.0f : powf(10.0f, -fmaxf(att, 0.0f) / 20.0f);

	for (unsigned long i = 0; i < n; i++) {
		float x = in[i]; /* in e out podem ser o mesmo buffer */
		out[i] = p->out[p->pos];
		p->in[p->pos] = isfinite(x) ? x * SCALE : 0.0f;
		if (++p->pos == FRAME) {
			frame(p, g);
			p->pos = 0;
		}
	}
	if (p->port[P_LAT])
		*p->port[P_LAT] = FRAME + WET_DELAY;
}

static void cleanup(LADSPA_Handle h)
{
	rnnoise_destroy(((Plugin *)h)->st);
	free(h);
}

static const LADSPA_PortDescriptor pdesc[NPORTS] = {
	LADSPA_PORT_INPUT | LADSPA_PORT_AUDIO, LADSPA_PORT_OUTPUT | LADSPA_PORT_AUDIO,
	LADSPA_PORT_INPUT | LADSPA_PORT_CONTROL, LADSPA_PORT_OUTPUT | LADSPA_PORT_CONTROL,
};
static const char *const pname[NPORTS] = { "Input", "Output", "Max Attenuation (dB)", "latency" };
static const LADSPA_PortRangeHint phint[NPORTS] = {
	[P_ATT] = { LADSPA_HINT_BOUNDED_BELOW | LADSPA_HINT_BOUNDED_ABOVE | LADSPA_HINT_DEFAULT_MIDDLE, 0, 60 },
};
static const LADSPA_Descriptor desc = {
	.UniqueID = 0x56414e, .Label = "vaio_rnnoise_mono",
	.Properties = LADSPA_PROPERTY_HARD_RT_CAPABLE,
	.Name = "VAIO RNNoise (mono)", .Maker = "vaio-audio-fix", .Copyright = "MIT",
	.PortCount = NPORTS, .PortDescriptors = pdesc, .PortNames = pname, .PortRangeHints = phint,
	.instantiate = instantiate, .connect_port = connect_port, .activate = reset,
	.run = run, .cleanup = cleanup,
};

const LADSPA_Descriptor *ladspa_descriptor(unsigned long i) { return i ? NULL : &desc; }
