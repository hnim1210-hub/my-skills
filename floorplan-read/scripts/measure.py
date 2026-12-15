#!/usr/bin/env python3
"""Đo tường trên ảnh mặt bằng (dưới điểm ảnh). Dùng được cho 3 kiểu vẽ tường:
  --mode color   : tường tô màu (be, xám ấm...). Mẫu màu lấy bằng --color R,G,B hoặc tự chọn màu đậm có diện tích lớn.
                   Có --chroma: dùng độ chênh R−B (loại nét đen/xám trung tính của đồ đạc, gạch hoa).
  --mode dark    : tường tô đen/xám đặc (độ sáng < --thr).
  --mode outline : tường chỉ có hai nét viền đậm, ruột trắng. Mặt tường = tâm mỗi nét viền; một đoạn tường =
                   cặp nét cách nhau ≤ --maxwall px.
Bề rộng cửa/cửa sổ/lối mở (Q7) đo bằng lệnh gap: khoảng hở giữa hai đầu THÂN tường (ô chờ), không tính nét khung.

Lệnh:
  measure.py IMG mask OUT.png [--mode ..]            ảnh mặt nạ tường phóng ×2 để soát bằng mắt
  measure.py IMG runs r120 c300 ... [--mode ..]      các đoạn tường trên hàng r / cột c: (mép đầu, mép cuối, dày) px
  measure.py IMG gap r120 280 330                    ô chờ tường (Q7) của cửa/cửa sổ trên hàng/cột (đường tim tường),
                                                     a..b bao quanh khe: mép hai đầu thân tường, bỏ qua nét chặn/khung
  measure.py IMG crop x0 y0 x1 y1 k OUT.png          cắt và phóng ×k (LANCZOS) để đọc số, vạch chặn
  measure.py arc x1,y1 x2,y2 ... --corner xc,yc --quadrant tl|tr|bl|br
                                                     khớp bán kính đường tim một góc cong tiếp xúc hai đường tim
                                                     (xc = đường tim tường đứng, yc = đường tim tường ngang)
"""
import argparse, math, sys
import numpy as np
from PIL import Image


def load(path):
    return np.array(Image.open(path).convert("RGB")).astype(float)


def auto_color(a):
    px = a.reshape(-1, 3).astype(int)
    lum = px.mean(1)
    cand = px[(lum > 40) & (lum < 215)]
    vals, cnt = np.unique(cand, axis=0, return_counts=True)
    return vals[cnt.argmax()]


def coverage(a, mode, color=None, thr=110, chroma=False, stops=True, tol=40):
    """0..1 'độ phủ tường' mỗi pixel (biên mềm để đo dưới điểm ảnh)."""
    lum = a.mean(2)
    if mode == "color":
        c = np.array(color if color is not None else auto_color(a), float)
        if chroma:
            span = max(c[0] - c[2], 4)
            cov = np.clip((a[:, :, 0] - a[:, :, 2]) / span, 0, 1)
        else:
            d = np.abs(a - c).sum(2)
            cov = np.clip(1 - (d - tol) / (2 * tol), 0, 1)
        if stops:
            cov = np.maximum(cov, np.clip((thr - lum) / 40 + 0.5, 0, 1) * _near(cov))
    elif mode == "dark":
        cov = np.clip((thr - lum) / 40 + 0.5, 0, 1)
    else:  # outline: nét đậm; phần ruột giữa hai nét được lấp khi đo đoạn (xem runs_outline)
        cov = np.clip((thr - lum) / 40 + 0.5, 0, 1)
    return cov


def _near(cov, r=3):
    """chỉ nhận nét đen nằm sát mảng tường (nét chặn cửa), không nhận nét đồ đạc ở xa."""
    m = cov >= 0.5
    out = m.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            out |= np.roll(np.roll(m, dy, 0), dx, 1)
    return out.astype(float)


def edges(v, off=0, minlen=2):
    out, i, n = [], 0, len(v)
    while i < n:
        if v[i] >= 0.5:
            j = i
            while j < n and v[j] >= 0.5:
                j += 1
            s = i - (v[i - 1] if i > 0 else 0)
            e = j + (v[j] if j < n else 0)
            if j - i >= minlen:
                out.append((round(s + off, 1), round(e + off, 1), round(e - s, 1)))
            i = j
        else:
            i += 1
    return out


def runs_outline(v, maxwall):
    """cặp nét viền -> đoạn tường từ tâm nét đầu tới tâm nét sau."""
    strokes = [((s + e) / 2) for s, e, _ in edges(v, minlen=1)]
    out, k = [], 0
    while k < len(strokes) - 1:
        if strokes[k + 1] - strokes[k] <= maxwall:
            out.append((round(strokes[k], 1), round(strokes[k + 1], 1), round(strokes[k + 1] - strokes[k], 1)))
            k += 2
        else:
            k += 1
    return out


def stop_line(lum, edge, direction, reach=4):
    """tâm nét chặn cửa (nét đậm) sát đầu tường; không có thì trả về chính mép tường."""
    i0 = int(math.floor(edge)) if direction > 0 else int(math.ceil(edge)) - 1
    idx = [i0 + direction * k for k in range(-1, reach + 1) if 0 <= i0 + direction * k < len(lum)]
    w = np.array([max(0.0, 130 - lum[i]) for i in idx])
    if w.sum() == 0:
        return edge
    return float((np.array(idx) + 0.5) @ w / w.sum())


def wall_gap(lum, lo, hi, minrun=3, uniform=12):
    """Ô chờ tường (Q7). Từ giữa [lo, hi] đi ra hai phía tới đoạn >= minrun pixel tô ĐỀU (chênh sáng <= uniform,
    không trắng) = thân tường; dùng được cho tường tô sáng lẫn tô đậm (độ sáng ~90). Mép ô chờ = TÂM nét viền đầu tường
    (nét đậm hơn thân tường, liền thân tường), tính dưới điểm ảnh; không có nét viền thì lấy biên thân tường.
    Nét chặn/khung và nét cánh cửa (mảnh, tách khỏi thân tường) bị bỏ qua. Không thấy tường trong [lo, hi] -> None."""
    n = len(lum); lo = max(0, int(lo)); hi = min(n, int(hi))
    if hi - lo < 2 * minrun + 1:
        return None

    def wallish(i):
        if i < 0 or i + minrun > n:
            return False
        seg = lum[i:i + minrun]
        return seg.max() <= 235 and seg.max() - seg.min() <= uniform

    def edge(k, step):
        """k: pixel đầu tiên ngoài thân tường (phía khe); step: hướng vào khe."""
        body = float(np.median(lum[k - step * minrun: k: step] if step > 0 else lum[k + 1: k + 1 + minrun]))
        thr = min(body - 30, 180)
        idx, t = [], k
        for _ in range(4):           # nét viền liền thân tường; cho phép 1 pixel chuyển tiếp (khử răng cưa) trước nét
            if not 0 <= t < n:
                break
            v = lum[t]
            if v < thr:
                idx.append(t)
            elif v < body - 15 and not idx:
                pass
            else:
                break
            t += step
        if not idx:
            return float(k if step > 0 else k + 1)
        w = np.array([thr - lum[i] + 1 for i in idx])
        return float((np.array(idx) + 0.5) @ w / w.sum())

    c = (lo + hi) // 2
    i = c
    while i - minrun >= lo and not wallish(i - minrun):
        i -= 1
    j = c
    while j + minrun <= hi and not wallish(j):
        j += 1
    if i - minrun < lo or j + minrun > hi:
        return None
    return round(edge(i, +1), 1), round(edge(j - 1, -1), 1)


def line(cov, spec):
    k, v = spec[0], int(spec[1:])
    return cov[v, :] if k == "r" else cov[:, v]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("img"); ap.add_argument("cmd"); ap.add_argument("args", nargs="*")
    ap.add_argument("--mode", default="color", choices=["color", "dark", "outline"])
    ap.add_argument("--color"); ap.add_argument("--chroma", action="store_true")
    ap.add_argument("--thr", type=float, default=110); ap.add_argument("--no-stops", action="store_true")
    ap.add_argument("--maxwall", type=float, default=30)
    ap.add_argument("--minrun", type=int, default=3); ap.add_argument("--uniform", type=float, default=12)
    ap.add_argument("--corner"); ap.add_argument("--quadrant", default="br")
    a = ap.parse_args()
    if a.img == "arc" or a.cmd == "arc":
        pts = [tuple(map(float, p.split(","))) for p in ([a.cmd] if a.img == "arc" else []) + a.args if "," in p]
        xc, yc = map(float, a.corner.split(","))
        sx = -1 if "r" in a.quadrant else 1  # tâm cung lệch vào phía trong góc
        sy = -1 if "b" in a.quadrant else 1
        best = min((sum((math.dist(p, (xc + sx * R, yc + sy * R)) - R) ** 2 for p in pts), R)
                   for R in np.arange(2, 400, 0.1))
        print(f"R = {best[1]:.1f} px, rms = {math.sqrt(best[0] / len(pts)):.2f} px")
        return
    img = load(a.img)
    col = tuple(map(int, a.color.split(","))) if a.color else None
    cov = coverage(img, a.mode, col, a.thr, a.chroma, not a.no_stops)
    if a.cmd == "mask":
        m = (cov < 0.5).astype(np.uint8) * 255
        Image.fromarray(m).resize((m.shape[1] * 2, m.shape[0] * 2), Image.NEAREST).save(a.args[0])
        print("mask:", a.args[0], "màu tường:", col if col else (auto_color(img).tolist() if a.mode == "color" else a.mode))
    elif a.cmd == "runs":
        for s in a.args:
            v = line(cov, s)
            print(s, runs_outline(v, a.maxwall) if a.mode == "outline" else edges(v))
    elif a.cmd == "gap":
        s, lo, hi = a.args[0], float(a.args[1]), float(a.args[2])
        lum = line(img.mean(2), s)
        g = wall_gap(lum, lo, hi, a.minrun, a.uniform)
        if g is None:
            print(s, "không thấy thân tường hai phía trong khoảng đã cho (đổi hàng/cột hoặc nới khoảng)")
        else:
            print(s, f"ô chờ tường (Q7) {g[0]}..{g[1]} = {g[1] - g[0]:.1f} px")
    elif a.cmd == "crop":
        x0, y0, x1, y1, k = map(int, a.args[:5])
        im = Image.open(a.img).convert("RGB").crop((x0, y0, x1, y1))
        im.resize((im.width * k, im.height * k), Image.LANCZOS).save(a.args[5])
        print("đã lưu", a.args[5])

if __name__ == "__main__":
    main()
