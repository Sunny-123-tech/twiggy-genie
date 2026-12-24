"""Windows bootstrap. Standard library only, so it works before pip setup."""
import hashlib
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SUPPORTED = ((3, 11), (3, 12), (3, 13))


def compatible(version):
    return tuple(version[:2]) in SUPPORTED


def probe():
    if not compatible(sys.version_info) or not hasattr(hashlib, "scrypt"):
        return False
    try:
        import ensurepip
        import venv
    except ImportError:
        return False
    return True


def valid_env(folder):
    exe = folder / "Scripts" / "python.exe"
    if not (folder / "pyvenv.cfg").is_file() or not exe.is_file():
        return False
    try:
        result = subprocess.run(
            [str(exe), "-I", "-X", "utf8", str(Path(__file__).resolve()), "--probe"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15,
        )
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def select_env(root):
    # Keep an incompatible, damaged or unrelated directory intact.
    for name in (".venv", ".venv-twiggy"):
        folder = root / name
        if not folder.exists() or valid_env(folder):
            return folder
    raise RuntimeError("Both project environments are unusable. Extract the ZIP in a fresh folder.")


def run(*args):
    subprocess.run([str(a) for a in args], cwd=ROOT, check=True)


def main():
    if not probe():
        return 1
    if "--probe" in sys.argv:
        return 0
    folder = select_env(ROOT)
    print(f"Using Python {sys.version.split()[0]} at {sys.executable}", flush=True)
    print(f"Project environment: {folder}", flush=True)
    if "--check" in sys.argv:
        return 0
    if not folder.exists():
        run(sys.executable, "-I", "-m", "venv", folder)
    if not valid_env(folder):
        raise RuntimeError("The new virtual environment did not pass the Python check.")
    python = folder / "Scripts" / "python.exe"
    req = ROOT / "requirements.txt"
    fingerprint = hashlib.sha256(req.read_bytes()).hexdigest()
    marker = folder / "installed.ok"
    if not marker.is_file() or marker.read_bytes() != fingerprint.encode("ascii"):
        print("Installing project packages. The first run requires internet.", flush=True)
        run(python, "-I", "-m", "pip", "install", "-r", req)
        marker.write_bytes(fingerprint.encode("ascii"))
    print("Starting Twiggy Genie at http://127.0.0.1:8000", flush=True)
    run(python, "-X", "utf8", "-m", "scripts.launch")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)
