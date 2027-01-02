"""Build standalone guard candidates. Never install or run a cross-built binary."""
import hashlib
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "build"
TARGETS = ("linux-amd64", "linux-arm64", "darwin-arm64", "windows-amd64")


def main():
    OUT.mkdir(exist_ok=True)
    manifest = []
    for target in TARGETS:
        system, arch = target.split("-")
        name = "clade-" + target + (".exe" if system == "windows" else "")
        binary = OUT / name
        env = dict(os.environ, GOOS=system, GOARCH=arch, CGO_ENABLED="0")
        subprocess.run(["go", "build", "-mod=readonly", "-trimpath", "-buildvcs=false",
                        "-o", binary, "."], check=True, cwd=ROOT, env=env)
        digest = hashlib.sha256(binary.read_bytes()).hexdigest()
        manifest.append(f"{digest}  {name}\n")
    (OUT / "SHA256SUMS").write_bytes("".join(manifest).encode("ascii"))


if __name__ == "__main__":
    main()
