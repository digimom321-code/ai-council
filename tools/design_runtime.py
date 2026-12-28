"""합의부 Design 검수 도구의 고정 경로와 수동 설치 명령. 웹 요청에서는 설치하지 않는다."""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
CHECK = HERE / "design_check.py"


def python_path(local_root=None):
    if local_root is None:
        if os.environ.get("MULTIAI_LOCAL_HOME"):
            local_root = Path(os.environ["MULTIAI_LOCAL_HOME"])
        elif os.name == "nt" and os.getenv("LOCALAPPDATA"):
            local_root = Path(os.environ["LOCALAPPDATA"]) / "MultiAI"
        else:
            local_root = Path.home() / ".multiai"
    suffix = "Scripts/python.exe" if os.name == "nt" else "bin/python"
    return Path(local_root).expanduser() / "design-tools" / "v1" / suffix


def command(*args, local_root=None):
    return [str(python_path(local_root)), "-I", "-B", "-X", "utf8", str(CHECK), *args]


def install():
    """Only via an explicit local command. Never replace an existing environment."""
    env = python_path().parent.parent
    if env.exists():
        raise FileExistsError("설치 경로가 이미 있습니다. 기존 환경은 그대로 두고 --self-test로 확인하세요.")
    uv = shutil.which("uv")
    if not uv:
        raise FileNotFoundError("uv")
    subprocess.run([uv, "venv", "--python", "3.13", "--no-python-downloads", str(env)],
                   check=True, timeout=45)
    options = ["--python", str(python_path())]
    subprocess.run([uv, "pip", "install", *options, "--only-binary", ":all:",
                    "--index-url", "https://pypi.org/simple", "--no-deps", "-r",
                    str(HERE / "design-check-requirements.txt")], check=True, timeout=300,
                   env=dict(os.environ, UV_HTTP_TIMEOUT="30", UV_HTTP_RETRIES="2"))
    subprocess.run([uv, "pip", "check", *options], check=True, timeout=30)


def main():
    args = sys.argv[1:]
    if "--install" in args:
        if args != ["--install"]:
            print("--install 옵션은 단독으로 사용합니다.", file=sys.stderr)
            return 2
        install()
        args = ["--self-test"]
    if not python_path().is_file():
        print("독립 검수 환경을 찾지 못했습니다. tools/design_runtime.py --install", file=sys.stderr)
        return 1
    return subprocess.call(command(*(args or ("--self-test",))))


if __name__ == "__main__":
    raise SystemExit(main())
