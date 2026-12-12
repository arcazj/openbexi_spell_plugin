"""Run the four preserved native adapter cases using the December delivery artifacts."""

import argparse
from pathlib import Path
import shutil
import subprocess
import sys


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("python", type=Path)
    args = parser.parse_args()
    suite = args.output.resolve() / "limitprobe"
    suite.mkdir(parents=True)
    original = args.archive / "limitprobe"
    for name in ("input", "original-inputs"):
        shutil.copytree(original / name, suite / name)
    for name in (
        "simulate.py",
        "observe.py",
        "setup_case.py",
        "original-selection.json",
    ):
        shutil.copyfile(original / name, suite / name)
    replacements = {
        "sha256:a545c9617133bfc8034f385ef0ffb71c5eb2cfc9a74fd078838ee33bdf6753d4": "sha256:489ff81aaa52ecbf09b4281499ed00f22fdd8b19e51e133a0202f2bbb6a40413",
        "sha256:1426fbd0b032ebe86f128474f27ac20e2b12200a3c544a7467c5b8f05e98100d": "sha256:77579c771e97a6d523ecb8c147270b54cd3bbe1f7e3de473085a051d232b8ca2",
        "sha256:fdd6bf0f754c414d846b7199b1bddeaf4cea5d70a899ba7878a3de4bc6e80ac8": "sha256:77579c771e97a6d523ecb8c147270b54cd3bbe1f7e3de473085a051d232b8ca2",
        "sha256:79208f72a4335dab86493d6ac3cf44ff1cd0ed7f6f0eb3a7e0bb19d477353e35": "sha256:5140553cc3cb872e03bd84217fbc689f2ffda6cd69899136ebf3848cacc47a30",
        "7694c8c3d2094ab84ee2e47465ab2481df5bd3af595642ab66f550c19bfc44fd": "20516b9af75b70231f3adfa45f16fae3c49dcd92f1de133889ae07d4337fc2dc",
        "10.237.211.": "10.233.246.",
    }
    oracle = suite.parent / "run_655_oracle.py"
    for source, target in (
        (original / "start655.py", suite / "start.py"),
        (args.archive / "run_655_oracle.py", oracle),
    ):
        code = source.read_text(encoding="utf-8")
        for previous, delivered in replacements.items():
            code = code.replace(previous, delivered)
        target.write_text(code, encoding="utf-8")
    name = "portaldec12legacy"
    subprocess.run(
        [sys.executable, str(suite / "start.py"), name], check=True, timeout=160
    )
    subprocess.run(
        [str(args.python.resolve()), "-I", str(oracle), "limitprobe", name],
        cwd=suite.parent,
        check=True,
        timeout=520,
    )


if __name__ == "__main__":
    main()
