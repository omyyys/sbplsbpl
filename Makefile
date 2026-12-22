sbplsbpl: Makefile $(wildcard src/*.sbpl std/*.sbpl) build/hssbpl
	ln -sfn ../std build/std
	build/hssbpl --no-asm src/main.sbpl
	mv src/main $@

build/hssbpl: $(wildcard ../hssbpl/src/*.hs)
	mkdir -p build
	$(MAKE) -C ../hssbpl BUILD_DIR="$(CURDIR)/build"
