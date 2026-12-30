CFLAGS ?= -O2 -Wall -Wextra -Wno-unused-parameter
all: vaio_rnnoise_ladspa.so vaio_output_ladspa.so
vaio_rnnoise_ladspa.so: LIBS = -lrnnoise
%_ladspa.so: %_ladspa.c ladspa.h
	$(CC) $(CFLAGS) -fPIC -shared -Wl,-z,defs -o $@ $< $(LDFLAGS) $(LIBS) -lm
clean:
	rm -f *_ladspa.so
.PHONY: all clean
