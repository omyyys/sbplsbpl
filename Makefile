SOURCES := Makefile $(wildcard src/*.sbpl std/*.sbpl)

.PHONY: all bootstrap verify test install rollback

all: build/stage2 build/stage2.asm

ifeq ($(wildcard sbplsbpl),)
sbplsbpl: bootstrap
endif

bootstrap: build/hssbpl build/stage1.sbpl
	build/hssbpl --no-asm build/stage1.sbpl
	$(call promote,build/stage1)

build/stage2 build/stage2.asm &: sbplsbpl build/stage2.sbpl $(SOURCES)
	./sbplsbpl build/stage2.sbpl

verify: all build/stage3.sbpl
	build/stage2 build/stage3.sbpl
	cmp build/stage2.asm build/stage3.asm

test: all build/hssbpl
	pytest -q

define promote
	if test -f sbplsbpl; then cp sbplsbpl build/previous.tmp && mv build/previous.tmp build/previous; fi
	mv $(1) sbplsbpl
endef

install: verify
	$(call promote,build/stage2)

rollback:
	mv build/previous sbplsbpl
	touch sbplsbpl

build/stage%.sbpl: Makefile | build/std
	printf '%s\n' 'include "../src/main.sbpl"' > $@

build/std:
	mkdir -p build
	ln -sfn ../std $@

build/hssbpl: $(wildcard ../hssbpl/src/*.hs) | build/std
	$(MAKE) -C ../hssbpl BUILD_DIR="$(CURDIR)/build"
