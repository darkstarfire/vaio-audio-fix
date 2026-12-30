CFLAGS ?= -O2 -Wall -Wextra -Wno-unused-parameter
vaio_rnnoise_ladspa.so: vaio_rnnoise_ladspa.c ladspa.h
	$(CC) $(CFLAGS) -fPIC -shared -Wl,-z,defs -o $@ $< $(LDFLAGS) -lrnnoise -lm
clean:
	rm -f vaio_rnnoise_ladspa.so
