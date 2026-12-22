sbplsbpl: $(wildcard src/*.sbpl) build/hssbpl
	build/hssbpl --no-asm src/main.sbpl
	mv src/main $@

build/hssbpl: $(wildcard ../hssbpl/src/*.hs)
	mkdir -p build
	ln -sfn ../../hssbpl/std build/std
	$(MAKE) -C ../hssbpl BUILD_DIR="$(CURDIR)/build"
