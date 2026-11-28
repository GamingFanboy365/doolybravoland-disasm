ROM ?= baserom.nes

.PHONY: all build selftest progress clean
all: build

build:
	python3 tools/build.py $(ROM)

selftest:
	python3 tools/selftest.py

progress:
	python3 tools/progress.py $(ROM)

clean:
	rm -rf build
