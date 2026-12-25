# Builds libmcos-seedmap.so (.dll on Windows): cubiomes (vendor/cubiomes, MIT) and its small front (src/seedmap.c).
CC ?= cc
CFLAGS ?= -O2
# Windows (MinGW): a .dll that needs nothing else
ifeq ($(OS),Windows_NT)
LIB = build/libmcos-seedmap.dll
EXTRA = -static
else
LIB = build/libmcos-seedmap.so
EXTRA = -fPIC
endif
CUBIOMES = $(addprefix vendor/cubiomes/,noise.c biomes.c layers.c biomenoise.c generator.c finders.c util.c quadbase.c)

all: $(LIB)

$(LIB): src/seedmap.c $(CUBIOMES)
	mkdir -p build
	$(CC) $(CFLAGS) $(EXTRA) -shared -fwrapv -o $@ src/seedmap.c $(CUBIOMES) -lm

clean:
	rm -rf build

.PHONY: all clean
