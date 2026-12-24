SOURCES := Makefile $(wildcard src/*.sbpl std/*.sbpl std/extras/*.sbpl)

.PHONY: all bootstrap verify test install rollback wasm

all: build/stage2 build/stage2.asm

wasm: build/sbpl.wasm

build/sbpl.wasm: build/stage2 $(SOURCES)
	build/stage2 --target wasm -o $@ src/web_main.sbpl

ifeq ($(wildcard sbpl),)
sbpl: bootstrap
endif

# The seed predates -O1, so set it for both NASM invocations.
bootstrap: export NASMENV := -O1 $(NASMENV)

# Refresh the seed from build/stage3.asm after make verify and make test.
bootstrap: bootstrap/linux-x86_64.asm | build/std
	nasm -felf64 -o build/seed.o $<
	ld -o build/seed build/seed.o
	build/seed -o build/stage1 src/sbpl.sbpl
	$(call promote,build/stage1)

build/stage2 build/stage2.asm &: sbpl $(SOURCES) | build/std
	./sbpl --keep-asm -o build/stage2 src/sbpl.sbpl

verify: all
	build/stage2 --keep-asm -o build/stage3 src/sbpl.sbpl
	cmp build/stage2.asm build/stage3.asm

test: all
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

build/std:
	mkdir -p build
	ln -sfn ../std $@
