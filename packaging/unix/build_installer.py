"""Builds SPADE's installers for Linux (.deb) and macOS (.pkg). Run on the system it builds for, with Python 3.11 or
newer (.github/workflows/installers.yml). The Windows one is packaging/windows.

1. python/   a relocatable CPython 3.12 (python-build-standalone, pinned below with its SHA-256).
2. its site-packages: SPADE's dependencies with the viz and fmu extras. SPADE itself is not installed there; it runs from
   its source tree. TensorFlow's C++ headers (compile-time only) are removed.
3. SPADE/    `git archive` of the commit being built, plus the prebuilt OpenModelica FMUs of --fmu-release for this
   computer, when that release has them (SHA-256 checked; there is none for Intel Macs).
4. packaging/unix/BUILD_INFO.json, and the package:
   Linux   /opt/spade, the `spade` command and a menu entry   -> SPADE-<version>-<commit>-linux-<arch>.deb
   macOS   ~/Applications/SPADE.app (no administrator)        -> SPADE-<version>-<commit>-macos-<arch>.pkg

Usage: python packaging/unix/build_installer.py --stage build/unix --out dist [--fmu-release fmu-v2]
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import platform
import plistlib
import shutil
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
PBS = "https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.12.16%2B20261215-{triple}-install_only_stripped.tar.gz"
#: (system, machine): (python-build-standalone triple, its SHA-256, name of the architecture in the file, Debian architecture)
TARGETS = {
    ("Linux", "x86_64"): ("x86_64-unknown-linux-gnu", "482ab7e324d42b0701f9ae88a8a86e9591b84a9a89d69e91d760796474609aad", "x86_64", "amd64"),
    ("Darwin", "arm64"): ("aarch64-apple-darwin", "608715a9847420a9928bdf8d2fb8138b85fdd688880a5f957c25513160597255", "apple-silicon", None),
    ("Darwin", "x86_64"): ("x86_64-apple-darwin", "c6383b7e07bfda82bde259e716b1a66b57e794601bc883c4a60a14d5685fa995", "intel", None),
}
PACKAGE = "spade-workbench"
BUNDLE_ID = "io.github.lucianoradrigan.spade"


def run(cmd, **kw):
    print("+", " ".join(map(str, cmd)), flush=True)
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def target() -> tuple:
    key = (platform.system(), platform.machine())
    if key not in TARGETS:
        raise SystemExit(f"no installer is defined for {key[0]} {key[1]}")
    return TARGETS[key]


def package_version() -> str:
    return next(line.split('"')[1] for line in (REPO / "pyproject.toml").read_text(encoding="utf-8").splitlines() if line.startswith("version"))


def bundled_python(root: Path, triple: str, sha: str) -> dict:
    url = PBS.format(triple=triple)
    with urllib.request.urlopen(url, timeout=300) as r:
        data = r.read()
    got = hashlib.sha256(data).hexdigest()
    if got != sha:
        raise SystemExit(f"SHA-256 mismatch for {url}: expected {sha}, got {got}")
    with tarfile.open(fileobj=io.BytesIO(data)) as t:
        t.extractall(root, filter="tar")          # creates root/python
    return {"url": url, "sha256": got}


def dependencies(root: Path, intel_mac: bool) -> Path:
    py = root / "python" / "bin" / "python3.12"
    extra = ["-c", REPO / "constraints" / "macos-intel.txt"] if intel_mac else []
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    run([py, "-m", "pip", "install", "--no-compile", "--no-cache-dir", "--disable-pip-version-check", f"{REPO}[viz,fmu]", *extra], env=env)
    run([py, "-m", "pip", "uninstall", "-y", "--disable-pip-version-check", "driveflow"], env=env)
    run([py, "-m", "pip", "check"], env=env)
    site = root / "python" / "lib" / "python3.12" / "site-packages"
    shutil.rmtree(site / "tensorflow" / "include", ignore_errors=True)
    for script in (root / "python" / "bin").iterdir():      # pip's console scripts hold the path of this build
        if not script.is_symlink() and script.read_bytes()[:2] == b"#!":
            script.unlink()
    for cache in list((root / "python").rglob("__pycache__")):
        shutil.rmtree(cache)
    return site


def source_tree(root: Path) -> str:
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()
    tar = subprocess.run(["git", "archive", "--format=tar", commit], cwd=REPO, capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(tar)) as t:
        t.extractall(root / "SPADE", filter="data")
    return commit


def fmus(root: Path, tag: str):
    out = root / "SPADE" / "data" / "fmu"
    env = dict(os.environ, SPADE_FMU_DIR=str(out), PYTHONPATH=str(root / "SPADE" / "src"), PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([str(root / "python" / "bin" / "python3.12"), "-m", "driveflow.fmu", "fetch", "--release", tag],
                       env=env, cwd=root / "SPADE", capture_output=True, text=True)
    print(r.stdout + r.stderr, flush=True)
    if r.returncode:
        if "no prebuilt FMU" in r.stdout + r.stderr:
            return "none for this computer"
        raise SystemExit("the FMUs could not be fetched")
    return json.loads((out / "fetch_log.json").read_text(encoding="utf-8"))[-1]["records"]


def build_deb(stage: Path, root: Path, out: Path, version: str, commit: str, arch: str, deb_arch: str) -> Path:
    (stage / "usr" / "bin").mkdir(parents=True)
    shutil.copy(HERE / "spade.sh", stage / "usr" / "bin" / "spade")
    (stage / "usr" / "bin" / "spade").chmod(0o755)
    apps, icons, doc = (stage / "usr" / "share" / p for p in ("applications", "pixmaps", f"doc/{PACKAGE}"))
    for d in (apps, icons, doc, stage / "DEBIAN"):
        d.mkdir(parents=True)
    shutil.copy(HERE / "spade.desktop", apps / "spade.desktop")
    shutil.copy(REPO / "src" / "driveflow" / "viz" / "assets" / "app_icon.png", icons / "spade.png")
    shutil.copy(REPO / "LICENSE", doc / "copyright")
    size = sum(p.lstat().st_size for p in stage.rglob("*") if p.is_file()) // 1024
    (stage / "DEBIAN" / "control").write_text(
        f"Package: {PACKAGE}\nVersion: {version}+git{commit_count()}.{commit[:7]}\nArchitecture: {deb_arch}\nSection: science\nPriority: optional\n"
        f"Installed-Size: {size}\nMaintainer: SPADE project <lucianoradrigan@users.noreply.github.com>\nHomepage: https://github.com/lucianoradrigan/SPADE\n"
        "Depends: libc6 (>= 2.31), libstdc++6, libgcc-s1\nRecommends: xdg-utils, ca-certificates\nSuggests: gcc\n"
        "Description: SPADE, simulation, control and AI diagnosis of electric drives\n"
        " Simulated drives and converters, controllers, fault diagnosis and exports to\n"
        " small boards, in the browser. Everything SPADE shows is simulated.\n"
        " It carries its own Python and every dependency.\n", encoding="utf-8")
    run(["chmod", "-R", "u+rwX,go+rX,go-w", stage])
    deb = out / f"SPADE-{version}-{commit[:7]}-linux-{arch}.deb"
    run(["dpkg-deb", "--root-owner-group", "-Zxz", "-z6", "--build", stage, deb])
    return deb


def commit_count() -> str:
    """Grows with every commit, so apt sees a newer build of the same version as an upgrade."""
    return subprocess.run(["git", "rev-list", "--count", "HEAD"], cwd=REPO, capture_output=True, text=True, check=True).stdout.strip()


def build_pkg(stage: Path, app: Path, out: Path, version: str, commit: str, arch: str) -> Path:
    contents = app / "Contents"
    (contents / "MacOS").mkdir()
    shutil.copy(HERE / "spade_macos.sh", contents / "MacOS" / "SPADE")
    (contents / "MacOS" / "SPADE").chmod(0o755)
    iconset = stage.parent / "spade.iconset"
    shutil.rmtree(iconset, ignore_errors=True)
    iconset.mkdir()
    png = REPO / "src" / "driveflow" / "viz" / "assets" / "app_icon.png"
    for n in (16, 32, 128, 256, 512):
        run(["sips", "-z", n, n, png, "--out", iconset / f"icon_{n}x{n}.png"], stdout=subprocess.DEVNULL)
    run(["iconutil", "-c", "icns", iconset, "-o", contents / "Resources" / "spade.icns"])
    (contents / "Info.plist").write_bytes(plistlib.dumps({
        "CFBundleName": "SPADE", "CFBundleDisplayName": "SPADE", "CFBundleIdentifier": BUNDLE_ID, "CFBundleExecutable": "SPADE",
        "CFBundleIconFile": "spade", "CFBundlePackageType": "APPL", "CFBundleShortVersionString": version,
        "CFBundleVersion": commit_count(), "LSMinimumSystemVersion": "12.0", "NSHighResolutionCapable": True}))
    components, inner = stage.parent / "components.plist", stage.parent / "spade-app.pkg"
    run(["pkgbuild", "--analyze", "--root", stage, components])
    parts = plistlib.loads(components.read_bytes())
    for part in parts:
        part["BundleIsRelocatable"] = False        # otherwise the installer may update a copy found somewhere else
        part["BundleIsVersionChecked"] = False     # an older build can be installed over a newer one
    components.write_bytes(plistlib.dumps(parts))
    run(["pkgbuild", "--root", stage, "--component-plist", components, "--identifier", BUNDLE_ID, "--version", f"{version}.{commit_count()}",
         "--install-location", "/Applications", inner])
    host = "arm64" if arch == "apple-silicon" else "x86_64"
    dist = stage.parent / "distribution.xml"
    dist.write_text(f"""<?xml version="1.0" encoding="utf-8"?>
<installer-gui-script minSpecVersion="2">
  <title>SPADE {version} (commit {commit[:7]})</title>
  <license file="LICENSE" mime-type="text/plain"/>
  <domains enable_anywhere="false" enable_currentUserHome="true" enable_localSystem="false"/>
  <options customize="never" require-scripts="false" hostArchitectures="{host}"/>
  <choices-outline><line choice="spade"/></choices-outline>
  <choice id="spade" title="SPADE"><pkg-ref id="{BUNDLE_ID}"/></choice>
  <pkg-ref id="{BUNDLE_ID}" version="{version}.{commit_count()}">{inner.name}</pkg-ref>
</installer-gui-script>
""", encoding="utf-8")
    pkg = out / f"SPADE-{version}-{commit[:7]}-macos-{arch}.pkg"
    run(["productbuild", "--distribution", dist, "--package-path", stage.parent, "--resources", REPO, pkg])
    return pkg


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stage", type=Path, required=True, help="working folder; its 'root' subfolder is replaced")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--fmu-release", default=None)
    args = ap.parse_args(argv)
    triple, sha, arch, deb_arch = target()
    mac = deb_arch is None
    stage, out = args.stage.resolve() / "root", args.out.resolve()
    if stage.exists():
        shutil.rmtree(stage)
    root = stage / "SPADE.app" / "Contents" / "Resources" if mac else stage / "opt" / "spade"
    root.mkdir(parents=True)
    out.mkdir(parents=True, exist_ok=True)
    version = package_version()
    info = {"version": version, "target": triple, "python": bundled_python(root, triple, sha)}
    site = dependencies(root, intel_mac=arch == "intel")
    info["commit"] = source_tree(root)
    info["fmus"] = fmus(root, args.fmu_release) if args.fmu_release else "not included"
    info["packages"] = sorted(p.name[: -len(".dist-info")] for p in site.glob("*.dist-info"))
    (root / "SPADE" / "packaging" / "unix" / "BUILD_INFO.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in info.items() if k != "packages"}, indent=2), flush=True)
    made = (build_pkg(stage, stage / "SPADE.app", out, version, info["commit"], arch) if mac
            else build_deb(stage, root, out, version, info["commit"], arch, deb_arch))
    print(f"{made} {made.stat().st_size / 1e6:.0f} MB sha256 {hashlib.sha256(made.read_bytes()).hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
