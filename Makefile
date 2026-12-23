SOURCES := Makefile $(wildcard src/*.sbpl std/*.sbpl)

.PHONY: all bootstrap verify test install rollback

all: build/stage2 build/stage2.asm

ifeq ($(wildcard sbpl),)
sbpl: bootstrap
endif

bootstrap: build/hssbpl build/stage1.sbpl
	build/hssbpl --no-asm build/stage1.sbpl
	$(call promote,build/stage1)

build/stage2 build/stage2.asm &: sbpl build/stage2.sbpl $(SOURCES)
	./sbpl build/stage2.sbpl

verify: all build/stage3.sbpl
	build/stage2 build/stage3.sbpl
	cmp build/stage2.asm build/stage3.asm

test: all build/hssbpl
	pytest -q

define promote
	if test -f sbpl; then cp sbpl build/previous.tmp && mv build/previous.tmp build/previous; fi
	mv $(1) sbpl
endef

install: verify
	$(call promote,build/stage2)

rollback:
	mv build/previous sbpl
	touch sbpl

build/stage%.sbpl: Makefile | build/std
	printf '%s\n' 'include "../src/main.sbpl"' > $@

build/std:
	mkdir -p build
	ln -sfn ../std $@

build/hssbpl: $(wildcard ../hssbpl/src/*.hs) | build/std
	$(MAKE) -C ../hssbpl BUILD_DIR="$(CURDIR)/build"
