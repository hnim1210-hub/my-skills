#!/usr/bin/env python3
"""Fit wall-face positions (mm) per axis from pixel measurements + drawing dimensions.

Input JSON (one file, both axes):
{
  "x": {"origin": "xo",                      # face that is 0 mm (outer corner)
        "faces": {"xo": 54.6, "xLi": 69.4},  # face name -> pixel coordinate (sub-pixel ok)
        "dims": [["xLi", "xP1", 4600, "110+181+169"]]},  # [from, to, mm, label]  (to - from = mm)
  "y": {...},
  "sigmaPx": 0.5,     # pixel measurement noise (px), default 0.5
  "sigmaDim": 1.0     # dimension noise (mm), default 1 (drawing numbers are ~exact)
}
Unknowns per axis: scale s (mm/px) and every face position f (mm); origin face fixed at 0.
Equations: f_i - s*(p_i - p_origin) = 0  (weight 1/(sigmaPx*s0)),  f_b - f_a = d  (weight 1/sigmaDim).

Quy ước Q1 (số ghi mâu thuẫn hình vẽ -> THEO HÌNH VẼ): trước khi khớp, mỗi số ghi được so với khoảng đo trên
ảnh (theo tỷ lệ = tổng số ghi / tổng khoảng px, để số dài nặng ký hơn số ngắn). Lệch quá ngưỡng max(10 mm, 2*mm/px) -> số đó bị LOẠI khỏi phép khớp (vào
"excludedDims", kèm số ghi và số đo), hình học lấy theo ảnh; người dựng phải ghi issue "conflict" và nguồn
"estimated" cho phần hình học liên quan. Lặp lại tới khi không còn số nào bị loại.

Output JSON: per axis mmPerPx, originPx, faces (mm, rounded), residuals of every kept dim and pixel obs,
excludedDims (conflicts), dimConflicts (các số ghi khép vòng không khớp nhau: phép khớp phải chia lệch, residual > 1,5 mm), pixelConflicts.
Usage: fit_faces.py spec.json > fit.json
"""
import json, sys
import numpy as np


def fit_axis(ax, sigma_px=0.5, sigma_dim=1.0):
    faces = ax["faces"]; o = ax["origin"]
    for d in ax.get("dims", []):
        for n in d[:2]:
            if n not in faces:
                raise SystemExit(f"dims dùng mặt chưa khai báo: {n}")
    dims, excluded = list(ax.get("dims", [])), []
    while True:
        # tỷ lệ ước lượng theo TỔNG chiều dài (số dài nặng ký hơn số ngắn), không lấy trung vị từng số
        use = [d for d in dims if faces[d[1]] != faces[d[0]]]
        if not use:
            break
        sm = sum(abs(d[2]) for d in use) / sum(abs(faces[d[1]] - faces[d[0]]) for d in use)
        tol = max(10.0, 2 * sm)
        worst = max(use, key=lambda d: abs(d[2] - sm * (faces[d[1]] - faces[d[0]])))
        dev = worst[2] - sm * (faces[worst[1]] - faces[worst[0]])
        if abs(dev) <= tol:
            break
        dims.remove(worst)
        excluded.append({"from": worst[0], "to": worst[1], "mm": worst[2], "label": worst[3] if len(worst) > 3 else "",
                         "measuredMm": round(sm * (faces[worst[1]] - faces[worst[0]])), "deviation": round(dev)})
    names = [n for n in faces if n != o]
    idx = {n: i + 1 for i, n in enumerate(names)}  # 0 = scale
    p0 = faces[o]
    # tỷ lệ thô để đặt trọng số: tổng chiều dài số ghi / tổng khoảng px
    use = [d for d in dims if faces[d[1]] != faces[d[0]]]
    s0 = (sum(abs(d[2]) for d in use) / sum(abs(faces[d[1]] - faces[d[0]]) for d in use)) if use else 1.0
    rows, rhs, kinds = [], [], []
    wp = 1.0 / (sigma_px * s0); wd = 1.0 / sigma_dim
    for n in names:
        r = np.zeros(len(names) + 1); r[idx[n]] = wp; r[0] = -wp * (faces[n] - p0)
        rows.append(r); rhs.append(0.0); kinds.append(("px", n))
    for a, b, mm, *lab in dims:
        r = np.zeros(len(names) + 1)
        if a != o: r[idx[a]] -= wd
        if b != o: r[idx[b]] += wd
        rows.append(r); rhs.append(wd * mm); kinds.append(("dim", (a, b, mm, lab[0] if lab else "")))
    A = np.array(rows); y = np.array(rhs)
    sol, *_ = np.linalg.lstsq(A, y, rcond=None)
    s = float(sol[0]); f = {o: 0.0}
    for n in names: f[n] = float(sol[idx[n]])
    tol_px = max(10.0, 2 * s)
    res_px = {n: round(f[n] - s * (faces[n] - p0), 1) for n in names}
    res_dim = [{"from": a, "to": b, "mm": mm, "label": lab[0] if lab else "",
                "fitted": round(f[b] - f[a], 1), "residual": round(f[b] - f[a] - mm, 1)}
               for a, b, mm, *lab in dims]
    return {
        "mmPerPx": round(s, 4), "originPx": p0,
        "faces": {n: round(v) for n, v in f.items()},
        "pixelResidualMax": max([abs(v) for v in res_px.values()] or [0]),
        "pixelTolerance": round(tol_px, 1),
        "pixelResiduals": res_px,
        "pixelConflicts": [n for n, v in res_px.items() if abs(v) > tol_px],
        "dims": res_dim,
        "dimConflicts": [d for d in res_dim if abs(d["residual"]) > 1.5],
        "excludedDims": excluded,
    }


def main():
    spec = json.load(open(sys.argv[1]))
    sp, sd = spec.get("sigmaPx", 0.5), spec.get("sigmaDim", 1.0)
    out = {k: fit_axis(spec[k], sp, sd) for k in ("x", "y")}
    json.dump(out, sys.stdout, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
