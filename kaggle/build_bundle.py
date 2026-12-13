"""Writes kaggle/dental_gpu_code.zip for the Kaggle dataset (docs/KAGGLE_GPU.md):
ai_engine (package + vendored model, no tests/caches), seg_server.py, and the self-test files if present
(kaggle/selftest/scan1_lower.stl + scan1_lower_cpu_labels.npz). The checkpoint is uploaded separately."""
import os
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SKIP_DIRS = {"__pycache__", ".pytest_cache", "tests", "runs", "scripts"}


def main():
    out = os.path.join(HERE, "dental_gpu_code.zip")
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        eng = os.path.join(ROOT, "ai_engine")
        for d, dirs, files in os.walk(eng):
            dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.endswith(".egg-info")]
            for f in files:
                if not f.endswith(".pyc"):
                    p = os.path.join(d, f)
                    z.write(p, os.path.join("ai_engine", os.path.relpath(p, eng)))
        z.write(os.path.join(HERE, "seg_server.py"), "seg_server.py")
        st = os.path.join(HERE, "selftest")
        for f in ("scan1_lower.stl", "scan1_lower_cpu_labels.npz"):
            if os.path.exists(os.path.join(st, f)):
                z.write(os.path.join(st, f), f"selftest/{f}")
    print("wrote", out, os.path.getsize(out) // 1024, "KB")


if __name__ == "__main__":
    main()
