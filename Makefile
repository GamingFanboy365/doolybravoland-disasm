ROM ?= baserom.nes

.PHONY: all build selftest progress mmc1 clean
all: build

build:
	python3 tools/build.py $(ROM)

selftest:
	python3 tools/selftest.py

progress:
	python3 tools/progress.py $(ROM)

mmc1:
	mkdir -p build
	python3 tools/mmc1.py $(ROM) build/dooly_mmc1.nes

clean:
	rm -rf build
