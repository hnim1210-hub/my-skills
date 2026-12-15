#!/usr/bin/env python3
"""Dựng project.json từ plan.json (mô tả mặt bằng bằng TÊN mặt tường) + fit.json (vị trí mm đã khớp).
Không chứa gì riêng cho một bản vẽ: mọi thứ riêng nằm trong plan.json của dự án.

Usage: build.py plan.json fit.json project.json

plan.json:
{
 "project": {"name", "variant", "sourceImage", "drawingUnit", "drawingUnitConfirmed", "notes",
             "ceilingHeight": null | số mm (null -> 2700, nguồn default + issue)},
 "vars": {"R": "990"},                     # biến phụ, biểu thức được (tính theo thứ tự)
 "walls": [
   {"id","kind","h":[yMặtA,yMặtB],"x":[từ,đến]}          # tường ngang: đường tim giữa 2 mặt, dày = hiệu
   {"id","kind","v":[xMặtA,xMặtB],"y":[từ,đến]}          # tường đứng
   {"id","kind","start":[ex,ey],"end":[ex,ey],"thickness":e,"arcMid":[ex,ey]}   # tổng quát / cong
   ... "height": null|e, "sources": {...}  (khoá thiếu được điền mặc định) ],
 "openings": [{"id","wall","type","at":[e1,e2],"swing":{"hinge","side"}|null,"height":e|null,"sillHeight":e|null,
               "sources":{}}],          # at = toạ độ 2 nét chặn/mép ô cửa theo trục của tường thẳng
 "rooms": [{"id","name","type","polygon":[[ex,ey], {"arc":{"c":[ex,ey],"r":e,"a0":độ,"a1":độ,"step":10}}, ...]}],
 "fixtures": [{"id","room","category","name","box":[x0,y0,x1,y1] | "center":[x,y],"size":[w,d],
               "h":e|null,"elevation":e|null,"rotation":0,"sources":{}}],
 "issues": [{"kind","target","message"}]
}
Biểu thức (chuỗi) dùng được: tên mặt tường trong fit.json, biến vars, số, + - * /, mid(a,b), pxX(px), pxY(px)
(đổi toạ độ ảnh sang mm cho chi tiết không nằm trong bảng mặt tường), cos, sin, radians.

Mặc định theo quy ước Q3: cửa đi / lối mở cao 2200 (default), bậu 0 (default); cửa sổ cao và bậu = null (default);
trần 2700 (default). Builder tự thêm issues cho các giá trị mặc định và cho mâu thuẫn trong fit.json.
"""
import json, math, re, sys

DOOR_H, CEIL_H = 2200, 2700
SNAP_T = [100, 110, 120, 200, 220]   # bề dày tường trong hay gặp: làm tròn về đây khi lệch <= 1 px


def main(plan_p, fit_p, out_p):
    plan, fit = json.load(open(plan_p)), json.load(open(fit_p))
    fx, fy = fit["x"], fit["y"]
    env = {}
    # Quy tắc làm tròn thống nhất: mặt tường làm tròn tới 1 mm TRƯỚC khi dựng; mọi toạ độ xuất ra làm tròn 0,1 mm
    # (đường tim giữa hai mặt nguyên có thể là x,5) -> mép tường, mép khối, cạnh phòng trùng nhau chính xác, không khe.
    env.update({k: float(round(v)) for k, v in fx["faces"].items()})
    env.update({k: float(round(v)) for k, v in fy["faces"].items()})
    env.update(mid=lambda a, b: (a + b) / 2, cos=math.cos, sin=math.sin, radians=math.radians,
               pxX=lambda p: (p - fx["originPx"]) * fx["mmPerPx"], pxY=lambda p: (p - fy["originPx"]) * fy["mmPerPx"])

    def E(e):
        if e is None or isinstance(e, (int, float)):
            return e
        return eval(str(e), {"__builtins__": {}}, env)

    # ---- làm tròn bề dày tường trong (đo ảnh) về giá trị thường gặp khi lệch <= 1 px; mặt bị khoá bởi số ghi không dời
    fixed = {n for F in (fx, fy) for d in F.get("dims", []) for n in (d["from"], d["to"])}
    fixed_dims = set(fixed)
    snapped = []
    for w in plan["walls"]:
        pair = w.get("h") or w.get("v")
        if not pair or w["kind"] not in ("interior", "partition") or "thickness" in w.get("sources", {}):
            continue
        fa, fb = pair
        if fa not in env or fb not in env or not isinstance(env[fa], (int, float)):
            continue
        t = env[fb] - env[fa]; spx = (fy if "h" in w else fx)["mmPerPx"]
        v = min(SNAP_T, key=lambda c: abs(t - c))
        if abs(t - v) > spx or abs(t - v) < 0.5:
            continue
        if fa not in fixed and fb not in fixed:
            m = (env[fa] + env[fb]) / 2; env[fa], env[fb] = m - v / 2, m + v / 2
        elif fa not in fixed:
            env[fa] = env[fb] - v
        elif fb not in fixed:
            env[fb] = env[fa] + v
        else:
            continue
        fixed |= {fa, fb}; snapped.append(f"{w['id']} {t:.0f}→{v}")

    for k, v in plan.get("vars", {}).items():
        env[k] = E(v)

    # ---- Q1: hình học dùng mặt dính tới số ghi bị loại -> nguồn "estimated"
    tainted = {n for F in (fx, fy) for d in F.get("excludedDims", []) for n in (d["from"], d["to"])}
    taint_re = re.compile(r"\b(" + "|".join(map(re.escape, tainted)) + r")\b") if tainted else None

    def touched(obj):
        return bool(taint_re and taint_re.search(json.dumps(obj, ensure_ascii=False)))

    def R(v): return round(v, 1) + 0.0

    def P(x, y): return {"x": R(x), "y": R(y)}

    issues = []

    def issue(kind, target, msg):
        issues.append({"id": f"I{len(issues) + 1:02d}", "kind": kind, "target": target, "message": msg, "resolved": False})

    # ---- walls
    walls, wmap = [], {}
    for w in plan["walls"]:
        src = {"start": "computed", "end": "computed", "thickness": "estimated", "height": "default"}
        if "h" in w:
            a, b = E(w["h"][0]), E(w["h"][1]); y = (a + b) / 2
            st, en, t, arc = (E(w["x"][0]), y), (E(w["x"][1]), y), b - a, None
        elif "v" in w:
            a, b = E(w["v"][0]), E(w["v"][1]); x = (a + b) / 2
            st, en, t, arc = (x, E(w["y"][0])), (x, E(w["y"][1])), b - a, None
        else:
            st, en, t = tuple(map(E, w["start"])), tuple(map(E, w["end"])), E(w["thickness"])
            arc = tuple(map(E, w["arcMid"])) if w.get("arcMid") else None
        if arc:
            src["arcMid"] = "estimated"
        pair = w.get("h") or w.get("v")
        if pair and all(n in fixed_dims for n in pair):
            src["thickness"] = "computed"   # hai mặt đều do số ghi quyết định
        src.update(w.get("sources", {}))
        if touched(w):
            src.update(start="estimated", end="estimated", thickness="estimated")
        o = {"id": w["id"], "level": "L1", "start": P(*st), "end": P(*en), "arcMid": P(*arc) if arc else None,
             "thickness": R(abs(t)), "height": E(w.get("height")), "kind": w["kind"], "sources": src,
             "confirmed": False}
        walls.append(o); wmap[o["id"]] = o

    # ---- openings
    openings = []
    n_door = n_win = 0
    for op in plan.get("openings", []):
        w = wmap[op["wall"]]
        if w["arcMid"]:
            raise SystemExit(f"{op['id']}: cửa trên tường cong chưa hỗ trợ 'at'")
        horiz = w["start"]["y"] == w["end"]["y"]
        s = w["start"]["x"] if horiz else w["start"]["y"]; e = w["end"]["x"] if horiz else w["end"]["y"]
        j = sorted(map(E, op["at"]))
        off = j[0] - s if e > s else s - j[1]
        door = op["type"] != "window"
        src = {"offset": "computed", "width": "estimated"}
        h = E(op.get("height")); sill = E(op.get("sillHeight"))
        if door:
            if h is None:
                h = DOOR_H; src["height"] = "default"; n_door += 1
            if sill is None:
                sill = 0; src["sillHeight"] = "default"
        else:
            src.setdefault("height", "default"); src.setdefault("sillHeight", "default")
            if h is None or sill is None:
                n_win += 1
        src.setdefault("height", "drawing"); src.setdefault("sillHeight", "drawing")
        src.update(op.get("sources", {}))
        if touched(op):
            src.update(offset="estimated", width="estimated")
        openings.append({"id": op["id"], "wall": w["id"], "type": op["type"], "offset": R(off),
                         "width": R(j[1] - j[0]), "height": h, "sillHeight": sill, "swing": op.get("swing"),
                         "sources": src, "confirmed": False})

    # ---- rooms
    rooms = []
    for r in plan["rooms"]:
        pts = []
        for p in r["polygon"]:
            if isinstance(p, dict):
                a = p["arc"]; c = tuple(map(E, a["c"])); rad = E(a["r"])
                a0, a1, stp = E(a["a0"]), E(a["a1"]), E(a.get("step", 10))
                n = max(1, int(round(abs(a1 - a0) / stp)))
                pts += [(c[0] + rad * math.cos(math.radians(a0 + (a1 - a0) * k / n)),
                         c[1] + rad * math.sin(math.radians(a0 + (a1 - a0) * k / n))) for k in range(n + 1)]
            else:
                pts.append((E(p[0]), E(p[1])))
        clean = []
        for q in pts:
            if not clean or math.dist(q, clean[-1]) > 0.5:
                clean.append(q)
        if math.dist(clean[0], clean[-1]) <= 0.5:
            clean.pop()
        src = {"polygon": "computed", "area": "computed"}; src.update(r.get("sources", {}))
        if touched(r):
            src["polygon"] = "estimated"
        rooms.append({"id": r["id"], "level": "L1", "name": r["name"], "type": r["type"],
                      "polygon": [P(*q) for q in clean], "area": None, "sources": src, "confirmed": False})

    # ---- fixtures
    fixtures = []
    for f in plan.get("fixtures", []):
        if "box" in f:
            x0, y0, x1, y1 = map(E, f["box"]); c = ((x0 + x1) / 2, (y0 + y1) / 2); w, d = abs(x1 - x0), abs(y1 - y0)
        else:
            c = tuple(map(E, f["center"])); w, d = map(E, f["size"])
        src = {"position": "estimated", "size": "estimated", "rotation": "default", "elevation": "default"}
        src.update(f.get("sources", {}))
        if touched(f):
            src.update(position="estimated", size="estimated")
        h = E(f.get("h"))
        fixtures.append({"id": f["id"], "room": f["room"], "category": f["category"], "name": f["name"],
                         "position": P(*c), "size": {"w": R(w), "d": R(d), "h": h},
                         "rotation": f.get("rotation", 0), "elevation": E(f.get("elevation", 0)),
                         "joineryDetail": None, "sources": src, "confirmed": False})

    # ---- issues: tự sinh + của plan
    pj = plan["project"]
    ch = pj.get("ceilingHeight")
    if ch is None:
        ch = CEIL_H
        issue("missing", "L1", f"Chưa có chiều cao trần: tạm để {CEIL_H} mm (mặc định). Đề nghị Thiếu chủ cho số thật.")
    if n_door:
        issue("missing", None, f"{n_door} cửa đi/lối mở chưa có chiều cao trên bản vẽ: tạm {DOOR_H} mm (mặc định).")
    if n_win:
        issue("missing", None, f"{n_win} cửa sổ chưa có cao độ bậu và chiều cao: để trống (null), chờ Thiếu chủ nhập.")
    issue("guess", None, f"Tỷ lệ ảnh: X {fx['mmPerPx']:.2f}, Y {fy['mmPerPx']:.2f} mm/px. Mọi mặt tường và mép cửa "
          f"chỉ đo trên ảnh có sai số tới {max(fx['pixelResidualMax'], fy['pixelResidualMax']):.0f} mm so với số ghi "
          f"(ngưỡng {max(fx['pixelTolerance'], fy['pixelTolerance']):.0f} mm); phần không có số ghi chỉ chính xác ±1 px.")
    for ax, F in (("X", fx), ("Y", fy)):
        for d in F.get("excludedDims", []):
            issue("conflict", None, f"Trục {ax}: số ghi '{d['label']}' = {d['mm']} mm nhưng hình vẽ đo được {d['measuredMm']} mm "
                  f"(lệch {d['deviation']} mm, quá ngưỡng). Theo quy ước Q1 dựng theo hình vẽ; cần Thiếu chủ xác nhận.")
        dc = F.get("dimConflicts", [])
        if dc:
            issue("conflict", None, f"Trục {ax}: các chuỗi số ghi khép vòng không khớp nhau, phép khớp phải chia lệch "
                  f"(tới {max(abs(d['residual']) for d in dc):.0f} mm mỗi số): "
                  + "; ".join(f"'{d['label']}' ghi {d['mm']}, dựng {d['fitted']:.0f}" for d in dc) + ". Cần Thiếu chủ xác nhận.")
        for n in F.get("pixelConflicts", []):
            issue("conflict", None, f"Trục {ax}: mặt '{n}' lệch số đo ảnh {F['pixelResiduals'][n]} mm (quá ngưỡng).")
    if snapped:
        issue("guess", None, "Bề dày tường trong đo ảnh, đã làm tròn về giá trị thường gặp (lệch ≤ 1 px): " + ", ".join(snapped) + ".")
    for it in plan.get("issues", []):
        issue(it["kind"], it.get("target"), it["message"])

    out = {
        "schemaVersion": "1.0",
        "project": {"name": pj["name"], "variant": pj.get("variant"), "sourceImage": pj["sourceImage"],
                    "drawingUnit": pj["drawingUnit"], "drawingUnitConfirmed": pj.get("drawingUnitConfirmed", False),
                    "imageCalibration": {"mmPerPxX": fx["mmPerPx"], "mmPerPxY": fy["mmPerPx"],
                                         "originPx": {"x": fx["originPx"], "y": fy["originPx"]}},
                    "notes": pj.get("notes")},
        "approval": {"status": "draft", "version": 1, "approvedAt": None, "approvedBy": None},
        "coordinateSystem": {"origin": "top-left", "x": "right", "y": "down", "unit": "mm", "wallReference": "centerline"},
        "levels": [{"id": "L1", "name": pj.get("levelName", "Tầng 1"), "floorElevation": 0, "ceilingHeight": ch,
                    "sources": {"floorElevation": "default",
                                "ceilingHeight": "default" if pj.get("ceilingHeight") is None else "drawing"}}],
        "walls": walls, "openings": openings, "rooms": rooms, "fixtures": fixtures,
        "surfaces": [], "ceilingZones": [], "materials": [], "issues": issues,
    }
    with open(out_p, "w") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1); fh.write("\n")
    print(f"{out_p}: {len(walls)} tường, {len(openings)} cửa, {len(rooms)} phòng, {len(fixtures)} đồ, {len(issues)} vấn đề")


if __name__ == "__main__":
    main(*sys.argv[1:4])
