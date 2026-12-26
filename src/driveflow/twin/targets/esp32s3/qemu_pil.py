"""Runs inside the ESP-IDF container: starts the real firmware image in QEMU, sends the vectors through
UART0 and stores what the firmware answers. Standard library only.

    python3 qemu_pil.py vectors.bin outputs.bin

QEMU does not reproduce the timing of the chip: this script prints no latency on purpose."""

import os
import select
import struct
import subprocess
import sys
import tempfile
import time

REC_IN, REC_OUT = 36, 16
TMP = tempfile.gettempdir()
FLASH, EFUSE, ERRORS = (os.path.join(TMP, f) for f in ("flash.bin", "efuse.bin", "qemu.err"))


def main(vectors: str, outputs: str) -> int:
    data = open(vectors, "rb").read()
    n = len(data) // REC_IN
    subprocess.run([sys.executable, "-m", "esptool", "--chip", "esp32s3", "merge_bin", "--fill-flash-size", "4MB", "-o", FLASH, "@flash_args"], cwd="build", check=True, stdout=subprocess.DEVNULL)
    with open(EFUSE, "wb") as f:
        f.write(bytes(1024))
    q = subprocess.Popen(["qemu-system-xtensa", "-M", "esp32s3", "-nographic", "-monitor", "none", "-serial", "stdio", "-nic", "none",
                          "-drive", f"file={FLASH},if=mtd,format=raw", "-drive", f"file={EFUSE},if=none,format=raw,id=efuse",
                          "-global", "driver=nvram.esp32s3.efuse,property=drive,value=efuse", "-global", "driver=timer.esp32s3.timg,property=wdt_disable,value=true"],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(ERRORS, "wb"), bufsize=0)
    os.set_blocking(q.stdout.fileno(), False)
    buf = bytearray()

    def pump(wait):
        if select.select([q.stdout], [], [], wait)[0]:
            buf.extend(q.stdout.read(65536) or b"")

    def status(limit):
        """Ask until the application answers; the boot output before it is ignored."""
        end = time.time() + limit
        while time.time() < end and q.poll() is None:
            q.stdin.write(b"SPS1")
            stop = time.time() + 0.5
            while time.time() < stop:
                pump(0.05)
                at = buf.find(b"SPT1")
                if at >= 0 and len(buf) >= at + 32:
                    s = struct.unpack("<6If", bytes(buf[at + 4: at + 32]))
                    return dict(zip(("reference_runs", "reference_late", "detector_runs", "windows_seen", "link_rejected", "build_mode", "detector_score"), s))
        return None

    try:
        first = status(30)
        if first is None:
            print("the firmware did not answer", open(ERRORS, encoding="utf-8", errors="replace").read()[-500:], bytes(buf[-300:]))
            return 2
        time.sleep(0.6)
        pump(0.1)
        buf.clear()
        q.stdin.write(b"SPV1" + struct.pack("<I", n))
        sent, got, end = 0, 0, time.time() + 120
        while time.time() < end:
            at = buf.find(b"SPR1")
            got = (len(buf) - at - 8) // REC_OUT if at >= 0 else 0
            if got >= n:
                break
            if sent < n and sent - max(got, 0) < 60:          # stay inside the firmware's receive buffer
                k = min(20, n - sent)
                q.stdin.write(data[sent * REC_IN: (sent + k) * REC_IN])
                sent += k
            pump(0.01)
        at = buf.find(b"SPR1")
        if got < n:
            print(f"incomplete: {got} of {n} answers")
            return 3
        open(outputs, "wb").write(bytes(buf[at + 8: at + 8 + n * REC_OUT]))
        buf.clear()
        print({"answers": n, "status_before": first, "status_after": status(10)})
        return 0
    finally:
        q.kill()


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:3]))
