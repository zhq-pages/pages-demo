#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
程序化生成页面背景图，不使用任何外部素材。

流程：
1. value noise（五次插值）+ 多八度叠加 => 连续标量场 U(x, y)；
2. 对 U 取"周期相位"，等相位线即等高线；线宽按 |∇U| 归一化，
   所以无论地形陡缓，屏幕上的线宽都是固定像素，不会忽粗忽细；
3. 底色为对角三色渐变 + 左上方柔和光源 + 右下压暗；
4. 叠颗粒，消除大面积渐变的色带。

用法：python3 scripts/make_background.py
输出：assets/bg-contour.webp（另有同名 .png 无损源）
"""

import os
import numpy as np
from PIL import Image, ImageFilter

SS = 2                      # 超采样倍数，最后降采样得到抗锯齿
W, H = 1920, 1080
OW, OH = W * SS, H * SS
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "assets", "bg-contour.webp")

rng = np.random.default_rng(20261204)


def value_noise(h, w, cells, rng):
    """五次插值的 value noise：平滑、无缩放平台、无方向性条纹。"""
    g = rng.random((cells + 2, cells + 2)).astype(np.float32)

    gx = np.linspace(0, cells, w, endpoint=False, dtype=np.float32)
    gy = np.linspace(0, cells, h, endpoint=False, dtype=np.float32)

    x0 = np.floor(gx).astype(np.int32)
    y0 = np.floor(gy).astype(np.int32)
    fx = (gx - x0)[None, :]
    fy = (gy - y0)[:, None]

    # 五次平滑曲线 6t^5-15t^4+10t^3，比三次插值更平滑（二阶导连续）
    ux = fx * fx * fx * (fx * (fx * 6 - 15) + 10)
    uy = fy * fy * fy * (fy * (fy * 6 - 15) + 10)

    x0g = x0[None, :]
    y0g = y0[:, None]

    n00 = g[y0g, x0g]
    n10 = g[y0g, x0g + 1]
    n01 = g[y0g + 1, x0g]
    n11 = g[y0g + 1, x0g + 1]

    nx0 = n00 + (n10 - n00) * ux
    nx1 = n01 + (n11 - n01) * ux
    return nx0 + (nx1 - nx0) * uy


def gauss_blur(a, sigma):
    """可分离高斯模糊（PIL 的 GaussianBlur 不支持 F 模式浮点图）。"""
    radius = max(1, int(round(sigma * 3)))
    k = np.arange(-radius, radius + 1, dtype=np.float32)
    k = np.exp(-(k ** 2) / (2.0 * sigma ** 2))
    k /= k.sum()
    # 沿 x
    pad = np.pad(a, ((0, 0), (radius, radius)), mode="reflect")
    a = sum(k[i] * pad[:, i:i + a.shape[1]] for i in range(k.size))
    # 沿 y
    pad = np.pad(a, ((radius, radius), (0, 0)), mode="reflect")
    a = sum(k[i] * pad[i:i + a.shape[0], :] for i in range(k.size))
    return a.astype(np.float32)


def fbm(h, w, rng):
    """分形叠加：5 个八度，幅度 0.5 递减。"""
    out = np.zeros((h, w), dtype=np.float32)
    amp, cells, norm = 1.0, 3, 0.0
    for _ in range(5):
        out += amp * value_noise(h, w, cells, rng)
        norm += amp
        amp *= 0.5
        cells = max(3, int(cells * 2.1))
    out /= norm
    # 轻微模糊，去掉极高频残留，让线条顺滑
    return gauss_blur(out, 1.6)


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def lerp(a, b, t):
    return a + (b - a) * t


yy, xx = np.mgrid[0:OH, 0:OW].astype(np.float32)
u = xx / (OW - 1.0)
v = yy / (OH - 1.0)

# ---------- 底色 ----------
c_top = np.array([0.035, 0.098, 0.110], dtype=np.float32)   # 墨青
c_mid = np.array([0.047, 0.145, 0.176], dtype=np.float32)   # 青绿
c_bot = np.array([0.020, 0.047, 0.106], dtype=np.float32)   # 深海蓝

t = np.clip(u * 0.55 + v * 0.45, 0.0, 1.0)[..., None]
base = np.where(t < 0.5,
                lerp(c_top, c_mid, t / 0.5),
                lerp(c_mid, c_bot, (t - 0.5) / 0.5))

# 左上柔光
dist2 = (u - 0.30) ** 2 * 1.15 + (v - 0.20) ** 2
base = base + np.exp(-dist2 / 0.30)[..., None] * np.array([0.10, 0.24, 0.22], dtype=np.float32)

# 右下压暗
shade = np.exp(-((u - 0.95) ** 2 + (v - 0.95) ** 2) / 0.35)[..., None]
base = base * (1.0 - 0.38 * shade)

# ---------- 等高线 ----------
field = fbm(OH, OW, rng)
field = field * (1.0 + 0.18 * (u - v))          # 沿对角轻微拉伸，线条有流向

freq = 10.0
phase = field * freq

# 相位梯度：把"相位单位"换算成"像素"，线宽才能均匀
gy, gx = np.gradient(phase)
grad_px = np.sqrt(gx * gx + gy * gy) + 1e-6
frac = phase - np.floor(phase)
d = np.abs(frac - 0.5)
d_px = d / grad_px                              # 到线中心的像素距离

half_w = 0.9 * SS                               # 半线宽（像素）
line = 1.0 - smoothstep(half_w * 0.35, half_w, d_px)

height = (field - field.min()) / (field.max() - field.min())
line_color = np.array([0.44, 0.93, 0.85], dtype=np.float32)     # 青绿

# 主线：弱线条 + 场值调制，低处更暗，形成地图的层次
line_int = line * (0.30 + 0.95 * height ** 1.5)
img = base + line_int[..., None] * line_color * 0.42

# 副主线：每 5 个周期一条稍粗的，节奏感
main = (1.0 - smoothstep(half_w * 0.4, half_w * 2.0, d_px)) * (height ** 2.0)
img = img + (main * 0.14)[..., None] * line_color

# ---------- 暗角 + 颗粒 ----------
r = np.sqrt((u - 0.5) ** 2 + (v - 0.5) ** 2) / 0.707
img = img * (1.0 - 0.26 * smoothstep(0.30, 1.0, r))[..., None]

rgb = np.clip(img, 0.0, 1.0)
arr = (rgb * 255.0 + 0.5).astype(np.uint8)

im = Image.fromarray(arr, mode="RGB").resize((W, H), Image.LANCZOS)
# 降采样后再补一次极轻颗粒，避免 8bit 量化产生色带
small = np.asarray(im, dtype=np.float32) / 255.0
small = small + rng.normal(0.0, 0.006, (H, W, 1)).astype(np.float32)
final = (np.clip(small, 0, 1) * 255.0 + 0.5).astype(np.uint8)

os.makedirs(os.path.dirname(OUT), exist_ok=True)
im_out = Image.fromarray(final, mode="RGB")
im_out.save(OUT, "WEBP", quality=92, method=6)          # 页面实际引用的文件
im_out.save(OUT.replace(".webp", ".png"), "PNG", optimize=True)  # 无损源文件
print("saved:", OUT, im_out.size,
      f"{os.path.getsize(OUT) / 1024:.0f} KB")