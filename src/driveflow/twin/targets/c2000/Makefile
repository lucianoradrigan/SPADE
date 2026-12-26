# SPADE motor controller core on the LAUNCHXL-F28379D (CPU1, flash, EABI).
#   make            build/replay.out and build/dryrun.out
#   make host       the same replay on the PC with gcc
# This file only builds. Loading a board is a decision of the person in front of it (see SHEET.md).
CGT       ?= $(HOME)/ti/ti-cgt-c2000_25.11.1.LTS
C2000WARE ?= $(HOME)/ti/src/c2000ware-core-sdk
CL        := $(CGT)/bin/cl2000
DLIB      := $(C2000WARE)/driverlib/f2837xd/driverlib
DEVSUP    := $(C2000WARE)/device_support/f2837xd/common

CFLAGS  := -v28 -ml -mt --abi=eabi --float_support=fpu32 --tmu_support=tmu0 -O2 --opt_for_speed=5 \
           --define=CPU1 --define=_FLASH --define=_LAUNCHXL_F28379D --preinclude=spade_port_c2000.h \
           --diag_warning=225 --diag_suppress=10063 --advice:performance=none \
           -I$(CGT)/include -I$(DLIB) -I$(DEVSUP)/include -I.
LDFLAGS := -z --reread_libs --rom_model --entry_point=code_start --stack_size=0x380 \
           --heap_size=0 --warn_sections -i$(CGT)/lib -llibc.a \
           $(DLIB)/ccs/Debug/driverlib_eabi.lib lnk_spade_f28379d.cmd
CORE    := spade_ctrl.c spade_safety.c spade_detect.c spade_link.c spade_nn.c spade_params.c
DEVICE  := board.c $(DEVSUP)/source/device.c $(DEVSUP)/source/F2837xD_CodeStartBranch.asm
HEADERS := $(wildcard *.h) lnk_spade_f28379d.cmd Makefile

all: build/replay.out build/dryrun.out

build/replay.out: main_replay.c test_vectors.c $(CORE) board.c $(HEADERS)
	@mkdir -p build/replay
	$(CL) $(CFLAGS) --obj_directory=build/replay main_replay.c test_vectors.c $(CORE) $(DEVICE) $(LDFLAGS) -m build/replay.map -o $@

build/dryrun.out: main_dryrun.c $(CORE) board.c $(HEADERS)
	@mkdir -p build/dryrun
	$(CL) $(CFLAGS) --obj_directory=build/dryrun main_dryrun.c $(CORE) $(DEVICE) $(LDFLAGS) -m build/dryrun.map -o $@

host:
	@mkdir -p build
	gcc -std=c99 -O2 -ffp-contract=off -I. host_replay.c test_vectors.c $(CORE) -lm -o build/host_replay
	./build/host_replay

clean:
	rm -rf build

.PHONY: all host clean
