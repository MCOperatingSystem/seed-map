# Builds libmcos-seedmap.so: cubiomes (vendor/cubiomes, MIT) and its small front (src/seedmap.c).
CC ?= cc
CFLAGS ?= -O2
CUBIOMES = $(addprefix vendor/cubiomes/,noise.c biomes.c layers.c biomenoise.c generator.c finders.c util.c quadbase.c)

build/libmcos-seedmap.so: src/seedmap.c $(CUBIOMES)
	mkdir -p build
	$(CC) $(CFLAGS) -fPIC -shared -fwrapv -o $@ src/seedmap.c $(CUBIOMES) -lm

clean:
	rm -rf build

.PHONY: clean
