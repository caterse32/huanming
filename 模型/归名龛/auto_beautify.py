"""生图自动美化（Auto Beautify）— 在 Blender Python 环境运行，依赖其自带 numpy 与 bpy。

用法（命令行）：
  "$HOME/Applications/Blender.app/Contents/MacOS/Blender" -b -P auto_beautify.py -- \
      [--style auto|toon|real] [--inplace] [--strength 1.0] [--suffix -美化版] 输入图.png [输出图.png]

也可在渲染脚本内 `import auto_beautify; auto_beautify.beautify_file(src, dst, style="toon")`。

两套自动配方：
  toon（原神风卡通）：轻微自动曝光/对比、鲜艳度、局部清晰、锐化线条、柔光高光、冷暖分离调色、轻微暗角；
  real（写实渲染）：自动曝光、S 曲线、暗部提亮、清晰度、锐化、轻微辉光与暗角。
"""
import os, sys
import numpy as np
import bpy

def _load_rgba(path):
    img = bpy.data.images.load(path, check_existing=False)
    w, h = img.size
    img.colorspace_settings.name = 'Non-Color'  # raw display sRGB values, lossless roundtrip
    arr = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(arr)
    bpy.data.images.remove(img)
    return arr.reshape(h, w, 4).astype(np.float32)

def _save_rgba(arr, path):
    h, w = arr.shape[:2]
    out = arr.astype(np.float32).copy()
    out[:, :, 3] = 1.0
    np.clip(out, 0.0, 1.0, out=out)
    img = bpy.data.images.new("auto_beautify_out", width=w, height=h, alpha=False, float_buffer=False)
    img.colorspace_settings.name = 'Non-Color'
    img.pixels.foreach_set(out.ravel())
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)

def _gauss_blur(arr, sigma):
    """FFT 高斯模糊，arr: (h,w[,c]) float32，边界反射 padding 防止环绕。"""
    if sigma <= 0.05:
        return arr.copy()
    if arr.ndim == 2:
        arr = arr[:, :, None]
        squeeze = True
    else:
        squeeze = False
    h, w, c = arr.shape
    pad = int(max(2, round(sigma * 3)))
    padded = np.pad(arr, ((pad, pad), (pad, pad), (0, 0)), mode='reflect')
    H, W = padded.shape[:2]
    fy = np.fft.fftfreq(H).astype(np.float32)[:, None]
    fx = np.fft.rfftfreq(W).astype(np.float32)[None, :]
    kernel = np.exp(-2.0 * (np.pi ** 2) * (sigma ** 2) * (fx ** 2 + fy ** 2)).astype(np.float32)
    out = np.empty_like(padded, dtype=np.float32)
    for i in range(c):
        F = np.fft.rfft2(padded[:, :, i])
        out[:, :, i] = np.fft.irfft2(F * kernel, s=(H, W)).astype(np.float32)
    out = out[pad:pad + h, pad:pad + w]
    return out[:, :, 0] if squeeze else out

def _luma(x):
    return (0.2126 * x[..., 0] + 0.7152 * x[..., 1] + 0.0722 * x[..., 2]).astype(np.float32)

def _smoothstep(e0, e1, x):
    t = np.clip((x - e0) / max(e1 - e0, 1e-6), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)

def _beautify_array(arr, style='toon', strength=1.0):
    """arr: (h,w,4) float32 display-space [0,1] -> beautified array."""
    rgb = arr[:, :, :3].astype(np.float32).copy()
    h, w = rgb.shape[:2]
    s = float(strength)
    is_toon = (style == 'toon')

    # 1) auto exposure: pull mean luminance gently toward target
    Y = _luma(rgb)
    mean_y = float(Y.mean())
    target = 0.55 if is_toon else 0.44
    lo_g, hi_g = (0.95, 1.05) if is_toon else (0.90, 1.10)
    gain = float(np.clip(target / max(mean_y, 1e-4), lo_g, hi_g))
    gain = 1.0 + (gain - 1.0) * s
    rgb = np.clip(rgb * gain, 0.0, 1.0)

    # 2) gentle S-curve contrast around 0.5
    contrast = (1.025 if is_toon else 1.06)
    contrast = 1.0 + (contrast - 1.0) * s
    rgb = np.clip((rgb - 0.5) * contrast + 0.5, 0.0, 1.0)

    # 3) vibrance (boost low-saturation pixels more, keep near-white clean)
    Y = _luma(rgb)
    mx = rgb.max(axis=2)
    mn = rgb.min(axis=2)
    sat = (mx - mn) / np.maximum(mx, 1e-4)
    vib_amt = (0.16 if is_toon else 0.12) * s
    vfactor = 1.0 + vib_amt * (1.0 - sat * 0.55)
    rgb = np.clip(Y[..., None] + (rgb - Y[..., None]) * vfactor[..., None], 0.0, 1.0)

    # 4) split-tone grade: cool violet shadows, warm highlights
    Y = _luma(rgb)
    sh_w = ((1.0 - Y) ** 2.2)[..., None]
    hi_w = (Y ** 2.0)[..., None]
    grade_k = (0.8 if is_toon else 0.65) * s
    rgb = rgb + grade_k * (sh_w * np.array([-0.008, 0.003, 0.022], dtype=np.float32)
                           + hi_w * np.array([0.016, 0.008, -0.005], dtype=np.float32))
    rgb = np.clip(rgb, 0.0, 1.0)

    # 5) clarity (large-radius local contrast) + fine sharpening of lines
    clarity = (0.060 if is_toon else 0.20) * s
    if clarity > 0:
        blur_big = _gauss_blur(rgb, sigma=max(4.0, w * 0.010))
        rgb = np.clip(rgb + clarity * (rgb - blur_big), 0.0, 1.0)
    sharpen = (0.22 if is_toon else 0.26) * s
    if sharpen > 0:
        blur_fine = _gauss_blur(rgb, sigma=0.85)
        rgb = np.clip(rgb + sharpen * (rgb - blur_fine), 0.0, 1.0)

    # 6) stylized bloom on highlights (lantern / name fire / rim light)
    thr = 0.92 if is_toon else 0.88
    bloom_amt = (0.16 if is_toon else 0.14) * s
    maxc = rgb.max(axis=2, keepdims=True)
    mask = np.clip((maxc - thr) / max(1.0 - thr, 1e-4), 0.0, 1.0)
    hl = rgb * mask
    glow_small = _gauss_blur(hl, sigma=max(2.0, w * 0.0035))
    glow_big = _gauss_blur(hl, sigma=max(5.0, w * 0.014))
    glow = 0.55 * glow_small + 0.65 * glow_big
    rgb = np.clip(rgb + bloom_amt * glow * np.array([1.0, 0.96, 0.88], dtype=np.float32), 0.0, 1.0)

    # 7) subtle vignette
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    nx = (xx - (w - 1) / 2.0) / ((w - 1) / 2.0)
    ny = (yy - (h - 1) / 2.0) / ((h - 1) / 2.0)
    r = np.sqrt(nx * nx + ny * ny) / 1.41421356
    vig = _smoothstep(0.58, 1.02, r) * ((0.05 if is_toon else 0.10) * s)
    rgb = np.clip(rgb * (1.0 - vig[..., None]), 0.0, 1.0)

    out = arr.copy()
    out[:, :, :3] = rgb
    return out

def _detect_style(path):
    name = os.path.basename(path)
    if '卡通' in name or 'toon' in name.lower():
        return 'toon'
    if '写实' in name or 'real' in name.lower():
        return 'real'
    return 'toon'

def beautify_file(in_path, out_path=None, style='auto', strength=1.0):
    if style == 'auto':
        style = _detect_style(in_path)
    arr = _load_rgba(in_path)
    res = _beautify_array(arr, style=style, strength=strength)
    if out_path is None:
        base, ext = os.path.splitext(in_path)
        out_path = base + "-美化版" + (ext or ".png")
    _save_rgba(res, out_path)
    return out_path, style

if __name__ == "__main__":
    argv = sys.argv
    args = argv[argv.index("--") + 1:] if "--" in argv else argv[1:]
    style = 'auto'; inplace = False; strength = 1.0; suffix = "-美化版"; files = []
    i = 0
    while i < len(args):
        a = args[i]
        if a == '--style' and i + 1 < len(args): style = args[i + 1]; i += 2
        elif a == '--strength' and i + 1 < len(args): strength = float(args[i + 1]); i += 2
        elif a == '--suffix' and i + 1 < len(args): suffix = args[i + 1]; i += 2
        elif a == '--inplace': inplace = True; i += 1
        elif a.startswith('--'): print("AUTO_BEAUTIFY unknown arg:", a); sys.exit(2)
        else: files.append(a); i += 1
    if not files:
        print("AUTO_BEAUTIFY: no input files"); sys.exit(1)
    # 允许 "输入 输出" 成对写法
    pairs = []
    if len(files) == 2 and files[1].lower().endswith('.png') and not inplace:
        pairs = [(files[0], files[1])]
    else:
        for f in files:
            if inplace:
                pairs.append((f, f))
            else:
                base, ext = os.path.splitext(f)
                pairs.append((f, base + suffix + (ext or '.png')))
    for src, dst in pairs:
        outp, used = beautify_file(src, dst, style=style, strength=strength)
        print("AUTO_BEAUTIFY_DONE", used, outp)
