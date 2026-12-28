"""합의부 Design 검수 도구의 고정 경로와 수동 설치 명령. 웹 요청에서는 설치하지 않는다."""
import argparse
import json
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


def profile_file():
    return python_path().parents[2] / "studio.json"


def studio_link():
    """Local opt-in only. A client cannot supply a root or change the selected GPU."""
    try:
        data = json.loads(profile_file().read_text(encoding="utf-8-sig"))
        root, gpu = data["studio"], data["gpu"]
        if (isinstance(root, str) and not root.startswith(("//", "\\\\")) and
                Path(root).is_absolute() and type(gpu) is int and 0 <= gpu <= 63):
            return Path(root), gpu
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None, None


def link_studio(root, gpu):
    """Connect a known local studio without editing its files or an existing profile."""
    if str(root).startswith(("//", "\\\\")) or not Path(root).is_absolute():
        raise ValueError("로컬 절대 경로가 필요합니다.")
    root = Path(root).resolve(strict=True)
    if str(root).startswith(("//", "\\\\")) or type(gpu) is not int or not 0 <= gpu <= 63:
        raise ValueError("스튜디오 위치와 GPU 번호를 확인하세요.")
    comfy = root / "comfyui"
    py = comfy / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not (py.is_file() and (comfy / "main.py").is_file() and (comfy / "models").is_dir()):
        raise ValueError("ComfyUI의 실행 파일과 모델 폴더를 확인하세요.")
    dest = profile_file()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        if studio_link() == (root, gpu):
            return
        raise FileExistsError("기존 스튜디오 연결을 그대로 둡니다.")
    tmp = dest.with_suffix(".tmp")
    with tmp.open("x", encoding="utf-8") as f:
        json.dump(dict(studio=str(root), gpu=gpu), f, ensure_ascii=False)
    if os.name == "nt":
        tmp.rename(dest)  # Windows rename is exclusive.
    else:
        os.link(tmp, dest)
        tmp.unlink()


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
    if "--link-studio" in args:
        ap = argparse.ArgumentParser(description="이 기기에서만 스튜디오를 연결합니다.")
        ap.add_argument("--link-studio", required=True)
        ap.add_argument("--gpu", required=True, type=int)
        opts = ap.parse_args(args)
        try:
            link_studio(opts.link_studio, opts.gpu)
        except (OSError, ValueError) as exc:
            print(f"스튜디오 연결 보류 ({type(exc).__name__})", file=sys.stderr)
            return 1
        print("스튜디오 연결을 저장했습니다. 기존 합의부의 명시적 설정이 우선합니다.")
        return 0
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
