# -*- coding: utf-8 -*-
"""council_studio.py — 합의부 Design 「팀 제작」: 좌석들이 역할을 나눠 동시에 일해 이미지·영상 하나를 함께 만든다.

공모(council_eng.dsg_run — 좌석마다 따로 출품하고 겨룸)와 다른 길이다. 단계:
  ① 조사·기획  검색 좌석은 자료를 찾고, 나머지는 저마다 방향을 낸다(동시에)
  ② 감독 통합  감독 좌석이 작가를 가린 안을 합쳐 제작표(컷·스타일·팔레트) 하나를 만든다
  ③ 분담 제작  그림을 볼 수 있는 좌석들이 컷을 나눠 동시에 생성 지시문을 쓴다(컷이 적으면 같은 컷을 여러 좌석이 쓴다)
  ④ 생성      ComfyUI(부른 기기 또는 윈도 작업자) + Codex 내장 그림 도구(구독 안) — 유료 API 호출 0
  ⑤ 교차 검수  자기 회사 후보를 뺀 좌석들이 채점 → 기준에 못 미친 컷만 고침 → 고친 것과 앞 것을 같은 자리에서 다시 채점
  영상이면 이어서:
  ⑥ 부서 분업  움직임·내레이션·편집을 저마다 맡은 좌석이 완성된 그림을 보고 동시에 정한다(값 칸 crew)
  ⑦ 그림→영상  컷마다 생성 → 움직임 검수(없던 사람·물건이 생긴 컷은 정지 그림으로 바꿈)
  ⑧ 합성      내레이션·자막·카메라·장면 전환 → 기계 점검
  ⑨ 시사      완성본을 보고 부서별로 고칠 점을 돌려보냄 → 맡은 부서가 고침 → 이름을 가리고 앞 판과 견주어 나을 때만 바꿈

값 칸 = protocol.yaml studio. ComfyUI 자리(comfy.root)는 기기 값이라 settings.json 의 protocol.studio.comfy 에 둔다.
"""
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import council_eng as CE
import council_media as CMED
import council_video_review as VR

DEFAULT = {
    "enabled": True,
    "default_mode": {"image": "team", "video": "contest"},     # design_mode 를 주지 않았을 때
    "director": ["claude", "codex", "gemini"],                 # 앞 좌석이 못 하면 다음 좌석
    "crew": {                                                  # 부서 → 맡을 좌석(앞 좌석이 없거나 못 하면 다음 좌석) — 좌석마다 다른 능력에 맞춘다
        "research": ["pplx"],                                  # 실시간 검색
        "motion": ["gemini", "claude", "codex"],               # 영상을 볼 수 있는 좌석
        "sound": ["claude", "gemini", "codex"],                # 한국어 문장
        "edit": ["codex", "claude", "gemini"],
    },
    "screen_fix": True,                                        # 완성본 시사 뒤 맡은 부서가 한 번 고친다
    "screen_pass": 3.5,                                        # 시사 평균(5점 만점)이 이보다 낮으면 완성으로 치지 않는다
    "seat_calls": 45,                                          # 이 길의 좌석 호출 상한(호출자가 limits.seat_calls 를 주면 그 값)
    "shots": {"image": 1, "video": 4, "max": 6},
    "candidates": 2,                                           # 지시문 하나로 ComfyUI 가 만드는 후보 수
    "pass_mean": 12,                                           # 15점 만점 — 이보다 낮으면 고침
    "fix_rounds": 1,
    "codex_image": True,                                       # Codex 내장 그림 도구도 후보를 낸다
    "voice": {"command": [], "name": "", "edge": "", "tries": 3, "min_match": 0.9, "timeout": 300,
              "at": "worker", "paid": False},                      # command = 음성 명령(목록) — 비면 edge-tts · at=caller 면 합성 기기가 아니라 앱이 도는 기기에서 읽는다(키가 그 기기에만 있을 때)
    "clip_sec": 4,
    "clip_max_sec": 8,                                         # 내레이션이 길 때 컷을 늘리는 상한(마지막 장면을 멈춰 둔다)
    "upscale": {"default": False, "intensive": True},          # 영상 화질 개선(컷당 약 4분)
    "comfy": {
        "root": "", "python": "", "port": 8190, "gpu": 0, "min_free_mb": 11000, "busy_util": 30, "start_timeout": 180,
        "task_timeout": {"image": 180, "edit": 240, "i2v": 900, "upvid": 1500},
        "models": {
            "image_unet": "z_image_turbo_int8_convrot.safetensors", "image_clip": "qwen_3_4b_fp8_mixed.safetensors", "image_vae": "ae.safetensors",
            "edit_unet": "flux-2-klein-4b.safetensors", "edit_vae": "flux2-vae.safetensors",
            "i2v_clip": "umt5_xxl_fp8_e4m3fn_scaled.safetensors", "i2v_vae": "wan_2.1_vae.safetensors",
            "i2v_high": "wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors", "i2v_low": "wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors",
            "i2v_lora_high": "wan2.2_i2v_lightx2v_4steps_lora_v1_high_noise.safetensors",
            "i2v_lora_low": "wan2.2_i2v_lightx2v_4steps_lora_v1_low_noise.safetensors",
            "up_unet": "seedvr2_3b_int8_convrot.safetensors", "up_vae": "seedvr2_ema_vae_fp16.safetensors",
        },
    },
}
ASPECTS = {                                 # 비율 → 그림 크기 · 그림→영상 크기 · 완성 영상 크기
    "1:1": ((1024, 1024), (640, 640), (1080, 1080)),
    "9:16": ((768, 1360), (480, 832), (1080, 1920)),
    "16:9": ((1360, 768), (832, 480), (1920, 1080)),
}
FORMS = ("image", "video")
BUSY_SAMPLES, BUSY_STEP = 5, 3              # GPU 가 비었는지 재는 횟수 · 간격(초)
SCORES = ("fit", "quality", "consistency")
CODEX_MAX = 6                               # Codex 그림 도구가 한 번에 그리는 장수 상한(컷이 더 많으면 컷 수)
_NW = 0x08000000 if os.name == "nt" else 0
_IMG_HEAD = re.compile(r"\A(?:\x89PNG\r\n\x1a\n|\xff\xd8\xff|RIFF)".encode("latin-1"), re.S)


def _merge(a, b):
    out = dict(a)
    for k, v in (b or {}).items():
        out[k] = _merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else v
    return out


def conf():
    try:
        blk = CE._cm().load_protocol().get("studio")
    except Exception:
        blk = None
    cfg = _merge(DEFAULT, blk if isinstance(blk, dict) else {})
    # Only a locally linked studio may supply defaults. Keep explicit worker settings.
    if not cfg["comfy"].get("root") and not cfg["comfy"].get("python"):
        try:
            from tools.design_runtime import studio_link
            root, gpu = studio_link()
            if root is not None:
                cfg["comfy"] = dict(cfg["comfy"], root=str(root / "comfyui"), gpu=gpu)
        except ImportError:  # Existing minimal worker copies may lack the optional CLI.
            pass
    return cfg


# ================================================================== 받기 — 몸통 칸
def wants(d, form):
    """이 질의를 팀 제작으로 돌릴까 → 'team' | 'contest'. design_mode 가 앞서고, 없으면 브리프 낱말 → 값 칸 default_mode."""
    c = conf()
    mode = str(d.get("design_mode") or "").strip().lower()
    if mode and mode not in ("team", "contest"):
        raise ValueError("design_mode 는 team(팀 제작) 또는 contest(공모)")
    if form not in FORMS:
        if mode == "team":
            raise ValueError("팀 제작(design_mode=team)은 design_form 이 image 또는 video 일 때만")
        return "contest"
    if not c["enabled"]:
        if mode == "team":
            raise ValueError("팀 제작이 꺼져 있음 — protocol.yaml studio.enabled")
        return "contest"
    if mode:
        return mode
    if re.search(r"팀 ?제작|협업|함께 만들|실사 ?영상|생성 ?영상|AI ?영상", str(d.get("question") or ""), re.I):
        return "team"
    return str((c["default_mode"] or {}).get(form) or "contest")


def _int(v, lo, hi, default):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError):
        return default


def prepare(d, form):
    """몸통 studio 칸 {aspect, shots, sec} → 제작 조건. 없는 칸은 브리프 낱말·값 칸으로."""
    c = conf()
    s = d.get("studio") if isinstance(d.get("studio"), dict) else {}
    q = str(d.get("question") or "")
    asp = str(s.get("aspect") or "").strip()
    if asp and asp not in ASPECTS:
        raise ValueError("studio.aspect 는 " + " · ".join(ASPECTS) + " 중 하나")
    if not asp:
        asp = ("9:16" if re.search(r"쇼츠|릴스|shorts|reels|세로|9 ?: ?16", q, re.I) else
               "16:9" if re.search(r"가로|유튜브|와이드|16 ?: ?9", q, re.I) else "1:1")
    n = c["shots"].get(form) or 1
    lim = d.get("limits") if isinstance(d.get("limits"), dict) else {}
    return dict(aspect=asp, shots=_int(s.get("shots"), 1, int(c["shots"]["max"]), int(n)),
                sec=_int(s.get("sec"), 2, 5, int(c["clip_sec"])), limit_given=bool(lim.get("seat_calls")))


# ================================================================== 작업자 쪽 — ComfyUI
def _http(url, data=None, headers=None, timeout=30):
    op = urllib.request.build_opener(urllib.request.ProxyHandler({}))      # 이 기기 안 주소 — 프록시를 거치지 않는다
    with op.open(urllib.request.Request(url, data=data, headers=headers or {}), timeout=timeout) as r:
        return r.read()


def _node(c, **i):
    return {"class_type": c, "inputs": i}


def _loaders(m, clip, ctype, vae, unet):
    return {"clip": _node("CLIPLoader", clip_name=m[clip], type=ctype, device="default"), "vae": _node("VAELoader", vae_name=m[vae]),
            "unet": _node("UNETLoader", unet_name=m[unet], weight_dtype="default")}


def graph(kind, m, t, src=""):
    """생성 그래프(ComfyUI API 꼴) — 새PC 에서 돌려 성공한 구성 그대로(2026-12-23). src = 올린 입력 파일 이름."""
    pre, seed = "council_" + t["name"], int(t.get("seed") or 0)
    if kind == "image":
        g = _loaders(m, "image_clip", "lumina2", "image_vae", "image_unet")
        g.update(ms=_node("ModelSamplingAuraFlow", model=["unet", 0], shift=3), pos=_node("CLIPTextEncode", clip=["clip", 0], text=t["prompt"]),
                 neg=_node("ConditioningZeroOut", conditioning=["pos", 0]), lat=_node("EmptySD3LatentImage", width=t["w"], height=t["h"], batch_size=1),
                 ks=_node("KSampler", model=["ms", 0], positive=["pos", 0], negative=["neg", 0], latent_image=["lat", 0], seed=seed, steps=8, cfg=1,
                          sampler_name="res_multistep", scheduler="simple", denoise=1),
                 dec=_node("VAEDecode", samples=["ks", 0], vae=["vae", 0]), out=_node("SaveImage", images=["dec", 0], filename_prefix=pre))
        return g
    if kind == "edit":
        g = _loaders(m, "image_clip", "flux2", "edit_vae", "edit_unet")
        g.update(img=_node("LoadImage", image=src),
                 sc=_node("ImageScaleToTotalPixels", image=["img", 0], upscale_method="lanczos", megapixels=1.5, resolution_steps=16),
                 sz=_node("GetImageSize", image=["sc", 0]), pos=_node("CLIPTextEncode", clip=["clip", 0], text=t["prompt"]),
                 neg=_node("ConditioningZeroOut", conditioning=["pos", 0]), enc=_node("VAEEncode", pixels=["sc", 0], vae=["vae", 0]),
                 rp=_node("ReferenceLatent", conditioning=["pos", 0], latent=["enc", 0]), rn=_node("ReferenceLatent", conditioning=["neg", 0], latent=["enc", 0]),
                 lat=_node("EmptyFlux2LatentImage", width=["sz", 0], height=["sz", 1], batch_size=1),
                 sig=_node("Flux2Scheduler", steps=4, width=["sz", 0], height=["sz", 1]), sam=_node("KSamplerSelect", sampler_name="euler"),
                 noi=_node("RandomNoise", noise_seed=seed), gui=_node("CFGGuider", model=["unet", 0], positive=["rp", 0], negative=["rn", 0], cfg=1),
                 ks=_node("SamplerCustomAdvanced", noise=["noi", 0], guider=["gui", 0], sampler=["sam", 0], sigmas=["sig", 0], latent_image=["lat", 0]),
                 dec=_node("VAEDecode", samples=["ks", 0], vae=["vae", 0]), out=_node("SaveImage", images=["dec", 0], filename_prefix=pre))
        return g
    vid = {"format": "auto", "format.codec": "auto"}
    if kind == "i2v":
        g = dict(img=_node("LoadImage", image=src), clip=_node("CLIPLoader", clip_name=m["i2v_clip"], type="wan", device="default"),
                 vae=_node("VAELoader", vae_name=m["i2v_vae"]), pos=_node("CLIPTextEncode", clip=["clip", 0], text=t["prompt"]),
                 neg=_node("CLIPTextEncode", clip=["clip", 0], text="色调艳丽，过曝，静态，细节模糊不清，字幕，最差质量，低质量，JPEG压缩残留，丑陋的，残缺的，畸形的"),
                 wan=_node("WanImageToVideo", positive=["pos", 0], negative=["neg", 0], vae=["vae", 0], width=t["w"], height=t["h"],
                           length=int(float(t["sec"]) * 16) // 4 * 4 + 1, batch_size=1, start_image=["img", 0]))
        for x in ("high", "low"):
            g["u" + x] = _node("UNETLoader", unet_name=m["i2v_" + x], weight_dtype="default")
            g["l" + x] = _node("LoraLoaderModelOnly", model=["u" + x, 0], lora_name=m["i2v_lora_" + x], strength_model=1)
            g["m" + x] = _node("ModelSamplingSD3", model=["l" + x, 0], shift=5)
        c = dict(steps=4, cfg=1, sampler_name="euler", scheduler="simple", positive=["wan", 0], negative=["wan", 1], noise_seed=seed)
        g.update(k1=_node("KSamplerAdvanced", model=["mhigh", 0], latent_image=["wan", 2], add_noise="enable", start_at_step=0, end_at_step=2,
                          return_with_leftover_noise="enable", **c),
                 k2=_node("KSamplerAdvanced", model=["mlow", 0], latent_image=["k1", 0], add_noise="disable", start_at_step=2, end_at_step=4,
                          return_with_leftover_noise="disable", **c),
                 dec=_node("VAEDecode", samples=["k2", 0], vae=["vae", 0]), mk=_node("CreateVideo", images=["dec", 0], fps=16),
                 out=_node("SaveVideo", video=["mk", 0], filename_prefix=pre, **vid))
        return g
    if kind == "upvid":
        return dict(vid=_node("LoadVideo", file=src), cmp=_node("GetVideoComponents", video=["vid", 0]),
                    rs=_node("ResizeImageMaskNode", input=["cmp", 0], scale_method="lanczos", resize_type="scale by multiplier",
                             **{"resize_type.multiplier": float(t["x"])}),
                    pre=_node("SeedVR2Preprocess", resized_images=["rs", 0]), vae=_node("VAELoader", vae_name=m["up_vae"]),
                    unet=_node("UNETLoader", unet_name=m["up_unet"], weight_dtype="default"), enc=_node("VAEEncode", pixels=["pre", 0], vae=["vae", 0]),
                    ch=_node("SeedVR2TemporalChunk", latent=["enc", 0], temporal_overlap=1, chunking_mode="auto"),
                    con=_node("SeedVR2Conditioning", model=["unet", 0], vae_conditioning=["ch", 0]),
                    ks=_node("KSampler", model=["unet", 0], positive=["con", 0], negative=["con", 1], latent_image=["ch", 0], seed=seed, steps=1, cfg=1,
                             sampler_name="euler", scheduler="simple", denoise=1),
                    mg=_node("SeedVR2TemporalMerge", latents=["ks", 0], temporal_overlap=["ch", 1]), dec=_node("VAEDecode", samples=["mg", 0], vae=["vae", 0]),
                    pp=_node("SeedVR2PostProcessing", images=["dec", 0], original_resized_images=["rs", 0], color_correction_method="lab"),
                    mk=_node("CreateVideo", images=["pp", 0], fps=["cmp", 2], audio=["cmp", 1]),
                    out=_node("SaveVideo", video=["mk", 0], filename_prefix=pre, **vid))
    raise ValueError(f"모르는 생성 종류 {kind!r}")


def gpu_cards():
    """이 기기의 GPU 카드 번호(nvidia-smi 순서) — 못 읽으면 []."""
    rc, out, _ = CMED._run(["nvidia-smi", "--query-gpu=index", "--format=csv,noheader,nounits"], 20)
    return [int(x) for x in (ln.strip() for ln in (out or "").splitlines()) if x.isdigit()] if rc == 0 else []


def free_card(want):
    """카드가 둘 이상이면 설정 카드가 바쁠 때 빈 카드 — 빈 카드가 없거나 한 장이면 설정 그대로."""
    if len(gpu_cards()) < 2:
        return want
    probe = Comfy(dict(conf()["comfy"], gpu=want), "")
    return probe.cfg["gpu"] if not probe._gpu_why() else want


class Comfy:
    """ComfyUI 한 판 — 이미 켜져 있으면 빌려 쓰고(끄지 않음), 꺼져 있으면 켜서 쓰고 끝나면 끈다."""

    def __init__(self, cfg, wd):
        self.cfg, self.wd, self.proc, self.logf = cfg, wd, None, None
        self.url = f"http://127.0.0.1:{int(cfg['port'])}/api"

    def _alive(self):
        try:
            q = json.loads(_http(self.url + "/queue", timeout=4))
            return q if isinstance(q, dict) and "queue_running" in q else None
        except (OSError, ValueError):
            return None

    def _gpu_why(self):
        """쓸 GPU 가 비어 있지 않으면 사유. 설정한 카드가 바쁘면 다른 카드를 같은 기준으로 재고, 빈 카드가 있으면 그 카드로 옮겨 ''."""
        want = self.cfg["gpu"]
        why = self._card_why(want)
        if not why:
            return ""
        more = [why]
        for i in gpu_cards():
            if i == int(want):
                continue
            w = self._card_why(i)
            if not w:
                self.cfg["gpu"] = i                     # 같은 사전을 쓰는 뒤 단계(합치기의 음성)도 이 카드로
                return ""
            more.append(w)
        return " · ".join(more)

    def _card_why(self, card):
        """카드 1장이 비어 있지 않으면 사유 — 도는 일을 밀어내지 않는다. 순간 튐(화면 그리기 따위)에 속지 않게 여러 번 재어 가운데값으로 본다."""
        got = []
        for i in range(BUSY_SAMPLES):
            if i:
                time.sleep(BUSY_STEP)
            rc, out, _ = CMED._run(["nvidia-smi", "-i", str(card), "--query-gpu=utilization.gpu,memory.free",
                                    "--format=csv,noheader,nounits"], 20)
            try:
                util, free = out.strip().splitlines()[0].split(",")
                got.append((float(util), float(free)))
            except (ValueError, IndexError):
                return f"GPU {card} 상태를 읽지 못함(nvidia-smi rc {rc})"
        util, free = (sorted(x)[len(x) // 2] for x in zip(*got))
        if util >= float(self.cfg["busy_util"]):
            return f"GPU {card} 사용률 {util:.0f}% — 다른 작업이 쓰는 중"
        if free < float(self.cfg["min_free_mb"]):
            return f"GPU {card} 빈 메모리 {free:.0f}MB < {self.cfg['min_free_mb']}MB — 다른 작업이 메모리를 잡고 있음"
        return ""

    def start(self):
        """→ '' 또는 못 쓰는 사유."""
        q = self._alive()
        if q is not None:
            return "ComfyUI 에 다른 작업이 줄 서 있음" if q.get("queue_running") or q.get("queue_pending") else ""
        root = str(self.cfg.get("root") or "")
        if not os.path.isfile(os.path.join(root, "main.py")):
            return f"ComfyUI 자리 없음({root or '값 칸 studio.comfy.root 빈 값'})"
        why = self._gpu_why()
        if why:
            return why
        py = self.cfg.get("python") or os.path.join(root, ".venv", "Scripts" if os.name == "nt" else "bin", "python.exe" if os.name == "nt" else "python")
        io = {k: os.path.join(self.wd, "_comfy_" + k) for k in ("output", "input", "temp")}
        for p in io.values():
            os.makedirs(p, exist_ok=True)
        self.logf = open(os.path.join(self.wd, "comfy.log"), "wb")
        env = dict(os.environ, CUDA_DEVICE_ORDER="PCI_BUS_ID", CUDA_VISIBLE_DEVICES=str(self.cfg["gpu"]))
        try:
            self.proc = subprocess.Popen([py, "main.py", "--listen", "127.0.0.1", "--port", str(int(self.cfg["port"])), "--disable-auto-launch"]
                                         + [a for k, p in io.items() for a in (f"--{k}-directory", p)],
                                         cwd=root, env=env, stdin=subprocess.DEVNULL, stdout=self.logf, stderr=subprocess.STDOUT, creationflags=_NW,
                                         start_new_session=os.name != "nt")
        except OSError as e:
            return f"ComfyUI 를 켜지 못함({type(e).__name__})"
        end = time.time() + float(self.cfg["start_timeout"])
        while time.time() < end:
            if self._alive() is not None:
                return ""
            if self.proc.poll() is not None:
                return f"ComfyUI 가 켜지다 꺼짐(rc {self.proc.returncode} · comfy.log)"
            time.sleep(1)
        return "ComfyUI 가 제때 켜지지 않음"

    def stop(self):
        if self.proc and self.proc.poll() is None:
            CE._kill_tree(self.proc.pid)
            try:
                self.proc.wait(20)
            except subprocess.TimeoutExpired:
                pass
        if self.logf:
            self.logf.close()

    def upload(self, path):
        b = "----council" + os.urandom(8).hex()
        name = f"council_{os.urandom(4).hex()}{os.path.splitext(path)[1].lower()}"
        with open(path, "rb") as fh:
            body = (f'--{b}\r\nContent-Disposition: form-data; name="image"; filename="{name}"\r\nContent-Type: application/octet-stream\r\n\r\n'
                    ).encode() + fh.read() + f"\r\n--{b}--\r\n".encode()
        r = json.loads(_http(self.url + "/upload/image", body, {"Content-Type": f"multipart/form-data; boundary={b}"}, 120))
        return (r["subfolder"] + "/" if r.get("subfolder") else "") + r["name"]

    def run(self, g, timeout):
        """그래프 1건 → (파일 바이트, 확장자). 실패는 RuntimeError(사유)."""
        try:
            r = json.loads(_http(self.url + "/prompt", json.dumps({"prompt": g}).encode(), {"Content-Type": "application/json"}))
        except urllib.error.HTTPError as e:
            raise RuntimeError("ComfyUI 가 거부함: " + e.read().decode("utf-8", "replace")[:400])
        pid, end = r["prompt_id"], time.time() + timeout
        while True:
            h = json.loads(_http(f"{self.url}/history/{pid}")).get(pid)
            if h:
                break
            if self.proc and self.proc.poll() is not None:
                raise RuntimeError("ComfyUI 가 도중에 꺼짐")
            if time.time() > end:
                for path, body in (("/queue", {"delete": [pid]}), ("/interrupt", {"prompt_id": pid})):       # 이 일만 거둔다
                    try:
                        _http(self.url + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
                    except OSError:
                        pass
                raise RuntimeError(f"생성 시간 초과({timeout:.0f}초)")
            time.sleep(1)
        st = h.get("status") or {}
        if st.get("status_str") != "success":
            er = [m[1] for m in st.get("messages") or [] if "error" in str(m[0])]
            raise RuntimeError("생성 실패: " + str((er[0] if er else {}).get("exception_message") or "사유 없음").strip()[:300])
        for o in (h.get("outputs") or {}).values():
            for v in o.values():
                for f in v if isinstance(v, list) else ():
                    if isinstance(f, dict) and f.get("filename"):
                        q = urllib.parse.urlencode({k: f.get(k) or "" for k in ("filename", "subfolder", "type")})
                        return _http(f"{self.url}/view?{q}", timeout=300), os.path.splitext(f["filename"])[1].lower()
        raise RuntimeError("생성은 끝났으나 결과 파일이 없음")


def gen_batch(req, wd):
    """생성 묶음 — tasks 차례대로. 결과 파일 이름 = <name><확장자>. 한 건이 실패해도 나머지는 계속한다."""
    cfg = _merge(DEFAULT["comfy"], req.get("comfy"))
    cf, res = Comfy(cfg, wd), {}
    end = time.time() + float(req.get("deadline_s") or 3600)
    try:
        why = cf.start()
        if why:
            return dict(ok=False, why=why, results={})
        for t in req["tasks"]:
            t0 = time.time()
            try:
                left = end - t0
                if left < 10:
                    raise RuntimeError("묶음 시간 상한")
                src = t.get("src") or ""
                if src in res:                                       # 앞 작업의 결과를 이어받음
                    if not res[src].get("file"):
                        raise RuntimeError("앞 단계 실패")
                    src = res[src]["file"]
                up = cf.upload(os.path.join(wd, src)) if src else ""
                data, ext = cf.run(graph(t["kind"], cfg["models"], t, up), min(left, float(cfg["task_timeout"][t["kind"]])))
                fn = t["name"] + ext
                with open(os.path.join(wd, fn), "wb") as fh:
                    fh.write(data)
                r = dict(file=fn, sec=round(time.time() - t0, 1))
                if t["kind"] in ("i2v", "upvid"):
                    fr = CMED.frames6(os.path.join(wd, fn), wd, t["name"])
                    r.update(strip=fr["strip"], inspect=fr["inspect"])
                res[t["name"]] = r
            except (RuntimeError, OSError, ValueError, KeyError) as e:
                res[t["name"]] = dict(err=(str(e) or type(e).__name__)[:300], sec=round(time.time() - t0, 1))
        return dict(ok=any(r.get("file") for r in res.values()), results=res)
    finally:
        cf.stop()


# ================================================================== 작업자 쪽 — 합성
def speak(text, base, voice, env=None):
    """내레이션 한 줄 → (소리 파일 또는 '', 쪽지). voice.command 가 있으면 로컬 음성 모델 — 받아쓰기로 확인해 잘못 읽었으면 seed 를 바꿔 다시 하고,
       끝내 못 만들면 edge-tts 로 떨어진다(쪽지에 남김)."""
    cmd, note = voice.get("command") or [], ""
    if cmd:
        CE._w(base + ".txt", text)
        best = ("", -1.0)
        for i in range(max(1, int(voice.get("tries") or 3))):
            wav = f"{base}_{i}.wav"
            val = dict(text_file=base + ".txt", out=wav, name=str(voice.get("name") or ""), seed=str(7 + i))
            rc, o, _ = CMED._run([re.sub(r"\{(text_file|out|name|seed)\}", lambda m: val[m[1]], str(a)) for a in cmd], float(voice.get("timeout") or 300), env=env)
            if rc != 0 or not CMED.inspect(wav).get("duration"):
                note = o[-160:]
                continue
            tr = CMED.transcribe(wav)
            sim = CMED.similar(text, tr.get("text") or "") if not tr.get("err") else None
            if sim is None or sim > best[1]:
                best = (wav, 1.0 if sim is None else sim)
            if best[1] >= float(voice.get("min_match") or 0.9):
                break
        if best[0]:
            return best[0], "" if best[1] >= float(voice.get("min_match") or 0.9) else f"발음 확인 {best[1]:.0%} — 들어 볼 것"
        note = f"지정한 음성 실패({note}) — edge-tts 로 대신함"
    ok, _, o = CMED.tts(text, base + ".mp3", voice.get("edge") or None)
    return (base + ".mp3", note) if ok else ("", (note + " · " + o[-80:]).strip(" ·"))


def cue_lines(text, width=16):
    """자막 줄 나누기 — 문장부호에서 먼저 끊고, 그래도 길면 가운데에 가까운 띄어쓰기에서 끊는다(낱말 하나만 남는 줄을 만들지 않는다)."""
    def half(t):
        gaps = [i for i, ch in enumerate(t) if ch == " "]
        if len(t) <= width or not gaps:
            return [t]
        k = min(gaps, key=lambda i: abs(i - len(t) / 2))
        return half(t[:k]) + half(t[k + 1:])
    out = []
    for part in re.findall(r"\S.*?(?:[,.?!…](?=\s)|$)", re.sub(r"\s+", " ", text or "").strip()):
        if out and len(out[-1]) + 1 + len(part) <= width:
            out[-1] += " " + part
        else:
            out += half(part)
    return out


def speech_span(path, dur):
    """소리 파일 → (말이 시작하는 때, 끝나는 때, [쉼이 끝나는 때]). 재지 못하면 전체."""
    _, o, _ = CMED._run([CMED.find_tool("ffmpeg"), "-hide_banner", "-i", path, "-af", "silencedetect=noise=-38dB:d=0.12", "-f", "null", "-"], 60)
    gaps = [(max(0.0, float(a)), float(b)) for a, b in re.findall(r"silence_start: (-?[\d.]+).*?silence_end: ([\d.]+)", o or "", re.S)]
    a = next((e for b, e in gaps if b < 0.05), 0.0)
    z = next((b for b, e in gaps if e > dur - 0.08), dur)
    tail = re.findall(r"silence_start: (-?[\d.]+)", o or "")
    if len(tail) > len(gaps):                                                # 끝까지 조용하면 silence_end 가 나오지 않는 ffmpeg 판도 있다
        z = min(z, float(tail[-1]))
    return (a, z, [e for b, e in gaps if b > a and e < z]) if z - a > 0.3 else (0.0, dur, [])


def cues(text, t0, dur, width=16, lines=None, pauses=()):
    """내레이션 → 자막 줄. 글자 수에 맞춰 시간을 나누고, 가까운 쉼(pauses — t0 기준 초)이 있으면 말이 다시 시작하는 때에 맞춘다.
       lines = 편집 부서가 정한 줄 — 내레이션과 글자가 같을 때만 쓴다."""
    flat = lambda t: re.sub(r"\s+", "", t)
    parts = lines if lines and flat("".join(lines)) == flat(text or "") else cue_lines(text, width)
    tot, cut, n = sum(len(p) for p in parts) or 1, [0.0], 0
    for p in parts[:-1]:
        n += len(p)
        want = dur * n / tot
        near = [x for x in pauses if abs(x - want) < 0.7 and x > cut[-1] + 0.3]
        cut.append(min(near, key=lambda x: abs(x - want)) if near else max(want, cut[-1]))
    cut.append(dur)
    return [dict(start=t0 + a, end=t0 + b, text=p) for p, a, b in zip(parts, cut, cut[1:])]


CAMERAS = {                                 # 카메라 움직임 — zoompan 의 (배율, x 자리 0~1) · {p} = 0→1 진행
    "hold": ("1", "0.5"), "push_in": ("1+0.10*{p}", "0.5"), "pull_out": ("1.10-0.10*{p}", "0.5"),
    "pan_left": ("1.10", "1-{p}"), "pan_right": ("1.10", "{p}"),
}
CUTS = {"cut": "", "dissolve": "fade", "fade": "fadeblack"}      # 앞 컷에서 이 컷으로 넘어오는 꼴 → ffmpeg xfade 이름
CUT_SEC = 0.5


def assemble(req, wd):
    """컷(영상 또는 정지 그림) + 내레이션 → 카메라·장면 전환·자막을 넣은 완성 영상 1개(이름 = req.out).
       → dict(video, preview, strip, inspect, ok, defects, notes)."""
    ff = CMED.find_tool("ffmpeg")
    if not ff:
        return dict(ok=False, defects=["ffmpeg 없음"])
    W, H = req["size"]
    nm, fps, clips = req.get("out") or "st_final", 30, req["clips"]
    env = dict(os.environ, CUDA_DEVICE_ORDER="PCI_BUS_ID", CUDA_VISIBLE_DEVICES=str(free_card(req.get("gpu", 0))))      # 음성 모델은 생성 GPU 에서, 그 카드가 바쁘면 빈 카드에서(ComfyUI 는 이미 꺼진 뒤)
    notes, subs, at, spoken, ins, chain, when = [], [], 0.0, False, [], [], []
    for i, c in enumerate(clips):
        src, base = os.path.join(wd, c["file"]), float(c["sec"])
        voc, say = "", 0.0
        if c.get("narration"):
            if c.get("said"):                                          # 부른 기기에서 미리 읽어 둔 소리
                voc, note = (os.path.join(wd, c["said"][0]) if c["said"][0] else ""), c["said"][1]
            else:
                voc, note = speak(c["narration"], os.path.join(wd, f"{nm}_say_{i}"), req.get("voice") or {}, env)
            say = float(CMED.inspect(voc).get("duration") or 0) if voc else 0.0
            if note or not say:
                notes.append(f"{c['id']} {note}" if say else f"{c['id']} 음성 실패({note})")
        spoken = spoken or bool(say)
        dur = max(base, say + 0.5)
        if dur > float(req["clip_max_sec"]):
            notes.append(f"{c['id']} 내레이션이 길어 잘림({say:.1f}초)")
            dur = float(req["clip_max_sec"])
        n = int(round(dur * fps))
        dur = n / fps
        xf = CUTS.get(clips[i + 1].get("cut") or "cut", "") if i + 1 < len(clips) else ""
        long = n + (int(CUT_SEC * fps) if xf else 0)                    # 겹쳐 넘기는 몫만큼 화면을 더 만든다 — 전체 길이와 소리 자리는 그대로
        still = c["file"].lower().endswith((".png", ".jpg", ".jpeg", ".webp"))
        cam = c.get("camera") if c.get("camera") in CAMERAS else "hold"
        if still and cam == "hold":                                     # 편집 부서는 움직이는 영상을 보고 hold 를 고른다 — 정지 그림이 되면 화면이 멈춘다
            cam = "push_in"
        k = 2 if still or cam != "hold" else 1                          # 배율을 바꿀 때는 두 배 크기에서 — 떨림을 줄인다
        vf = f"scale={k * W}:{k * H}:force_original_aspect_ratio=increase:flags=lanczos,crop={k * W}:{k * H}"
        if not still:
            vf = f"fps={fps},tpad=stop_mode=clone:stop_duration={long / fps:.2f}," + vf
        if k > 1:
            z, x = (e.format(p=f"min(on/{n},1)") for e in CAMERAS[cam])
            vf += f",zoompan=z='{z}':x='(iw-iw/zoom)*({x})':y='(ih-ih/zoom)/2':d={long if still else 1}:s={W}x{H}:fps={fps}"
        seg, wav = os.path.join(wd, f"{nm}_seg_{i}.mp4"), os.path.join(wd, f"{nm}_seg_{i}.wav")
        rc, o, _ = CMED._run([ff, "-y", "-v", "error", "-i", src, "-vf", vf + ",setsar=1,format=yuv420p", "-an", "-frames:v", str(long), "-r", str(fps),
                              "-c:v", "libx264", "-crf", "16", "-preset", "fast", seg], 600)
        if rc == 0:
            rc, o, _ = CMED._run([ff, "-y", "-v", "error"] + (["-i", voc] if say else ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"])
                                 + ["-af", ("adelay=200:all=1," if say else "") + "aresample=48000,aformat=channel_layouts=stereo,apad", "-t", f"{dur:.4f}", wav], 120)
        if rc != 0 or not os.path.isfile(wav):
            return dict(ok=False, defects=[f"{c['id']} 합성 실패"], notes=notes + [o[-200:]])
        ins += ["-i", os.path.basename(seg), "-i", os.path.basename(wav)]
        chain.append(f"[{2 * i}:v]settb=AVTB,setpts=PTS-STARTPTS,setsar=1[s{i}]")
        if i:
            pf = CUTS.get(c.get("cut") or "cut", "")
            chain.append(f"[v{i - 1}][s{i}]" + (f"xfade=transition={pf}:duration={CUT_SEC}:offset={at:.4f}" if pf else "concat=n=2:v=1") + f",fps={fps},settb=AVTB,setsar=1,format=yuv420p[v{i}]")
        else:
            chain.append("[s0]null[v0]")
        if c.get("narration") or c.get("caption"):
            a, z, rest = speech_span(voc, say) if say else (0.0, dur - 0.2, [])
            lead = at + a + (0.2 if say else 0.0)
            subs += cues(c.get("narration") or c["caption"], lead, min(z - a + (0.15 if say else 0.0), at + dur - lead), lines=c.get("lines"), pauses=[x - a for x in rest])
        when.append(dict(id=c["id"], start=round(at, 2), end=round(at + dur, 2), still=still))
        at += dur
    last = f"[v{len(clips) - 1}]"
    if subs:
        CE._w(os.path.join(wd, nm + ".srt"), CMED.srt(subs))
        px = 288 / H                                                    # srt 의 기준 높이 288 에 맞춘 글자 크기
        chain.append(f"{last}subtitles={nm}.srt:force_style='FontName=Malgun Gothic,Bold=1,FontSize={0.066 * min(W, H) * px:.1f},"      # 반투명 바탕 상자 — 밝은 반사광 위에서도 읽힌다
                     f"BorderStyle=3,Outline={0.012 * min(W, H) * px:.1f},OutlineColour=&H70000000,Shadow=0,MarginV={0.07 * H * px:.0f}'[vo]")
        last = "[vo]"
    chain.append("".join(f"[{2 * i + 1}:a]" for i in range(len(clips))) + f"concat=n={len(clips)}:v=0:a=1"
                 + (",loudnorm=I=-14:TP=-1.5:LRA=11" if spoken else "") + "[a]")      # 소리가 없는 영상에 음량 맞춤을 걸면 값이 깨져(NaN) 인코딩이 실패한다
    out = os.path.join(wd, nm + ".mp4")
    rc, o, _ = CMED._run([ff, "-y", "-v", "error"] + ins + ["-filter_complex", ";".join(chain), "-map", last, "-map", "[a]", "-t", f"{at:.4f}",
                          "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", "-ar", "48000", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out], 900, cwd=wd)
    if rc != 0 or not os.path.isfile(out):
        return dict(ok=False, defects=["완성 영상 인코딩 실패"], notes=notes + [o[-200:]])
    fr = CMED.frames6(out, wd, nm, max(6, 3 * len(clips)))
    ok, bad = CMED.judge_media(fr["inspect"], dict(sec=round(at, 2), width=W, height=H, audio=True))
    bad = bad + [n for n in notes if "음성 실패" in n or "잘림" in n]
    return dict(ok=not bad, defects=bad, notes=notes, video=nm + ".mp4", preview=CMED.preview(out, wd, nm), strip=fr["strip"],
                srt=nm + ".srt" if subs else "", shots=when, inspect=fr["inspect"])


def worker_main(req, wd):
    """작업자 들머리(부른 기기 안 또는 council_media.REMOTE_PY_WIN 의 studio 명령)."""
    try:
        return assemble(req, wd) if req.get("op") == "assemble" else gen_batch(req, wd)
    except Exception as e:
        why = f"{type(e).__name__}: {e}"[:300]
        return dict(ok=False, why=why, defects=[why], results={})


# ================================================================== 부른 쪽 — 작업자에게 보내기
def _stage(job, label):
    d = os.path.join(CMED.local_media_root(), "studio", f"{job['id']}_{label}")
    os.makedirs(d, exist_ok=True)
    return d


def dispatch(job, label, req, files, out_dir, where, timeout):
    """묶음 1건 — 이 기기면 바로, 윈도 작업자면 push → studio → pull. 결과 파일은 out_dir 로. 산출 이름은 모두 st_ 로 시작한다."""
    st = _stage(job, label)
    for f in files:
        shutil.copy2(f, os.path.join(st, os.path.basename(f)))
    req = dict(req, deadline_s=timeout)
    if where.get("where") == "local":
        r = worker_main(req, st)
        for f in os.listdir(st):
            if f.startswith("st_") and os.path.isfile(os.path.join(st, f)):
                shutil.copy2(os.path.join(st, f), os.path.join(out_dir, f))
        return dict(r, worker=CMED.host())
    hc = CMED.host_cfg(where.get("host"))
    base = dict(worker=where.get("host"))
    with CMED._WIN_SEM:
        w2 = CMED._recheck(where, hc)
        if w2.get("where") != "remote":
            return dict(base, ok=False, why=w2.get("why", ""), defects=[w2.get("why", "")], results={})
        w2 = CMED._sync_before(w2, hc)
        sync = w2.get("code_sync") or {}
        CE._w(os.path.join(st, "studio_req.json"), json.dumps(req, ensure_ascii=False))
        args = dict(dir=f"~/council_worker/{job['id']}_{label}")
        rc, _, err = CMED.ssh_call(w2["ssh"], "push", args, stdin=CMED.base64.b64encode(CMED._tar_dir(st)), timeout=300, hc=hc)
        if rc != 0:
            why = f"작업자 보내기 실패: {err[:200]}"
            return dict(base, ok=False, why=why, defects=[why], results={}, code_sync=sync)
        rc, out, err = CMED.ssh_call(w2["ssh"], "studio", dict(args, multiai=hc["multiai"]), timeout=timeout + 240, hc=hc)
        try:
            r = json.loads(out.decode("utf-8", "replace").strip().splitlines()[-1])
        except (ValueError, IndexError):
            why = f"작업자 응답 못 읽음: {(err or '')[:200]}"
            r = dict(ok=False, why=why, defects=[why], results={})
        rc, tb, err = CMED.ssh_call(w2["ssh"], "pull", dict(args, sub=".", prefix="st_"), timeout=600, hc=hc)
        if rc != 0 or not CMED._untar_b64(tb, out_dir):
            if r.get("ok"):
                r.update(ok=False, why="작업자 당겨오기 실패", defects=["작업자 당겨오기 실패"])
        return dict(r, code_sync=sync, **base)


# ================================================================== 좌석 말 읽기
def parse_json(text):
    """좌석 답에서 JSON 객체 하나 — ```json 블록이 앞서고, 없으면 첫 { 부터."""
    t = text or ""
    for m in list(re.finditer(r"```(?:json)?\s*\n(.*?)```", t, re.S))[::-1]:
        try:
            v = json.loads(m.group(1))
            if isinstance(v, dict):
                return v
        except ValueError:
            pass
    dec = json.JSONDecoder()
    for m in re.finditer(r"\{", t):
        try:
            v = dec.raw_decode(t, m.start())[0]
            if isinstance(v, dict):
                return v
        except ValueError:
            continue
    return {}


def _s(v, n=600):
    return re.sub(r"\s+", " ", str(v or "")).strip()[:n]


def _rows(v):
    return [x for x in v if isinstance(x, dict)] if isinstance(v, list) else []


def clean_plan(p, n):
    """감독 답 → 제작표(컷 1~n) 또는 None. 컷 이름은 기계가 S1… 로 다시 매긴다."""
    shots = [dict(id=f"S{i + 1}", scene=_s(x.get("scene")), goal=_s(x.get("goal"), 300), motion=_s(x.get("motion"), 300),
                  narration=_s(x.get("narration"), 200), caption=_s(x.get("caption"), 60))
             for i, x in enumerate([x for x in _rows(p.get("shots")) if _s(x.get("scene"))][:n])]
    if not shots:
        return None
    return dict(title=_s(p.get("title"), 80) or "제목 없음", concept=_s(p.get("concept")), style=_s(p.get("style")), cast=_s(p.get("cast"), 500),
                palette=[_s(x, 20) for x in p.get("palette") or [] if isinstance(x, str)][:6] if isinstance(p.get("palette"), list) else [],
                avoid=_s(p.get("avoid"), 300), adopted=[_s(x, 200) for x in p.get("adopted") or [] if isinstance(x, str)][:8]
                if isinstance(p.get("adopted"), list) else [], shots=shots)


RULES = ("지킬 것: 실제 인물의 얼굴·이름, 기존 캐릭터·작품·브랜드·로고를 쓰거나 본뜨지 않는다. 그림 안에 글자를 넣지 않는다"
         "(생성 모델이 글자를 망가뜨린다). 브리프에 없는 사실을 지어내 내레이션에 넣지 않는다.")


def _json_ask(shape):
    return f"\n[내는 꼴 — 기계가 읽는다] 아래 꼴의 JSON 하나만 ```json 블록으로 낸다. 파일은 만들지 않는다.\n```json\n{shape}\n```"


def _brief(job, sp, form):
    a = (job.get("_r5m") or {}).get("assumed") or []
    return (f"[브리프]\n{CE._task(job)}\n\n[만들 것] " + (f"영상 1편 — {sp['shots']}컷 이내 · 컷당 {sp['sec']}초" if form == "video" else f"이미지 {sp['shots']}장")
            + f" · 비율 {sp['aspect']}\n" + ("[가정한 것]\n" + "\n".join("- " + x for x in a) + "\n" if a else "") + RULES + "\n")


def _plan_text(plan):
    return "[제작표 — 모두 이것을 따른다]\n" + json.dumps({k: plan[k] for k in ("title", "concept", "style", "cast", "palette", "avoid", "shots")},
                                                ensure_ascii=False, indent=1) + "\n"


# ================================================================== 단계
def each(keys, fn):
    """좌석마다 동시에 fn(좌석) → {좌석: 결과}. 한 좌석의 예외가 나머지를 멈추지 않는다."""
    out = {}

    def one(k):
        try:
            out[k] = fn(k)
        except Exception as e:
            CE.A("_log")(f"[studio] {k} 예외 — {type(e).__name__}: {e}")
            out[k] = None
    ths = [threading.Thread(target=one, args=(k,), daemon=True) for k in keys]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    return out


def seat_ws(job, k, prompt, phase, label, ws, write=False, **cfg):
    """작업 폴더를 준 좌석 호출(그림 보기·그림 저장) — 이 호출이 끝나면 좌석 설정을 되돌린다."""
    with CE.A("LOCK"):
        saved = job["cfg"].get(k)
        job["cfg"][k] = dict(saved or {}, _ws=ws, _ws_write="1" if write else "", **cfg)
    try:
        return CE.seat(job, k, prompt, phase, label)
    finally:
        with CE.A("LOCK"):
            job["cfg"][k] = saved


def ideas(job, sp, form, c):
    """① 동시에 — 조사 좌석은 자료 조사, 나머지는 각자 기획안. → ({좌석: 안}, {좌석: 조사 결과})."""
    dig = [k for k in c["crew"].get("research") or [] if k in job["engines"]]
    dig = dig if len(dig) < len(job["engines"]) else []

    def one(k):
        if k in dig:
            ok, out, _ = CE.seat(job, k, "[합의부 Design 팀 제작 — ① 자료 조사] 여러 좌석이 한 작품을 함께 만든다. 너는 검색을 맡는다. 브리프에 나오는 장소·사물·시대·날씨가 "
                                 "실제로 어떻게 생겼는지 찾아, 그림으로 그릴 때 틀리기 쉬운 것과 알아보게 하는 특징을 적는다. 찾지 못한 것은 적지 않는다.\n" + _brief(job, sp, form)
                                 + _json_ask('{"facts": [{"fact": "눈에 보이는 특징 한 줄", "source": "주소"}]}'), "std_research", "자료 조사")
            return [dict(fact=_s(x.get("fact"), 300), source=_s(x.get("source"), 300)) for x in _rows(parse_json(out).get("facts")) if _s(x.get("fact"))][:10] if ok else []
        ok, out, _ = CE.seat(job, k, "[합의부 Design 팀 제작 — ① 기획 회의] 여러 좌석이 한 작품을 함께 만든다. 지금은 각자 방향 하나를 낸다.\n"
                             + _brief(job, sp, form)
                             + _json_ask('{"concept": "핵심 생각 두세 문장", "style": "화풍·빛·질감·카메라", "palette": ["#RRGGBB"], '
                                         '"shots": ["컷마다 한 줄"], "risk": "생성 모델이 망치기 쉬운 것과 피하는 법"}'), "std_idea", "기획 회의")
        return parse_json(out) if ok else {}
    r = each(job["engines"], one)
    return {k: v for k, v in r.items() if k not in dig and v and v.get("concept")}, {k: v for k, v in r.items() if k in dig and v}


def direct(job, sp, form, got, c, facts=()):
    """감독 통합 → (제작표, 감독 좌석). 작가는 가린다."""
    keys = CE.shuffled(got, job["id"] + "i")
    txt = "\n".join(f"[안 {i + 1}]\n{json.dumps(got[k], ensure_ascii=False)[:2500]}" for i, k in enumerate(keys))
    narr = ('"motion": "컷 안의 움직임과 카메라", "narration": "한국어 내레이션 한 문장(없으면 빈 글)", "caption": "내레이션이 없을 때 자막", ' if form == "video" else "")
    p = ("[합의부 Design 팀 제작 — ② 감독 통합] 네가 감독이다. 아래 안들(작가는 가렸다)에서 좋은 것을 골라 제작표 하나로 합친다. 어중간하게 섞지 말고 "
         "한 방향을 정한 뒤 다른 안의 장점을 붙인다.\n" + _brief(job, sp, form) + txt + "\n"
         + ("[조사 자료 — 맞는 것만 scene 에 넣는다]\n" + "\n".join(f"- {x['fact']}" for x in facts) + "\n" if facts else "")
         + f"컷은 {sp['shots']}개 이내. style 은 모든 컷에 그대로 붙으니 영어로, 화풍·빛·렌즈·질감을 구체적으로 쓴다. "
         "cast 도 모든 컷에 그대로 붙는다 — 여러 컷에 나오는 주 피사체의 변하지 않는 모습(형태·비율·재질·색·딸린 것)을 영어로 못박아 컷마다 다른 것으로 보이지 않게 한다. "
         "넣지 말라는 것이 있으면 없는 상태를 보이는 말로 적는다(예: 창문 금지 → smooth unbroken wall)."
         + (f" 내레이션은 컷마다 소리 내어 {sp['sec']}초 안에 읽힐 길이(약 {sp['sec'] * 5}자)로 쓴다." if form == "video" else "")
         + _json_ask('{"title": "", "concept": "", "style": "English", "cast": "English", "palette": ["#RRGGBB"], "avoid": "", "shots": [{"goal": "이 컷이 전할 것", '
                     '"scene": "보이는 것 — 주 피사체·배경·구도", ' + narr + '"order": 1}], "adopted": ["안 2에서 가져온 것 — 까닭"]}'))
    for k in [x for x in c["director"] if x in job["engines"]] + [x for x in got if x not in c["director"]]:
        ok, out, _ = CE.seat(job, k, p, "std_direct", "감독 통합")
        plan = clean_plan(parse_json(out), sp["shots"]) if ok else None
        if plan:
            plan["idea_order"] = keys
            return plan, k
    return None, ""


def assign(shots, authors):
    """컷 ↔ 좌석 — 컷이 좌석보다 많거나 같으면 나눠 맡고, 적으면 모든 좌석이 일을 맡도록 같은 컷을 겹쳐 맡긴다."""
    n = max(len(shots), len(authors)) if authors else 0
    out = {a: [] for a in authors}
    for i in range(n):
        out[authors[i % len(authors)]].append(shots[i % len(shots)]["id"])
    return out


def craft(job, sp, form, plan, who):
    """분담 제작 — 맡은 컷의 생성 지시문 → [{shot, author, prompt, motion}]."""
    def one(k):
        mine = [s["id"] for s in plan["shots"] if s["id"] in who[k]]
        ok, out, _ = CE.seat(job, k, f"[합의부 Design 팀 제작 — ③ 분담 제작] 네가 맡은 컷: {', '.join(mine)}. 이 컷들의 생성 지시문을 쓴다.\n"
                             + _brief(job, sp, form) + _plan_text(plan)
                             + "prompt 는 글→그림 모델이 그대로 읽는 영어 60~120낱말: 주 피사체 → 행동·상태 → 배경 → 구도·렌즈 → 빛 → 질감. "
                             "style 과 cast 는 기계가 뒤에 붙이니 되풀이하지 않고, cast 와 어긋나는 모습을 쓰지 않는다. 부정문(no ~) 대신 보여야 할 것을 쓴다."
                             + (" motion 은 그 그림에서 시작해 움직일 것을 영어 한두 문장으로(움직임은 한 가지, 카메라는 천천히)." if form == "video" else "")
                             + _json_ask('{"shots": [{"id": "S1", "prompt": "English", "motion": "English"}]}'), "std_craft", "분담 제작")
        rows = _rows(parse_json(out).get("shots")) if ok else []
        return [dict(shot=r["id"], author=k, prompt=_s(r.get("prompt"), 1500), motion=_s(r.get("motion"), 400))
                for r in rows if r.get("id") in mine and _s(r.get("prompt"))]
    return [x for v in each([a for a in who if who[a]], one).values() for x in v or []]


def _styled(plan, prompt):
    return prompt.rstrip(". ") + ". " + (plan["cast"].rstrip(". ") + ". " if plan["cast"] else "") + plan["style"] + (" Color palette: " + ", ".join(plan["palette"]) + "." if plan["palette"] else "")


def codex_picks(crafts, alone, shots=()):
    """Codex 가 그릴 지시문 — 컷마다 1개(Codex 가 쓴 것이 앞선다: 그래야 다른 두 회사가 채점할 수 있다).
       Codex 가 맡지 않은 컷은 제작표의 장면 글로 그린다(다른 좌석의 지시문을 그리면 채점할 수 있는 회사가 하나만 남는다). alone(ComfyUI 를 못 씀)이면 다른 좌석의 지시문도 그려 고를 후보를 남긴다 — 컷을 고루 채우며 CODEX_MAX 장까지."""
    by = {}
    if not alone:
        own = {x["shot"] for x in crafts if x["author"] == "codex"}
        crafts = crafts + [dict(shot=s["id"], author="codex", prompt=s["scene"] + (f" ({s['goal']})" if s["goal"] else ""), motion=s["motion"]) for s in shots if s["id"] not in own]
    for x in sorted(crafts, key=lambda x: x["author"] != "codex"):
        by.setdefault(x["shot"], []).append(x)
    rounds = max(map(len, by.values()), default=0) if alone else 1
    out = [xs[i] for i in range(rounds) for xs in by.values() if i < len(xs)]
    return out[:max(CODEX_MAX, len(by))]


def codex_images(job, plan, crafts, sp, gd, label, alone=False):
    """Codex 내장 그림 도구(구독 안)로 그린 후보. 도구가 없거나 파일이 안 생기면 빈 목록과 사유."""
    ws = _stage(job, label)
    todo = {f"{x['shot']}_{i}.png": x for i, x in enumerate(codex_picks(crafts, alone, plan["shots"]))}
    lines = []
    for n, x in todo.items():
        if x.get("edit"):                                                    # 부분 고침 — 앞 그림을 작업 폴더에 넣고 그것을 고치게 한다
            b = "base_" + n[:-4] + os.path.splitext(x["src"])[1]
            shutil.copy2(os.path.join(gd, x["src"]), os.path.join(ws, b))
            lines.append(f"- `{n}`: `{b}` 를 열어 이것만 고치고 나머지는 그대로 둔다 — {x['edit']}")
        else:
            lines.append(f"- `{n}`: {_styled(plan, x['prompt'])}")
    ok, out, _ = seat_ws(job, "codex", "[합의부 Design 팀 제작 — ④ 그림 생성] 내장 이미지 생성 도구로 아래 그림을 하나씩 만들어 이 작업 폴더에 적힌 이름으로 저장한다. "
                         f"비율 {sp['aspect']}. 코드·SVG·HTML 로 그려서 대신하지 않는다. 외부 API 키나 유료 서비스도 쓰지 않는다. 도구를 쓸 수 없으면 「그림 도구 없음」이라고만 답한다.\n"
                         + RULES + "\n모두 한 작품의 컷이다 — 여러 컷에 나오는 피사체는 같은 것으로 보이게, 먼저 만든 그림을 참고해 그린다.\n"
                         + (f"넣지 않을 것: {plan['avoid']}\n" if plan["avoid"] else "") + "\n".join(lines),
                         "std_codex_img", "그림 생성", ws, True, mode="deep")
    got = []
    for n, x in todo.items():
        p = os.path.join(ws, n)
        try:
            with open(p, "rb") as fh:
                good = bool(_IMG_HEAD.match(fh.read(12))) and os.path.getsize(p) > 20000
        except OSError:
            good = False
        if good:
            fn = f"st_{label}_{n}"
            shutil.copy2(p, os.path.join(gd, fn))
            got.append(dict(shot=x["shot"], authors=sorted({"codex", *(x.get("authors") or [x["author"]])}), owner=x["author"], prompt=x["prompt"], motion=x["motion"], file=fn, made="Codex 내장 그림 도구"))
    return got, "" if got else ("Codex 가 그림을 저장하지 않음 — " + _s(out, 160))


def comfy_images(job, plan, crafts, sp, gd, label, where, c, rnd):
    """ComfyUI 후보 — 새로 그림(image) 또는 앞 그림 고침(edit)."""
    W, H = ASPECTS[sp["aspect"]][0]
    tasks, meta, files = [], {}, []
    for i, x in enumerate(sorted(crafts, key=lambda x: bool(x.get("edit")))):
        for j in range(1 if x.get("edit") else int(c["candidates"])):
            nm = f"st_{label}_{i}_{j}"
            t = dict(name=nm, seed=rnd.randrange(2 ** 32))
            if x.get("edit"):
                t.update(kind="edit", prompt=x["edit"], src=x["src"])
                files.append(os.path.join(gd, x["src"]))
            else:
                t.update(kind="image", prompt=_styled(plan, x["prompt"]), w=W, h=H)
            tasks.append(t)
            meta[nm] = x
    r = dispatch(job, label, dict(op="gen", tasks=tasks, comfy=c["comfy"]), files, gd, where, 300 + 60 * len(tasks))
    got = [dict(shot=meta[n]["shot"], authors=meta[n].get("authors") or [meta[n]["author"]], owner=meta[n]["author"], prompt=meta[n]["prompt"],
                motion=meta[n]["motion"], file=v["file"], made="ComfyUI" + (" 고침" if meta[n].get("edit") else ""), sec=v.get("sec"))
           for n, v in (r.get("results") or {}).items() if v.get("file") and os.path.isfile(os.path.join(gd, v["file"]))]
    errs = sorted({v["err"] for v in (r.get("results") or {}).values() if v.get("err")})
    return got, r, r.get("why") or " / ".join(errs)[:300]


def generate(job, plan, crafts, sp, gd, label, where, c, rnd, notes, codex=True):
    """④ 두 길을 동시에 — ComfyUI 와 Codex 내장 그림 도구. → 후보 목록(이름은 기계가 섞어 붙임)."""
    ways = {}
    if where.get("where") in ("local", "remote"):
        ways["comfy"] = lambda _: comfy_images(job, plan, crafts, sp, gd, label, where, c, rnd)
    if codex and c["codex_image"] and "codex" in job["engines"]:
        ways["codex"] = lambda _: codex_images(job, plan, crafts, sp, gd, label + "x", "comfy" not in ways)
    res = each(ways, lambda k: ways[k](k))
    cand = []
    for k, r in res.items():
        if r is None:
            notes.append(f"{k} 생성 예외")
            continue
        cand += r[0]
        if r[-1]:
            notes.append(("ComfyUI: " if k == "comfy" else "") + r[-1])
        if k == "comfy":
            job["_r5q"].setdefault("runs", []).append(dict(label=label, worker=r[1].get("worker"), ok=r[1].get("ok"), code_sync=r[1].get("code_sync")))
    return cand


def name_cands(cands, seed):
    """같은 컷 안에서 순서를 섞어 S1-1, S1-2 … 로 — 파일 이름에서도 만든 길을 알 수 없게 한다."""
    by = {}
    for x in CE.shuffled(range(len(cands)), seed):
        by.setdefault(cands[x]["shot"], []).append(cands[x])
    for s, xs in by.items():
        for i, x in enumerate(xs):
            x["id"] = f"{s}-{i + 1}"
    return by


def review(job, sp, form, plan, cands, gd, phase, label, judges):
    """⑤ 교차 검수 — 자기 회사가 지시문을 쓰거나 그린 후보는 빼고 채점 → cand['by'][좌석] · ['mean'] · ['flags']."""
    comp = {k: CE._cm().company_of(k) for k in job["engines"]}
    ws = _stage(job, label)
    for x in cands:                                                          # 심사 폴더에는 가린 이름의 사본만
        x["view"] = x["id"] + os.path.splitext(x["file"])[1]
        shutil.copy2(os.path.join(gd, x["file"]), os.path.join(ws, x["view"]))
        x.update(by={}, flags=[])

    allow = {k: {x["id"] for x in cands if comp.get(k) not in {comp.get(a) for a in x["authors"]}} for k in judges}
    idx = {x["id"]: x for x in cands}

    def ask(k, mine):
        art = (job.get("_r5m") or {}).get("design_mode") == "keyart"
        detail = (" 그림을 열고 화면 어느 곳에 무엇이 어떻게 보이는지 note에 적는다. 보이지 않는 부분은 추정하지 않는다. "
                  "약속한 빛, 재질, 앞뒤 배치가 빗나가거나 그림에 글자가 있으면 fix에 적는다. " if art else "")
        ok, out, _ = seat_ws(job, k, "[합의부 Design 팀 제작 — ⑤ 교차 검수] 작업 폴더의 그림을 하나하나 직접 열어 보고 채점한다. 누가 만들었는지는 가렸다. "
                             "보지 못한 그림은 적지 않는다.\n" + detail + _brief(job, sp, form) + _plan_text(plan)
                             + "[후보] 이름의 앞부분이 컷이다: " + ", ".join(f"`{x['view']}`" for x in mine)
                             + "\n각 1~5점: fit(컷의 뜻에 맞는가) · quality(손·얼굴·사물 형태, 선명도, 완성도) · consistency(제작표의 스타일·팔레트, 다른 컷과 어울림). "
                             "5점은 흠을 찾지 못했을 때만 준다 — 브리프에 있는데 그림에서 잘 보이지 않는 것(날씨·장소·분위기)은 fit 에서 깎고 note 에 적는다. "
                             "copy 는 기존 작품·브랜드·실제 인물을 본떴을 때만 true. fix 는 이대로 쓰면 안 되는 결함(없으면 빈 글), note 는 한 줄 평."
                             + _json_ask('{"cands": [{"id": "S1-1", "fit": 4, "quality": 3, "consistency": 5, "copy": false, "fix": "", "note": ""}]}'),
                             phase, label, ws)
        good = {}
        for r in _rows(parse_json(out).get("cands")) if ok else []:
            i = str(r.get("id") or "").rsplit(".", 1)[0]
            sc = [r.get(s) for s in SCORES]
            if art and (not isinstance(r.get("copy"), bool) or not isinstance(r.get("fix"), str)
                        or not isinstance(r.get("note"), str) or not r["note"].strip()):
                continue
            if i in allow[k] and all(isinstance(v, (int, float)) and not isinstance(v, bool) and 1 <= v <= 5 for v in sc):
                good[i] = (r, sc)
        return good

    def one(k):
        mine = [x for x in cands if x["id"] in allow[k]]
        got = ask(k, mine) if mine else {}
        left = [x for x in mine if x["id"] not in got]
        if got and left:                                                     # 몇 개를 빠뜨린 좌석에게는 빠진 것만 한 번 더 묻는다
            got = {**ask(k, left), **got}
        return got
    for k, rows in each(judges, one).items():
        for i, (r, sc) in (rows or {}).items():
            idx[i]["by"][k] = dict(scores=sc, total=sum(sc), copy=r.get("copy") is True, fix=_s(r.get("fix"), 300), note=_s(r.get("note"), 240))
    for x in cands:
        v = list(x["by"].values())
        x["mean"] = round(sum(b["total"] for b in v) / len(v), 2) if v else None
        x["copy"] = any(b["copy"] for b in v)
        x["flags"] = [b["fix"] for b in v if b["fix"]]


def pick(cands):
    """컷 하나의 후보 → 가장 나은 것. 본뜸 지적이 있으면 뺀다 · 채점 없는 후보는 채점된 후보 뒤."""
    ok = [x for x in cands if not x.get("copy")]
    return sorted(ok, key=lambda x: (x["mean"] is None, -(x["mean"] or 0), len(x["flags"]), x["id"]))[0] if ok else None


def needs_fix(x, c):
    return x is None or (x["mean"] is not None and (x["mean"] < float(c["pass_mean"]) or bool(x["flags"])))


def fix_orders(job, sp, form, plan, todo, gd):
    """고침 지시 — 컷마다 앞 후보의 지시문을 쓴 좌석이 검수평을 읽고 다시 그릴지(regen) 부분만 고칠지(edit) 정한다."""
    by = {}
    for s, x in todo.items():
        by.setdefault(x["owner"], []).append(s)

    def one(k):
        rows = []
        for s in by[k]:
            x = todo[s]
            rows.append(f"- {s} · 앞 지시문: {x['prompt']}\n  검수: " + (" / ".join(f"[{b['total']}/15] {b['fix'] or b['note']}" for b in x["by"].values()) or "채점 없음")
                        + (" · 본뜸 지적 — 다른 모습으로 새로 그릴 것" if x.get("copy") else ""))
        ok, out, _ = CE.seat(job, k, "[합의부 Design 팀 제작 — 고침] 검수에서 걸린 컷을 고친다. 그림 대부분이 좋고 한두 곳만 틀렸으면 edit(고칠 것을 영어 명령문으로), "
                             "구도나 뜻이 틀렸으면 regen(지시문을 새로).\n" + _brief(job, sp, form) + _plan_text(plan) + "\n".join(rows)
                             + _json_ask('{"shots": [{"id": "S1", "mode": "regen", "prompt": "English full prompt", "edit": ""}]}'), "std_fix", "고침")
        res = []
        for r in _rows(parse_json(out).get("shots")) if ok else []:
            s = r.get("id")
            if s not in by[k]:
                continue
            x = todo[s]
            y = dict(shot=s, author=k, prompt=_s(r.get("prompt"), 1500) or x["prompt"], motion=x["motion"])
            if r.get("mode") == "edit" and _s(r.get("edit")) and not x.get("copy"):
                y.update(edit=_s(r["edit"]), src=x["file"], authors=sorted(set(x["authors"]) | {k}))
            res.append(y)
        return res
    return [x for v in each(by, one).values() for x in v or []]


def crew_of(job, c, dept):
    """부서를 맡을 좌석 차례 — 값 칸 순서대로, 이 질의에 들어온 좌석만."""
    return [k for k in c["crew"].get(dept) or [] if k in job["engines"]] or list(job["engines"])[:1]


DEPTS = {                                   # 부서 → (이름, 할 일, 내는 꼴)
    "motion": ("움직임 설계", "작업 폴더의 완성된 그림을 하나하나 열어 보고, 그 그림에서 시작해 무엇이 어떻게 움직일지 컷마다 쓴다. 그림에 실제로 있는 것만 움직인다. 영어 두세 문장으로 — "
               "주로 움직이는 것과 그 빠르기, 함께 따라 움직이는 배경(물결·안개·빛·머리카락 따위), 카메라. 화면이 멈춘 것처럼 보이지 않게 앞·중간·뒤 가운데 두 곳 이상이 움직이게 하되 "
               "형태가 무너질 큰 동작은 피한다. 건물·수평선처럼 단단한 것은 기울거나 흐르지 않고 제자리에 있다고 적고, 없던 빛·생물·물건이 나타날 말은 쓰지 않는다.", '{"shots": [{"id": "S1", "motion": "English"}]}'),
    "sound": ("내레이션", "제작표의 내레이션을 소리 내어 읽을 말로 다듬는다. 컷 사이가 한 사람의 말처럼 이어지게 하고, 설명문이나 표어처럼 들리는 말을 피하고, 쉬어 읽을 곳에 쉼표를 넣는다. "
              "브리프에 없는 사실은 넣지 않는다. 말이 없는 편이 나은 컷은 빈 글.", '{"shots": [{"id": "S1", "narration": "한국어"}]}'),
    "edit": ("편집", "작업 폴더의 그림을 보고 컷마다 길이(sec 2~5), 카메라(camera: hold·push_in·pull_out·pan_left·pan_right), 앞 컷에서 넘어오는 꼴(cut: cut·dissolve·fade)을 정한다. "
             "이웃한 컷에서 같은 피사체의 크기가 갑자기 달라지면 dissolve 로 잇거나 카메라로 맞춘다. 모든 컷에 같은 카메라를 쓰지 않는다. "
             "자막은 기계가 문장부호에서 끊는다 — 다르게 끊을 컷만 lines 에 지금 내레이션을 글자 그대로 줄로 나눠 적는다(한 줄 16자 안팎).",
             '{"shots": [{"id": "S1", "sec": 4, "camera": "push_in", "cut": "cut", "lines": []}]}'),
}


def dept_rows(dept, text, ids, sp):
    """부서 답 → {컷: 고친 칸}. 틀린 값은 버린다."""
    out = {}
    for r in _rows(parse_json(text).get("shots")):
        if r.get("id") not in ids:
            continue
        if dept == "motion" and _s(r.get("motion")):
            out[r["id"]] = dict(motion=_s(r["motion"], 600))
        elif dept == "sound" and isinstance(r.get("narration"), str):
            out[r["id"]] = dict(narration=_s(r["narration"], 200))
        elif dept == "edit":
            v = {}
            if r.get("camera") in CAMERAS:
                v["camera"] = r["camera"]
            if r.get("cut") in CUTS:
                v["cut"] = r["cut"]
            if r.get("sec") is not None:
                v["sec"] = _int(r["sec"], 2, 5, sp["sec"])
            ln = [_s(x, 40) for x in r["lines"] if isinstance(x, str) and _s(x)] if isinstance(r.get("lines"), list) else []
            if ln:
                v["lines"] = ln
            if v:
                out[r["id"]] = v
    return out


def crew_work(job, sp, form, plan, chosen, cut, gd, c, label, asks=None):
    """⑥ 부서 분업 — 움직임·소리·편집을 저마다 맡은 좌석이 동시에. asks = {부서: [시사 지적]} 이면 그 부서만 고친다. → {부서: (좌석, {컷: 칸})}."""
    ws = _stage(job, label)
    view = {}
    for s, x in chosen.items():
        view[s] = s + os.path.splitext(x["file"])[1]
        shutil.copy2(os.path.join(gd, x["file"]), os.path.join(ws, view[s]))
    now = "[지금 편집표]\n" + json.dumps([dict(id=s, **cut[s]) for s in chosen], ensure_ascii=False) + "\n"

    def one(dept):
        name, todo, shape = DEPTS[dept]
        for k in crew_of(job, c, dept):
            ok, out, _ = seat_ws(job, k, f"[합의부 Design 팀 제작 — ⑥ {name}] 너는 {name} 부서다. {todo}\n" + _brief(job, sp, form) + _plan_text(plan) + now
                                 + "[그림] " + ", ".join(f"`{v}`" for v in view.values()) + "\n"
                                 + ("[시사에서 온 고칠 점 — 이것만 고치고, 고칠 컷만 낸다]\n" + "\n".join("- " + a for a in asks[dept]) + "\n" if asks else "")
                                 + _json_ask(shape), "std_" + dept, name + (" 고침" if asks else ""), ws)
            rows = dept_rows(dept, out, set(chosen), sp) if ok else {}
            if rows:
                return k, rows
        return "", {}
    return {d: v for d, v in each([d for d in DEPTS if not asks or asks.get(d)], one).items() if v and v[1]}


def animate(job, sp, form, plan, chosen, cut, gd, where, c, rnd, judges, notes, tag=""):
    """⑦ 그림→영상 + 움직임 검수 → {컷: 파일(mp4 또는 정지 그림) · 기록}. tag = 고친 판의 이름 꼬리."""
    size = ASPECTS[sp["aspect"]]
    lv = CE._cm().level_of(job) or "deep"
    up = CE._truthy(c["upscale"].get(lv, c["upscale"].get("default")))
    tasks = [dict(name=f"st_clip{tag}_{s}", kind="i2v", src=x["file"], prompt=cut[s]["motion"] or "subtle natural movement, slow camera push-in", w=size[1][0],
                  h=size[1][1], sec=cut[s]["sec"], seed=rnd.randrange(2 ** 32)) for s, x in chosen.items()]
    if up:
        tasks += [dict(name=f"st_up{tag}_{s}", kind="upvid", src=f"st_clip{tag}_{s}", x=round(size[2][0] / size[1][0], 4), seed=rnd.randrange(2 ** 32)) for s in chosen]
    r = {} if where.get("where") not in ("local", "remote") else dispatch(
        job, "clip" + tag, dict(op="gen", tasks=tasks, comfy=c["comfy"]), [os.path.join(gd, x["file"]) for x in chosen.values()], gd, where,
        300 + len(chosen) * (300 + (600 if up else 0)))
    if r.get("why"):
        notes.append("그림→영상: " + r["why"])
    res = r.get("results") or {}
    clips = {}
    for s in chosen:
        a, b = res.get(f"st_clip{tag}_{s}") or {}, res.get(f"st_up{tag}_{s}") or {}
        g = b if b.get("file") else a
        have = g.get("file") and os.path.isfile(os.path.join(gd, g["file"]))
        clips[s] = dict(file=g["file"] if have else "", strip=g.get("strip") or "", err=a.get("err") or "", up=bool(b.get("file")), bad=[])
        if up and b.get("err"):
            notes.append(f"{s} 화질 개선 실패({b['err'][:120]}) — 원래 크기에서 늘림")
    seen = [s for s in clips if clips[s]["file"] and clips[s]["strip"]]
    if seen:
        ws = _stage(job, "clip검수" + tag)
        for s in seen:
            shutil.copy2(os.path.join(gd, clips[s]["strip"]), os.path.join(ws, f"{s}.png"))

        def one(k):
            ok, out, _ = seat_ws(job, k, "[합의부 Design 팀 제작 — ⑦ 움직임 검수] 작업 폴더의 그림마다 한 컷의 프레임 6장이 시간 순(왼→오른, 위→아래)으로 있다. 직접 열어 본다.\n"
                                 + _brief(job, sp, form) + _plan_text(plan) + "[컷] " + ", ".join(f"`{s}.png`" for s in seen)
                                 + "\n쓸 수 없는 결함만 bad 에 적는다: 없던 사람·물건이 생김, 형태가 무너짐, 갑자기 다른 장면이 됨. 괜찮으면 빈 글."
                                 + _json_ask('{"shots": [{"id": "S1", "bad": ""}]}'), "std_motion_check", "움직임 검수", ws)
            return _rows(parse_json(out).get("shots")) if ok else None
        said = {k: v for k, v in each(judges, one).items() if v}
        for v in said.values():
            for x in v:
                if x.get("id") in seen and _s(x.get("bad")):
                    clips[x["id"]]["bad"].append(_s(x["bad"], 200))
        if not said:
            notes.append("움직임 검수를 한 좌석이 없음 — 사람이 눈으로 볼 것")
        for s in seen:                                                        # 절반 넘게 지적하면 정지 그림으로(한 좌석만의 지적은 기록만)
            clips[s]["drop"] = len(clips[s]["bad"]) * 2 > len(said) if said else False
    for s, x in chosen.items():
        k = clips[s]
        k["still"] = not k["file"] or bool(k.get("drop"))
        k["use"] = x["file"] if k["still"] else k["file"]
    return clips


def say_here(text, voice, gd):
    """부른 기기에서 내레이션을 읽는다 → [파일 이름, 쪽지]. 같은 글은 다시 읽지 않는다 — 고친 판을 이을 때 유료 음성을 되풀이해 부르지 않게."""
    base = "st_say_" + hashlib.sha256(f"{voice.get('name')}|{text}".encode("utf-8")).hexdigest()[:10]
    memo = os.path.join(gd, base + ".json")
    if os.path.isfile(memo):
        with open(memo, encoding="utf-8") as fh:
            return json.load(fh)
    f, note = speak(text, os.path.join(gd, base), voice)
    out = [os.path.basename(f), note]
    if f:
        CE._w(memo, json.dumps(out, ensure_ascii=False))
    return out


def montage(job, sp, plan, chosen, clips, cut, gd, where, c, nm):
    """⑧ 합성 — 편집표대로 이어 붙인다. 생성 기기를 못 쓰면 부른 기기에서."""
    here = where if where.get("where") in ("local", "remote") else dict(where="local")
    shots = [s for s in plan["shots"] if s["id"] in chosen]
    said = {s["id"]: say_here(cut[s["id"]]["narration"], c["voice"], gd) for s in shots if cut[s["id"]]["narration"]} if c["voice"].get("at") == "caller" else {}
    return dispatch(job, nm[3:], dict(op="assemble", out=nm, size=list(ASPECTS[sp["aspect"]][2]), clip_max_sec=c["clip_max_sec"], voice=c["voice"], gpu=c["comfy"]["gpu"], clips=[
        dict(id=s["id"], file=clips[s["id"]]["use"], caption=s["caption"], lines=cut[s["id"]].get("lines"), said=said.get(s["id"]), **{k: cut[s["id"]][k] for k in ("sec", "narration", "camera", "cut")}) for s in shots]),
        [os.path.join(gd, clips[s["id"]]["use"]) for s in shots] + [os.path.join(gd, v[0]) for v in said.values() if v[0]], gd, here, 900 + 240 * len(shots))


SCREEN = ("story", "picture", "motion", "sound", "edit")


def _show(job, label, gd, films):
    """시사 폴더 — {보일 이름: 합성 결과} 의 띠 그림과 미리보기 영상."""
    ws = _stage(job, label)
    for n, f in films.items():
        for src, dst in ((f.get("strip"), n + ".png"), (f.get("preview") or f.get("video"), n + ".mp4")):
            if src:
                shutil.copy2(os.path.join(gd, src), os.path.join(ws, dst))
    return ws


def screening_holds(review, film, minimum):
    """판이 바뀌면 시사도 다시 한다. 평균으로 미시사·미청취·중대 결함을 지우지 않는다."""
    review = review or {}
    reasons = []
    by = review.get("by") or {}
    if not film.get("video") or review.get("video") != film.get("video"):
        reasons.append("최종 편집본과 시사본 불일치")
    if len(by) < 2:
        reasons.append("시사 점수를 남긴 좌석이 둘 미만")
    if review.get("mean") is None:
        reasons.append("시사 점수가 없음")
    elif review["mean"] < minimum:
        reasons.append(f"시사 평균 {review['mean']}/5 · 기준 {minimum}에 못 미침")
    for dim, name in (("picture", "그림"), ("story", "이야기"), ("edit", "편집")):
        if not any(dim in b["scores"] for b in by.values()):
            reasons.append(f"{name} 검수 누락")
    if not any(b.get("viewed") and "motion" in b["scores"] for b in by.values()):
        reasons.append("움직임을 재생하고 시점을 기록한 좌석이 없음")
    if (film.get("inspect") or {}).get("audio") is not False and not any(
            b.get("heard") and "sound" in b["scores"] for b in by.values()):
        reasons.append("소리를 듣고 시점을 기록한 좌석이 없음")
    reasons.extend(VR.screening_holds(review))
    for k, detail in (review.get("blocks") or {}).items():
        reasons.append(f"시사 중대 결함 · {k} · {detail}")
    return reasons


def _observation(value, film):
    """재생 시점(초)과 구체적 관찰을 함께 남긴 경우만 시청·청취 자술로 인정한다."""
    if not isinstance(value, dict):
        return ""
    t, note = value.get("sec"), value.get("what")
    duration = (film.get("inspect") or {}).get("duration")
    if not isinstance(note, str) or not note.strip() or type(t) not in (int, float) or not 0 <= t < float(duration or 0):
        return ""
    return f"{t:g}초 · {_s(note, 180)}"


def _screening_points(job, sp):
    # Re-select from this job's brief. Never load another run or accept a user's old verdicts.
    return VR.screening(VR.select(CE._task(job), aspect=sp.get("aspect")))


def screen(job, sp, form, plan, cut, film, gd, judges, label):
    """⑨ 시사 — 완성본을 보고 부서별로 고칠 점을 돌려보낸다. → dict(by, mean, asks={부서: [지적]})."""
    ws = _show(job, label, gd, {"완성본": film})
    points = _screening_points(job, sp)
    guide, fields = VR.screening_prompt(points)
    source = film.get("preview") or film.get("video")
    if source != film.get("video"):
        guide += "미리보기 영상이다. 원본 해상도의 선과 질감은 미확인으로 둔다.\n"
    schema = dict(viewed=dict(sec=0.5, what=""), heard=dict(sec=0.5, what=""), block="",
                  story=4, picture=4, motion=3, sound=None, edit=4,
                  fixes=[dict(dept="motion", shot="S1", what="")], note="", **fields)
    tab = "[편집표]\n" + json.dumps([dict(id=s["id"], **cut[s["id"]]) for s in plan["shots"] if s["id"] in cut], ensure_ascii=False) + "\n"

    def one(k):
        ok, out, _ = seat_ws(job, k, "[합의부 Design 팀 제작 — ⑨ 시사] 완성본을 처음 보는 관객의 눈으로 본다. 작업 폴더의 `완성본.mp4` 를 재생할 수 있으면 소리까지 듣고, "
                             "없으면 `완성본.png`(고른 간격의 장면, 왼→오른·위→아래)를 연다. 띠만 봤다면 motion·viewed는 null, 듣지 못했으면 sound·heard는 null. "
                             "재생·청취한 경우에만 viewed와 heard에 실제 시점(초)과 그때의 움직임·소리를 각각 적는다.\n"
                             + _brief(job, sp, form) + _plan_text(plan) + tab
                             + "각 1~5점(5점은 흠을 찾지 못했을 때만): story(이야기가 전해지는가) · picture · motion(살아 움직이는가) · sound(장면과 소리, 쉼의 타이밍, 말이 있으면 그 자연스러움) · edit(컷이 매끄럽게 이어지는가). "
                             "fixes 에는 고치면 눈에 띄게 나아질 것만 부서(motion·sound·edit)와 컷을 정해 세 가지까지 적는다. 없으면 빈 목록. 인물·글자·연결·음향 등 공개를 막는 중대 결함은 block에 시점과 사유를 적고 없으면 빈 문자열."
                             + guide + _json_ask(json.dumps(schema, ensure_ascii=False)),
                             "std_screen", "시사", ws)
        return parse_json(out) if ok else None
    by, asks, blocks, evidence = {}, {}, {}, {}
    info = film.get("inspect") or {}
    for k, v in each(judges, one).items():
        if not isinstance(v, dict):
            v = {}
        if isinstance(v.get("block"), str) and v["block"].strip():
            blocks[k] = _s(v["block"], 240)
        viewed = _observation(v.get("viewed"), film)
        heard = _observation(v.get("heard"), film) if info.get("audio") is not False else ""
        if points:
            evidence[k] = VR.observe(points, v, float(info.get("duration") or 0),
                                     viewed=viewed, heard=heard, preview=source != film.get("video"))
        sc = {x: v[x] for x in SCREEN if isinstance(v.get(x), (int, float)) and not isinstance(v.get(x), bool) and 1 <= v[x] <= 5} if v else {}
        if not viewed:
            sc.pop("motion", None)
        if not heard:
            sc.pop("sound", None)
        if not sc:
            continue
        by[k] = dict(scores=sc, viewed=viewed, heard=heard, note=_s(v.get("note"), 240), fixes=[])
        for f in _rows(v.get("fixes"))[:3]:
            if f.get("dept") in DEPTS and f.get("shot") in cut and _s(f.get("what")):
                by[k]["fixes"].append(dict(dept=f["dept"], shot=f["shot"], what=_s(f["what"], 240)))
                asks.setdefault(f["dept"], []).append(f"{f['shot']}: {_s(f['what'], 240)}")
    v = [sum(b["scores"].values()) / len(b["scores"]) for b in by.values()]
    return dict(video=film.get("video"), source=source, by=by, asks=asks, blocks=blocks,
                screening_points=points, screening_evidence=evidence,
                mean=round(sum(v) / len(v), 2) if v else None)


def duel(job, sp, form, old, new, gd, judges, label, ids):
    """앞 판과 고친 판을 이름을 가리고 견준다 → {좌석: dict(all='old'|'new'|'same', 컷: …)}. ids = 두 판에서 달라진 컷."""
    ab = dict(zip("AB", CE.shuffled(["old", "new"], job["id"] + label)))
    films = {n: dict(old=old, new=new)[w] for n, w in ab.items()}
    ws = _show(job, label, gd, films)
    points = _screening_points(job, sp)
    compare = ("\n[두 판의 대조]\n시간이 달라졌다면 같은 행동을 찾는다. why에 A와 B 각각의 시각과 "
               "달라진 대상, 지킨 기준, 얻은 점과 잃은 점을 적는다. 듣거나 보지 못한 내용은 미확인이다.\n"
               + "".join(f"- {p['test']}\n" for p in points.values()))
    tab = "".join(f"- {n}: " + " · ".join(f"{x['id']} {x['start']}~{x['end']}초({'정지 그림' if x['still'] else '움직이는 영상'})" for x in f.get("shots") or []) + "\n" for n, f in films.items())

    def one(k):
        ok, out, _ = seat_ws(job, k, "[합의부 Design 팀 제작 — ⑨ 견주기] 같은 작품의 두 판 A 와 B 가 작업 폴더에 있다(`A.mp4`·`B.mp4`, 재생할 수 없으면 `A.png`·`B.png`). "
                             "어느 쪽이 처음인지는 가렸다. 둘 다 열어 보고 관객에게 내보일 쪽을 고른다. 달라진 컷은 컷마다도 고른다 — 나은 쪽끼리 다시 이어 붙인다. "
                             "장면 그림만 보고 움직임을 짐작하지 말고, 아래 표의 정지 그림·움직이는 영상을 참고한다.\n" + _brief(job, sp, form) + "[컷의 자리]\n" + tab
                             + "[달라진 컷] " + ", ".join(ids) + compare + _json_ask('{"better": "A 또는 B 또는 same", "shots": {"S1": "A 또는 B 또는 same"}, "why": ""}'), "std_duel", "견주기", ws)
        v = parse_json(out) if ok else {}
        say = lambda b: ab.get(str(b or "").strip(), "same" if str(b).strip().lower() == "same" else None)
        per = v.get("shots") if isinstance(v.get("shots"), dict) else {}
        top = say(v.get("better"))
        why = _s(v.get("why"), 500) if isinstance(v.get("why"), str) else ""
        if why:
            why = ("A가 앞 판, B가 고친 판" if ab["A"] == "old" else "A가 고친 판, B가 앞 판") + " · " + why
        return dict({s: say(per.get(s)) or top for s in ids}, all=top, why=why) if top else None
    return {k: v for k, v in each(judges, one).items() if v}


def refix(job, sp, form, plan, chosen, gd, where, c, rnd, judges, g, notes, best, clips, cut):
    """시사 지적 → 맡은 부서가 고침 → 바뀐 컷만 다시 생성·합성 → 앞 판과 견주어 컷마다 나은 쪽으로. → 쓸 (완성본, 컷, 편집표)."""
    keep = (best, clips, cut)
    fx = crew_work(job, sp, form, plan, chosen, cut, gd, c, "crew2", g["screen"]["asks"])
    new_cut = {s: dict(v) for s, v in cut.items()}
    for _, rows in fx.values():
        for s, v in rows.items():
            new_cut[s].update(v)
    if new_cut == cut:
        notes.append("시사 지적을 고친 부서가 없어 앞 판을 그대로 씀")
        return keep
    redo = {s: x for s, x in chosen.items() if (new_cut[s]["motion"], new_cut[s]["sec"]) != (cut[s]["motion"], cut[s]["sec"])}
    new_clips = dict(clips)
    if redo:
        for s, k in animate(job, sp, form, plan, redo, new_cut, gd, where, c, rnd, judges, notes, "2").items():
            if not k["still"] or clips[s]["still"]:                           # 다시 만든 컷을 못 쓰면 앞 컷을 지킨다
                new_clips[s] = k
    new = montage(job, sp, plan, chosen, new_clips, new_cut, gd, where, c, "st_final2")
    if not new.get("video"):
        notes.append("고친 판 합성 실패 — 앞 판을 그대로 씀")
        return keep
    ids = [s for s in cut if new_cut[s] != cut[s] or new_clips[s] is not clips[s]]
    vote = duel(job, sp, form, best, new, gd, judges, "견주기", ids)
    win = {}
    for s in ids + ["all"]:
        up, down = (sum(v[s] == x for v in vote.values()) for x in ("new", "old"))
        gain = s != "all" and clips[s]["still"] and not new_clips[s]["still"]          # 표가 같으면 앞 판 — 멈춘 컷이 움직이게 됐을 때만 고친 쪽
        win[s] = "new" if up > down or (up == down and gain and vote) else "old"
    took = {s for s in ids if win[s] == "new"}
    out, kept = (new, new_clips, new_cut), "고친 판"
    if not took:
        out, kept = keep, "앞 판"
    elif len(took) < len(ids):
        mix = tuple({s: (b if s in took else a)[s] for s in cut} for a, b in ((clips, new_clips), (cut, new_cut)))
        third = montage(job, sp, plan, chosen, *mix, gd, where, c, "st_final3")
        if third.get("video"):
            out, kept = (third, *mix), "컷마다 나은 쪽을 이은 판"
        else:
            notes.append("나은 컷끼리 잇기 실패 — 표가 많은 판을 그대로 씀")
            out, kept = (out, kept) if win["all"] == "new" else (keep, "앞 판")
    g["duel"] = dict(vote={k: v["all"] for k, v in vote.items()}, shots={s: win[s] for s in ids},
                     reasons={k: v.get("why", "") for k, v in vote.items()}, changed=sorted(fx), kept=kept)
    return out


def film(job, sp, form, plan, chosen, gd, where, c, rnd, judges, g, notes):
    """⑥~⑨ 영상 한 편 — 부서 분업 → 그림→영상 → 합성 → 시사 → 부서별 고침 → 앞 판과 견주기."""
    cut = {s["id"]: dict(sec=sp["sec"], motion=chosen[s["id"]]["motion"] or s["motion"], narration=s["narration"], camera="", cut="cut") for s in plan["shots"] if s["id"] in chosen}
    done = crew_work(job, sp, form, plan, chosen, cut, gd, c, "crew")
    for d in DEPTS:
        if d not in done:
            notes.append(f"{DEPTS[d][0]} 부서의 답이 없어 감독의 제작표대로 함")
    for d, (k, rows) in done.items():
        g["crew"][d] = k
        for s, v in rows.items():
            cut[s].update(v)
    clips = animate(job, sp, form, plan, chosen, cut, gd, where, c, rnd, judges, notes)
    drop = {s: x for s, x in chosen.items() if clips[s].get("drop")}
    if drop:                                                                  # 검수에서 떨어진 컷 — 움직임 부서가 지적을 읽고 고쳐 한 번 더 만든다
        fx = crew_work(job, sp, form, plan, drop, cut, gd, c, "crew1", {"motion": [f"{s}: {b}" for s in drop for b in clips[s]["bad"]]})
        for s, v in (fx.get("motion") or ("", {}))[1].items():
            cut[s].update(v)
        for s, k in animate(job, sp, form, plan, drop, cut, gd, where, c, rnd, judges, notes, "1").items():
            if not k["still"]:
                clips[s] = k
        notes.append("움직임 검수에서 떨어져 다시 만든 컷: " + ", ".join(f"{s}({'쓰지 못함' if clips[s]['still'] else '통과'})" for s in drop))
    best = montage(job, sp, plan, chosen, clips, cut, gd, where, c, "st_final")
    if best.get("video"):
        g["screen"] = screen(job, sp, form, plan, cut, best, gd, judges, "시사")
        if g["screen"]["asks"] and CE._truthy(c["screen_fix"]):
            best, clips, cut = refix(job, sp, form, plan, chosen, gd, where, c, rnd, judges, g, notes, best, clips, cut)
            if g["screen"].get("video") != best.get("video"):
                g["first_screen"] = g["screen"]
                g["screen"] = screen(job, sp, form, plan, cut, best, gd, judges, "최종 시사")
    g.update(clips=clips, cut=cut, final=best)


# ================================================================== 전체
def run(job):
    """Design 팀 제작 작업(council_eng.eng_worker 가 부름) — 끝나면 job 에 final_md·_dsg."""
    t0 = time.time()
    info = job.get("_r5m") or {}
    form, sp, c = info["form"], info["studio"], conf()
    rid, notes, rnd = job["id"], [], random.Random(job["id"])
    if not sp.get("limit_given"):
        job["limits"] = dict(job.get("limits") or {}, seat_calls=int(c["seat_calls"]))
    wd = os.path.join(job.get("run_dir") or os.path.join(CE.local_root(), rid), "work")
    gd = os.path.join(wd, "gallery")
    os.makedirs(gd, exist_ok=True)
    job["_r5q"] = dict(job.get("_r5q") or {}, form=form, mode="team", host=CMED.host())
    g = dict(run_id=rid, mode="team", form=form, spec={k: sp[k] for k in ("aspect", "shots", "sec")}, plan=None, director="", ideas=[], assign={},
             cands=[], chosen={}, research=[], crew={}, clips={}, cut={}, screen=None, duel=None, final={}, notes=notes)
    try:
        _produce(job, info, form, sp, c, gd, g, notes, rnd)
    finally:
        for k in job["engines"]:
            CE._cm()._seat_finish(job, k)
    g["sec"] = CE._sec(t0)
    ad = _adopt(job, info, wd, gd, g) if CE.x_on(job, "adopt") else dict(done=False, why="자동 채택 끔")
    g["adopted"] = ad
    CE._w(os.path.join(wd, "gallery.json"), json.dumps(g, ensure_ascii=False, indent=1))
    fs = ["gallery.json"] + sorted("gallery/" + f for f in os.listdir(gd)) + ["adopted/" + f for f in ad.get("files") or []]
    CE._write_work_list(job, [dict(name=f, rel="work/" + f, size=0) for f in fs])
    if (g["final"] or {}).get("video") and g["status"] == "완성":
        v = g["final"]
        job["_r5q"]["draft"] = CMED.draft_export(job, gd, dict(
            letter="팀", title=g["plan"]["title"], video=v["video"], preview=v.get("preview"), png=v.get("strip"), mean="—", mcheck=_final_line(v),
            script="\n".join(v["narration"] for v in g["cut"].values() if v["narration"])), dict(run_id=rid))
    best = [x for x in g["cands"] if x["id"] in g["chosen"].values() and x["mean"] is not None]
    job["_dsg"] = dict(form=form, mode="team", scale=15, status=g["status"], n_entries=len(g["cands"]), n_shots=len((g["plan"] or {}).get("shots") or []),
                       director=g["director"], winner=None, second=None, mean=round(sum(x["mean"] for x in best) / len(best), 2) if best else None,
                       sec=g["sec"], notes=notes, adopt=ad)
    job["final_md"] = final_md(job, g)
    job["report_output"] = job["final_md"].split("\n", 1)[1]
    job["report_status"] = "done" if g["status"] != "실패" else "error"


def _produce(job, info, form, sp, c, gd, g, notes, rnd):
    g["status"] = "실패"
    see = [k for k in CE.r5m_conf("design").get("judges") or [] if k in job["engines"]]
    job["phase"] = "answer"
    got, facts = ideas(job, sp, form, c)
    g["research"] = [dict(x, seat=k) for k, v in facts.items() for x in v]
    g["ideas"] = [dict(seat=k, concept=_s(v.get("concept"), 300)) for k, v in got.items()]
    if not got:
        notes.append("기획 회의에서 읽을 수 있는 안이 하나도 없음")
        return
    plan, g["director"] = direct(job, sp, form, got, c, g["research"])
    if not plan:
        notes.append("감독 통합 실패 — 제작표를 만들지 못함")
        return
    g["plan"] = plan
    authors = [k for k in see if k in got] or list(got)
    g["assign"] = assign(plan["shots"], authors)
    crafts = craft(job, sp, form, plan, g["assign"])
    miss = [s for s in plan["shots"] if s["id"] not in {x["shot"] for x in crafts}]
    if miss:                                                                  # 맡은 좌석이 못 낸 컷은 제작표의 장면 글로라도 그린다
        notes.append("지시문이 없어 제작표 글로 그린 컷: " + ", ".join(s["id"] for s in miss))
        crafts += [dict(shot=s["id"], author=g["director"], prompt=s["scene"], motion=s["motion"]) for s in miss]
    job["phase"] = "verify"
    where = place(job)
    job["_r5q"]["placement"] = {k: where.get(k) for k in ("where", "host", "why", "busy", "waited_s") if where.get(k) is not None}
    if where.get("where") not in ("local", "remote"):
        notes.append("ComfyUI 못 씀 — " + where.get("why", ""))
    cands = generate(job, plan, crafts, sp, gd, "g1", where, c, rnd, notes)
    if not cands:
        notes.append("만들어진 그림이 없음")
        return
    by = name_cands(cands, job["id"] + "c")
    g["cands"] = list(cands)
    review(job, sp, form, plan, cands, gd, "std_review", "교차 검수", see)
    best = {s["id"]: pick(by.get(s["id"], [])) for s in plan["shots"]}
    for rd in range(int(c["fix_rounds"])):
        todo = {s: (x or by[s][0]) for s, x in best.items() if by.get(s) and needs_fix(x, c)}
        if not todo:
            break
        job["phase"] = "rebut"
        orders = fix_orders(job, sp, form, plan, todo, gd)
        new = generate(job, plan, orders, sp, gd, f"f{rd + 1}", where, c, rnd, notes,
                       codex=where.get("where") not in ("local", "remote")) if orders else []
        if not new:
            notes.append("고친 그림이 나오지 않아 앞 후보를 그대로 씀")
            break
        for i, x in enumerate(new):
            x["id"] = f"{x['shot']}-r{rd + 1}{i + 1}"
        hit = {x["shot"] for x in new}
        olds = [dict(best[s], id=best[s]["id"] + "b", again=best[s]["id"]) for s in hit if best.get(s)]     # 앞 것도 같은 자리에서 다시 채점
        review(job, sp, form, plan, new + olds, gd, "std_review2", f"다시 검수 {rd + 1}", see)
        g["cands"] += new
        for s in hit:
            top = pick([x for x in new + olds if x["shot"] == s])
            if top and top.get("again"):
                keep = best[s]
                keep.update({k: top[k] for k in ("by", "mean", "copy", "flags")})
            elif top and (top["mean"] is not None or best.get(s) is None):
                best[s] = top
    chosen = {s: x for s, x in best.items() if x}
    lost = [s for s in best if s not in chosen]
    if lost:
        notes.append("쓸 그림이 없는 컷: " + ", ".join(lost))
    g["chosen"] = {s: x["id"] for s, x in chosen.items()}
    if not chosen:
        return
    unscored = [s for s, x in chosen.items() if x["mean"] is None]
    low = [s for s, x in chosen.items() if x["mean"] is not None and needs_fix(x, c)]
    if unscored:
        notes.append("검수 점수가 없는 컷: " + ", ".join(unscored) + " — 사람이 고를 것")
    if low:
        notes.append("고친 뒤에도 기준에 못 미치거나 지적이 남은 컷: " + ", ".join(low))
    clean = not (lost or unscored or low)
    one = [s for s, x in chosen.items() if len(x["by"]) == 1]
    if one:
        notes.append("검수한 좌석이 하나뿐인 컷(점수를 덜 믿을 것): " + ", ".join(one))
    if form == "image":
        g["status"] = "완성" if clean else "미완성"
        return
    film(job, sp, form, plan, chosen, gd, where, c, rnd, see, g, notes)
    if not g["final"].get("video"):
        notes.append("완성 영상 합성 실패 — " + ", ".join(g["final"].get("defects") or []))
        return
    notes += [x for x in g["final"].get("notes") or [] if x not in notes]
    still = [s for s in g["clips"] if g["clips"][s]["still"]]
    if still:
        notes.append("움직이는 영상 대신 정지 그림(카메라만 움직임)을 쓴 컷: " + ", ".join(still))
    holds = screening_holds(g["screen"], g["final"], float(c["screen_pass"]))
    notes.extend(holds)
    clean = clean and not holds
    g["status"] = "완성" if clean and not still and g["final"].get("ok") else "미완성"


def place(job):
    """생성을 돌릴 기기 — 이 기기에 ComfyUI 가 있으면 여기, 없으면 윈도 작업자(바쁨 판정 포함)."""
    from council_design_tools import placement_doc
    w = CMED.place("design", "studio", doc=placement_doc(job, "studio"), job=job)
    if w.get("where") == "local" and (job.get("_design_tools") or {}).get("missing"):
        w = dict(w, where="none", missing=job["_design_tools"]["missing"], why="이 기기의 생성 도구 확인 필요")
    if w.get("where") == "none" and "comfyui" in (w.get("missing") or []):
        return dict(w, why="ComfyUI 자리가 정해지지 않음 — 이 기기의 settings.json protocol.studio.comfy.root, 또는 작업자 기기 r5q.placement.tool_host")
    if w.get("where") == "remote" and not CMED.design_remote_ok(w):
        return dict(w, where="none", why=w.get("why", "") + " — 윈도 작업자(hosts 칸 os=windows·multiai)가 아님")
    return w


def _final_line(v):
    i = v.get("inspect") or {}
    return (f"{i.get('width')}×{i.get('height')} · {i.get('duration')}초 · 소리 {'있음' if i.get('audio') else '없음'} · "
            + ("점검 통과" if v.get("ok") else "결함 " + ", ".join(v.get("defects") or [])))


def _adopt(job, info, wd, gd, g):
    """완성본 → run 폴더 work/adopted/ · design_out 이 있으면 그 폴더에도. 완성이 아니면 채택하지 않고 사유만."""
    if g["status"] != "완성":
        return dict(done=False, why="완성 조건을 채우지 못함 — " + (" / ".join(g["notes"][-3:]) or "사유 없음"))
    idx = {x["id"]: x for x in g["cands"]}
    src = ([(g["final"]["video"], "adopted.mp4")] + ([(g["final"]["srt"], "adopted.srt")] if g["final"].get("srt") else []) if g["form"] == "video"
           else [(idx[i]["file"], f"adopted_{s}{os.path.splitext(idx[i]['file'])[1]}") for s, i in g["chosen"].items()])
    ad = os.path.join(wd, "adopted")
    os.makedirs(ad, exist_ok=True)
    for a, b in src:
        shutil.copy2(os.path.join(gd, a), os.path.join(ad, b))
    CE._w(os.path.join(ad, "adopted.json"), json.dumps(dict(run_id=g["run_id"], mode="team", form=g["form"], title=g["plan"]["title"], chosen=g["chosen"],
                                                            prompts={s: idx[i]["prompt"] for s, i in g["chosen"].items()}, style=g["plan"]["style"]),
                                                       ensure_ascii=False, indent=1))
    out = dict(done=True, files=[b for _, b in src] + ["adopted.json"])
    od = str(info.get("design_out") or CE.x_val("design", "out", default="") or "").strip()
    if od:
        od = os.path.normpath(os.path.expandvars(os.path.expanduser(od)))
        try:
            os.makedirs(od, exist_ok=True)
            for f in out["files"]:
                dst = os.path.join(od, f"{time.strftime('%Y%m%d')}_{g['run_id'][-8:]}_{f}")
                if not os.path.exists(dst):
                    shutil.copy2(os.path.join(ad, f), dst)
            out["out"] = od
        except OSError as e:
            out["out_err"] = f"{type(e).__name__}: {e}"[:160]
    return out


# ================================================================== 결과 글 · 화면
def final_md(job, g):
    lab, cell, plan = CE._cm()._seat_label, CE._cell, g["plan"] or {}
    idx = {x["id"]: x for x in g["cands"]}
    what = "영상" if g["form"] == "video" else "이미지"
    L = ["# 최종보고서 — 합의부 Design(팀 제작)", "", "## 질문", "", CE._task(job), "", "## 1. 결론", ""]
    L.append(f"- {what} {g['status']}" + (f" — 「{plan['title']}」" if plan else "") + f" · 비율 {g['spec']['aspect']} · 갤러리 `/gallery/{g['run_id']}`")
    if g["final"].get("video"):
        L.append(f"- 완성 영상 `work/gallery/{g['final']['video']}` — {_final_line(g['final'])}")
    ad = g["adopted"]
    L.append("- 채택본 `work/adopted/`" + (f" · 사본 `{ad['out']}`" if ad.get("out") else "") + (f" · 사본 실패 {ad['out_err']}" if ad.get("out_err") else "")
             if ad.get("done") else f"- 채택하지 않음 — {ad.get('why')}")
    paid = CE._truthy(conf()["voice"].get("paid")) and any(v["narration"] for v in g["cut"].values())
    L.append("- 비용 설정 · " + ("유료로 설정한 부분은 내레이션 음성뿐이다." if paid else "이 편집표에 유료 내레이션 설정이 없다.")
             + " 실제 호출과 차감은 별도 기록으로 확인한다.")
    if plan:
        L += ["", "## 2. 누가 무엇을 맡았나", "", "| 일 | 좌석 |", "|---|---|",
              "| 기획 회의 | " + ", ".join(lab(x["seat"]) for x in g["ideas"]) + " |", f"| 감독 통합 | {lab(g['director'])} |"]
        if g["research"]:
            L.insert(-2, "| 자료 조사 | " + ", ".join(sorted({lab(x["seat"]) for x in g["research"]})) + f" — {len(g['research'])}건 |")
        L += [f"| 컷 {', '.join(v)} 지시문 | {lab(k)} |" for k, v in g["assign"].items() if v]
        L += [f"| {DEPTS[d][0]} | {lab(k)} |" for d, k in g["crew"].items()]
        L.append("| 교차 검수 | " + (", ".join(sorted({lab(k) for x in g["cands"] for k in x["by"]})) or "없음") + "(자기 회사 후보는 채점하지 않음) |")
        if plan["adopted"]:
            order = " · ".join(f"안 {i + 1} = {lab(k)}" for i, k in enumerate(plan["idea_order"]))
            L += ["", f"감독이 합친 것({order}):", ""] + [f"- {x}" for x in plan["adopted"]]
        L += ["", "## 3. 컷", "", "| 컷 | 전할 것 | 고른 후보 | 점수(15 · 검수 좌석 수) | 만든 길 |" + (" 움직임 |" if g["clips"] else ""), "|---|---|---|---|---|" + ("---|" if g["clips"] else "")]
        for s in plan["shots"]:
            x = idx.get(g["chosen"].get(s["id"]))
            k = g["clips"].get(s["id"]) or {}
            L.append(f"| {s['id']} | {cell(s['goal'] or s['scene'])[:80]} | " + (f"`{x['file']}` | {str(x['mean']) + ' · ' + str(len(x['by'])) + '곳' if x['mean'] is not None else '채점 없음'} | {x['made']} |" if x else "없음 | — | — |")
                     + ((" 정지 그림" + (f"({cell('; '.join(k['bad']) or k.get('err') or '생성 못 함')[:80]})") if k.get("still") else " 영상") + " |" if g["clips"] else ""))
        if g["research"]:
            L += ["", "조사한 것(출처는 좌석이 적은 그대로 — 확인하지 않음):", ""] + [f"- {x['fact']} ({x['source'] or '출처 없음'})" for x in g["research"]]
        if g["cut"]:
            L += ["", "편집표:", "", "| 컷 | 초 | 넘어오는 꼴 | 카메라 | 움직임 | 내레이션 |", "|---|---|---|---|---|---|"]
            L += [f"| {s} | {v['sec']} | {v['cut']} | {v['camera'] or '기본'} | {cell(v['motion'])[:160]} | {cell(v['narration']) or '없음'} |" for s, v in g["cut"].items()]
        L += ["", "## 4. 검수평", ""]
        sc = g["screen"]
        if sc:
            ko = dict(zip(SCREEN, ("이야기", "그림", "움직임", "소리", "편집")))
            L.append(f"- 시사 평균 {sc['mean'] if sc['mean'] is not None else '없음'}/5")
            for k, b in sc["by"].items():
                L.append(f"- 시사 · {lab(k)} — " + " · ".join(f"{ko[x]} {b['scores'].get(x, '못 봄')}" for x in SCREEN) + (f" · {b['note']}" if b["note"] else ""))
                for evidence, kind in (("viewed", "재생"), ("heard", "청취")):
                    if b.get(evidence):
                        L.append(f"  - {kind} 기록 · {cell(b[evidence])}")
                L += [f"  - {DEPTS[f['dept']][0]} {f['shot']}: {f['what']}" for f in b["fixes"]]
        if g["duel"]:
            L.append(f"- 고친 부서 {', '.join(DEPTS[d][0] for d in g['duel']['changed'])} → 앞 판과 견주어 {g['duel']['kept']}을 씀("
                     + " · ".join(f"{lab(k)} {dict(new='고친 판', old='앞 판', same='같음')[v]}" for k, v in g["duel"]["vote"].items())
                     + " / 컷마다 " + " · ".join(f"{s} {dict(new='고친 것', old='앞 것')[v]}" for s, v in g["duel"]["shots"].items()) + ")")
            L += [f"  - {lab(k)} · {cell(why) or '대조 근거 미제출'}"
                  for k, why in g["duel"].get("reasons", {}).items()]
        if g.get("first_screen"):
            L += VR.screening_report(g["first_screen"], cell, "수정 전 시사")
        if sc:
            L += VR.screening_report(sc, cell, "최종 시사" if g.get("first_screen") else "시사")
        for x in g["cands"]:
            L += [f"- {x['id']}{' (고름)' if x['id'] in g['chosen'].values() else ''} · {lab(k)} {b['total']}/15: {b['fix'] or b['note'] or '—'}" + (" · 본뜸 지적" if b["copy"] else "")
                  for k, b in x["by"].items()]
    L += ["", "## 5. 미확인·위험", ""]
    a = (job.get("_r5m") or {}).get("assumed") or []
    L += [f"- {x}" for x in (["브리프에 없어 가정한 것: " + " / ".join(a)] if a else []) + g["notes"]]
    L.append("- 생성 그림·영상에는 없던 물건이나 틀린 형태가 남을 수 있다 — 쓰기 전에 사람이 눈으로 볼 것")
    return "\n".join(L) + "\n"


def gallery_html(g, rid):
    import html
    e, lab = lambda s: html.escape(str(s if s is not None else "")), CE._cm()._seat_label
    u = f"/gallery/{e(rid)}/f/"
    plan, f = g.get("plan") or {}, g.get("final") or {}
    mode = "원화" if g.get("mode") == "keyart" else "팀 제작"
    body = [f"<h2>합의부 Design {mode} — {e(plan.get('title') or rid)}</h2><p><b>{e(g.get('status'))}</b> · {e(plan.get('concept'))}</p>"]
    if f.get("video"):
        body.append(f'<video controls preload="metadata" src="{u}{e(f["video"])}"></video><p>{e(_final_line(f))}</p>')
    for s in plan.get("shots") or []:
        k = (g.get("clips") or {}).get(s["id"]) or {}
        cards = ""
        for x in [x for x in g.get("cands") or [] if x["shot"] == s["id"]]:
            win = x["id"] == (g.get("chosen") or {}).get(s["id"])
            cards += (f'<div class="card{" win" if win else ""}"><a href="{u}{e(x["file"])}" target="_blank"><img src="{u}{e(x["file"])}" alt="{e(x["id"])}"></a>'
                      f'<div><b>{e(x["id"])}</b>{" · 고름" if win else ""} · {e(x["mean"] if x["mean"] is not None else "채점 없음")} · {e(x["made"])} · 지시문 {e(lab(x["owner"]))}</div><ul>'
                      + "".join(f"<li>{e(lab(j))} {e(b['total'])}/15 — {e(b['fix'] or b['note'])}</li>" for j, b in x["by"].items()) + "</ul></div>")
        if k.get("file"):
            cards += (f'<div class="card"><video controls preload="metadata" src="{u}{e(k["file"])}"></video><div>움직임 {"— 쓰지 않음" if k.get("still") else "— 씀"}'
                      f' {e("; ".join(k.get("bad") or []))}</div></div>')
        body.append(f"<h3>{e(s['id'])} — {e(s.get('goal') or s.get('scene'))}</h3><div class=row>{cards}</div>")
    if g.get("notes"):
        body.append("<h3>미확인·위험</h3><ul>" + "".join(f"<li>{e(n)}</li>" for n in g["notes"]) + "</ul>")
    return ("<!doctype html><html lang=ko><meta charset=utf-8><title>합의부 Design " + mode + " " + e(rid) + "</title><style>"
            "body{font-family:Pretendard,'Malgun Gothic',sans-serif;margin:24px;background:#f6f6f2;color:#1f2a44}video{max-width:min(100%,560px);max-height:640px;background:#000}"
            ".row{display:flex;flex-wrap:wrap;gap:16px}.card{background:#fff;border:1px solid #d8dbe2;border-radius:8px;padding:10px;width:300px;font-size:13px}"
            ".card.win{border:2px solid #1f3a6e}.card img,.card video{width:100%;height:auto}ul{padding-left:18px;font-size:12px}</style>"
            + "".join(body) + f"<p><a href='/view/{e(rid)}'>결과 읽기 화면</a></p></html>")
