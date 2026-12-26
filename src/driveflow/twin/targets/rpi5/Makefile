# The portable core as a shared library, for offline replay on the Raspberry Pi 5 or on a PC. NOT EXECUTED ON A RASPBERRY PI.
CC ?= gcc
build/libspade_core.so: $(wildcard core/*.c core/*.h)
	@mkdir -p build
	$(CC) -std=c99 -Wall -Wextra -Wconversion -Werror -O2 -ffp-contract=off -fPIC -shared -Icore core/*.c -lm -o $@
clean:
	rm -rf build
.PHONY: clean
