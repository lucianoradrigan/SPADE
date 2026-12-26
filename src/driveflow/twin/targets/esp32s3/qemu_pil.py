"""Runs inside the ESP-IDF container: starts the real firmware image in QEMU, sends the vectors through
UART0 and stores what the firmware answers. Standard library only.

    python3 qemu_pil.py vectors.bin outputs.bin windows.bin verdicts.bin

The two last files are optional: residual windows, 16 for each machine, and what the detector answers.

QEMU does not reproduce the timing of the chip: this script prints no latency on purpose."""

import os
import select
import struct
import subprocess
import sys
import tempfile
import time

REC_IN, REC_OUT = 36, 16
WINDOW_IN, VERDICT_OUT, EPISODE = 120, 12, 16
TMP = tempfile.gettempdir()
FLASH, EFUSE, ERRORS = (os.path.join(TMP, f) for f in ("flash.bin", "efuse.bin", "qemu.err"))


def main(vectors: str, outputs: str, windows: str = "", verdicts: str = "") -> int:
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

    def exchange(tag, answer, records, size_in, size_out, ahead, limit=120):
        """Send the records after ``tag`` and return the answers, never further ahead than the receive buffer."""
        total = len(records) // size_in
        buf.clear()
        q.stdin.write(tag + struct.pack("<I", total))
        sent, end = 0, time.time() + limit
        while time.time() < end:
            at = buf.find(answer)
            got = (len(buf) - at - 8) // size_out if at >= 0 else 0
            if got >= total:
                return bytes(buf[at + 8: at + 8 + total * size_out])
            if sent < total and sent - max(got, 0) < ahead:
                k = min(max(ahead // 3, 1), total - sent)
                q.stdin.write(records[sent * size_in: (sent + k) * size_in])
                sent += k
            pump(0.01)
        return None

    try:
        first = status(30)
        if first is None:
            print("the firmware did not answer", open(ERRORS, encoding="utf-8", errors="replace").read()[-500:], bytes(buf[-300:]))
            return 2
        time.sleep(0.6)
        pump(0.1)
        out = exchange(b"SPV1", b"SPR1", data, REC_IN, REC_OUT, 60)
        if out is None:
            print("incomplete: not every control period was answered")
            return 3
        open(outputs, "wb").write(out)
        if windows:
            data, size, answers = open(windows, "rb").read(), WINDOW_IN * EPISODE, []
            for k in range(0, len(data), size):
                answers.append(exchange(b"SPW1", b"SPX1", data[k: k + size], WINDOW_IN, VERDICT_OUT, 9, 30))
                if answers[-1] is None:
                    print("incomplete: the detector did not answer every window")
                    return 4
            open(verdicts, "wb").write(b"".join(answers))
        buf.clear()
        print({"answers": n, "status_before": first, "status_after": status(10)})
        return 0
    finally:
        q.kill()


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:5]))
