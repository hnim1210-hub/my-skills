#!/usr/bin/env python3
"""Self-check a project.json (schema + integrity + geometry), recompute areas,
fill finish-surface placeholders, and draw an overlay on the source image.

Usage:
  check.py project.json                      # report only, exit 1 on any FAIL
  check.py project.json --fix-areas          # rewrite room.area from polygons
  check.py project.json --fill-surfaces      # (re)generate surfaces[] (floor, ceiling, wall faces)
  check.py project.json --overlay out.png    # draw walls/rooms/openings over sourceImage
  --schema PATH   (mặc định: tìm schema/project.schema.json đi ngược lên từ thư mục project.json;
                   không có thì dùng bản kèm skill: ../schema/project.schema.json)
  --root PATH     (thư mục gốc để tìm sourceImage tương đối; mặc định: đi ngược lên từ thư mục project.json
                   tới chỗ có file ảnh, rồi thư mục hiện tại. sourceImage tuyệt đối thì dùng thẳng.)

Conventions (same as schema): mm, origin top-left, +x right, +y down, walls by centerline.
"left"/"right" of a wall = as seen on the drawing when walking start -> end
(y-down screen: left of +x is -y). Room polygons clockwise on screen = positive shoelace.
"""
import argparse, json, math, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
BUNDLED_SCHEMA = os.path.abspath(os.path.join(HERE, "..", "schema", "project.schema.json"))


def find_up(start, rel):
    d = os.path.abspath(start)
    while True:
        cand = os.path.join(d, rel)
        if os.path.exists(cand):
            return cand
        nd = os.path.dirname(d)
        if nd == d:
            return None
        d = nd


def resolve_image(P, project_path, root=None):
    src = P["project"]["sourceImage"]
    if os.path.isabs(src):
        return src
    if root:
        return os.path.join(root, src)
    return find_up(os.path.dirname(project_path), src) or os.path.abspath(src)


def resolve_schema(project_path, given=None):
    if given:
        return given, None
    repo = find_up(os.path.dirname(project_path), os.path.join("schema", "project.schema.json"))
    note = None
    if repo and os.path.exists(BUNDLED_SCHEMA) and open(repo).read() != open(BUNDLED_SCHEMA).read():
        note = f"bản schema kèm skill khác {repo}: dùng bản của repo dự án; nên cập nhật bản kèm skill"
    return repo or BUNDLED_SCHEMA, note

# ---------- geometry ----------

def shoelace(poly):
    s = 0.0
    for i in range(len(poly)):
        x1, y1 = poly[i]; x2, y2 = poly[(i + 1) % len(poly)]
        s += x1 * y2 - x2 * y1
    return s / 2.0


def pts(poly):
    return [(p["x"], p["y"]) for p in poly]


def _orient(a, b, c):
    v = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    return 0 if abs(v) < 1e-6 else (1 if v > 0 else -1)


def proper_cross(p1, p2, q1, q2):
    """True if segments cross at a single interior point (touching / collinear = False)."""
    o1, o2 = _orient(p1, p2, q1), _orient(p1, p2, q2)
    o3, o4 = _orient(q1, q2, p1), _orient(q1, q2, p2)
    return o1 * o2 < 0 and o3 * o4 < 0


def on_segment(p, a, b, eps=0.5):
    if abs(_cross(a, b, p)) > eps * math.dist(a, b):
        return False
    return min(a[0], b[0]) - eps <= p[0] <= max(a[0], b[0]) + eps and \
        min(a[1], b[1]) - eps <= p[1] <= max(a[1], b[1]) + eps


def _cross(a, b, p):
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def point_in_poly(p, poly, strict=True):
    """strict: points on the boundary count as outside."""
    n = len(poly)
    for i in range(n):
        if on_segment(p, poly[i], poly[(i + 1) % n]):
            return not strict
    inside = False
    for i in range(n):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % n]
        if (y1 > p[1]) != (y2 > p[1]):
            xi = x1 + (p[1] - y1) * (x2 - x1) / (y2 - y1)
            if xi > p[0]:
                inside = not inside
    return inside


def self_intersects(poly):
    n = len(poly)
    for i in range(n):
        for j in range(i + 1, n):
            if abs(i - j) <= 1 or (i == 0 and j == n - 1):
                continue
            if proper_cross(poly[i], poly[(i + 1) % n], poly[j], poly[(j + 1) % n]):
                return True
    return False


def polys_overlap(a, b):
    for i in range(len(a)):
        for j in range(len(b)):
            if proper_cross(a[i], a[(i + 1) % len(a)], b[j], b[(j + 1) % len(b)]):
                return True
    # a vertex strictly inside the other, or edge midpoints strictly inside
    for P, Q in ((a, b), (b, a)):
        for k in range(len(P)):
            m = ((P[k][0] + P[(k + 1) % len(P)][0]) / 2, (P[k][1] + P[(k + 1) % len(P)][1]) / 2)
            if point_in_poly(P[k], Q) or point_in_poly(m, Q):
                return True
    return False


def circle3(a, m, b):
    ax, ay = a; bx, by = m; cx, cy = b
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    ux = ((ax**2 + ay**2) * (by - cy) + (bx**2 + by**2) * (cy - ay) + (cx**2 + cy**2) * (ay - by)) / d
    uy = ((ax**2 + ay**2) * (cx - bx) + (bx**2 + by**2) * (ax - cx) + (cx**2 + cy**2) * (bx - ax)) / d
    return (ux, uy), math.dist((ux, uy), a)


def wall_polyline(w, n=24):
    a = (w["start"]["x"], w["start"]["y"]); b = (w["end"]["x"], w["end"]["y"])
    if not w.get("arcMid"):
        return [a, b]
    m = (w["arcMid"]["x"], w["arcMid"]["y"])
    c, r = circle3(a, m, b)
    t0 = math.atan2(a[1] - c[1], a[0] - c[0]); tm = math.atan2(m[1] - c[1], m[0] - c[0])
    t1 = math.atan2(b[1] - c[1], b[0] - c[0])
    # choose sweep direction that passes through m
    def norm(t): return t % (2 * math.pi)
    sweep = norm(t1 - t0)
    if norm(tm - t0) > sweep:
        sweep -= 2 * math.pi
    return [(c[0] + r * math.cos(t0 + sweep * k / n), c[1] + r * math.sin(t0 + sweep * k / n)) for k in range(n + 1)]


def poly_len(pl):
    return sum(math.dist(pl[i], pl[i + 1]) for i in range(len(pl) - 1))


def point_at(pl, s):
    """point and unit direction at distance s along polyline."""
    for i in range(len(pl) - 1):
        L = math.dist(pl[i], pl[i + 1])
        if s <= L or i == len(pl) - 2:
            t = 0 if L == 0 else min(max(s / L, 0), 1)
            d = ((pl[i + 1][0] - pl[i][0]) / (L or 1), (pl[i + 1][1] - pl[i][1]) / (L or 1))
            return (pl[i][0] + d[0] * L * t, pl[i][1] + d[1] * L * t), d
        s -= L
    return pl[-1], (1, 0)


def side_normal(d, side):
    # left of d on a y-down screen: (dy, -dx)
    return (d[1], -d[0]) if side == "left" else (-d[1], d[0])


def clip_convex(subject, clip):
    """Sutherland–Hodgman: cắt đa giác bất kỳ bởi đa giác LỒI (chiều bất kỳ)."""
    if shoelace(clip) < 0:
        clip = clip[::-1]
    out = list(subject)
    for i in range(len(clip)):
        a, b = clip[i], clip[(i + 1) % len(clip)]
        inp, out = out, []
        if not inp:
            break
        def inside(p): return _cross(a, b, p) >= 0
        def inter(p, q):
            d1, d2 = _cross(a, b, p), _cross(a, b, q)
            t = d1 / (d1 - d2)
            return (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]))
        for k in range(len(inp)):
            p, q = inp[k - 1], inp[k]
            if inside(q):
                if not inside(p): out.append(inter(p, q))
                out.append(q)
            elif inside(p):
                out.append(inter(p, q))
    return out


def wall_quads(w, n=16):
    """chân tường dưới dạng các tứ giác lồi (tường cong chia đoạn)."""
    pl = wall_polyline(w, n); h = w["thickness"] / 2; qs = []
    for i in range(len(pl) - 1):
        a, b = pl[i], pl[i + 1]
        L = math.dist(a, b) or 1; nx, ny = -(b[1] - a[1]) / L * h, (b[0] - a[0]) / L * h
        qs.append([(a[0] + nx, a[1] + ny), (b[0] + nx, b[1] + ny), (b[0] - nx, b[1] - ny), (a[0] - nx, a[1] - ny)])
    return qs


def room_wall_overlap(poly, w):
    """diện tích (m²) phòng chồng lên chân tường; trừ phần các tứ giác liền kề chồng nhau là rất nhỏ."""
    return sum(abs(shoelace(c)) for q in wall_quads(w) for c in [clip_convex(poly, q)] if len(c) >= 3) / 1e6


def open_wall_ends(P, tol=5.0):
    """đầu tường hở: mặt cắt đầu tường (đoạn vuông góc dài bằng bề dày) không chạm tường nào khác."""
    ws = P["walls"]; out = []
    for w in ws:
        pl = wall_polyline(w, 16); h = w["thickness"] / 2
        for end, (p, q) in (("start", (pl[0], pl[1])), ("end", (pl[-1], pl[-2]))):
            L = math.dist(p, q) or 1; n = (-(q[1] - p[1]) / L, (q[0] - p[0]) / L)
            cap = [(p[0] + n[0] * h * k / 4, p[1] + n[1] * h * k / 4) for k in range(-4, 5)]
            ok = any(point_in_poly(c, _grow(qd, tol), strict=False)
                     for o in ws if o is not w for qd in wall_quads(o) for c in cap)
            if not ok:
                out.append(f"{w['id']}.{end}")
    return out


def _grow(q, d):
    cx = sum(p[0] for p in q) / 4; cy = sum(p[1] for p in q) / 4
    out = []
    for p in q:
        vx, vy = p[0] - cx, p[1] - cy; L = math.hypot(vx, vy) or 1
        out.append((p[0] + vx / L * d * 1.5, p[1] + vy / L * d * 1.5))
    return out


# ---------- checks ----------

def run_checks(P, schema_path):
    fails, warns, oks = [], [], []
    try:
        import jsonschema
        schema = json.load(open(schema_path))
        errs = sorted(jsonschema.Draft202012Validator(schema).iter_errors(P), key=lambda e: list(e.path))
        for e in errs[:20]:
            fails.append(f"schema: {'/'.join(map(str, e.path))}: {e.message[:160]}")
        if not errs:
            oks.append("schema hợp lệ")
    except ImportError:
        warns.append("chưa cài jsonschema: bỏ qua kiểm lược đồ")

    ids = {}
    for coll in ("levels", "walls", "openings", "rooms", "fixtures", "surfaces", "ceilingZones", "issues"):
        for o in P.get(coll, []):
            if o["id"] in ids:
                fails.append(f"trùng id {o['id']} ({coll}, {ids[o['id']]})")
            ids[o["id"]] = coll
    levels = {l["id"] for l in P["levels"]}
    walls = {w["id"]: w for w in P["walls"]}
    rooms = {r["id"]: r for r in P["rooms"]}
    for w in P["walls"]:
        if w["level"] not in levels: fails.append(f"{w['id']}: level không tồn tại")
        if math.dist((w["start"]["x"], w["start"]["y"]), (w["end"]["x"], w["end"]["y"])) < 1:
            fails.append(f"{w['id']}: tường dài 0")
    # openings inside their wall, not overlapping each other
    by_wall = {}
    for o in P["openings"]:
        w = walls.get(o["wall"])
        if not w:
            fails.append(f"{o['id']}: tường {o['wall']} không tồn tại"); continue
        L = poly_len(wall_polyline(w))
        if o["offset"] < 0 or o["offset"] + o["width"] > L + 0.5:
            fails.append(f"{o['id']}: ra ngoài tường {w['id']} (offset {o['offset']}+{o['width']} > {L:.0f})")
        by_wall.setdefault(w["id"], []).append(o)
    for wid, ops in by_wall.items():
        ops = sorted(ops, key=lambda o: o["offset"])
        for a, b in zip(ops, ops[1:]):
            if a["offset"] + a["width"] > b["offset"] + 0.5:
                fails.append(f"{a['id']} chồng lên {b['id']} trên {wid}")
    # rooms
    polys = {}
    for r in P["rooms"]:
        pl = pts(r["polygon"])
        polys[r["id"]] = pl
        if r["level"] not in levels: fails.append(f"{r['id']}: level không tồn tại")
        if pl[0] == pl[-1]: fails.append(f"{r['id']}: điểm đầu bị lặp lại ở cuối")
        if shoelace(pl) <= 0: fails.append(f"{r['id']}: đa giác không theo chiều kim đồng hồ (hoặc suy biến)")
        if self_intersects(pl): fails.append(f"{r['id']}: đa giác tự cắt")
        area = round(abs(shoelace(pl)) / 1e6, 2)
        if r.get("area") is None or abs(r["area"] - area) > 0.005:
            fails.append(f"{r['id']}: area {r.get('area')} ≠ tính từ hình học {area}")
    rl = list(P["rooms"])
    for i in range(len(rl)):
        for j in range(i + 1, len(rl)):
            if rl[i]["level"] == rl[j]["level"] and polys_overlap(polys[rl[i]["id"]], polys[rl[j]["id"]]):
                fails.append(f"phòng {rl[i]['id']} chồng lấn {rl[j]['id']}")
    # phòng không được chồng lên chân tường (> 0,01 m²), trừ tường thấp (partition có height < trần) chỉ cảnh báo
    ceil = {l["id"]: l["ceilingHeight"] for l in P["levels"]}
    for r in P["rooms"]:
        for w in P["walls"]:
            if w["level"] != r["level"]:
                continue
            ov = room_wall_overlap(polys[r["id"]], w)
            if ov > 0.01:
                low = w["kind"] == "partition" and w.get("height") and w["height"] < ceil.get(w["level"], 2700)
                (warns if low else fails).append(f"phòng {r['id']} chồng lên chân tường {w['id']} {ov:.2f} m²")
    ends = open_wall_ends(P)
    if ends:
        warns.append("đầu tường hở (không chạm tường khác): " + ", ".join(ends) +
                     " — đúng bản vẽ thì ghi issue, sai thì sửa toạ độ")
    for f in P["fixtures"]:
        if f["room"] not in rooms:
            fails.append(f"{f['id']}: phòng {f['room']} không tồn tại"); continue
        c = (f["position"]["x"], f["position"]["y"])
        if not point_in_poly(c, polys[f["room"]], strict=False):
            warns.append(f"{f['id']} ({f['name']}): tâm không nằm trong {f['room']}")
    for s in P["surfaces"]:
        if s["room"] not in rooms: fails.append(f"{s['id']}: phòng không tồn tại")
        if s.get("wall") and s["wall"] not in walls: fails.append(f"{s['id']}: tường không tồn tại")
    # mọi trường kích thước phải có khoá nguồn; giá trị null chỉ được mang nguồn "default"
    need = {"levels": ["floorElevation", "ceilingHeight"], "walls": ["start", "end", "thickness", "height"],
            "openings": ["offset", "width", "height", "sillHeight"], "rooms": ["polygon", "area"],
            "fixtures": ["position", "size", "rotation", "elevation"]}
    for coll, keys in need.items():
        for o in P.get(coll, []):
            src = o.get("sources") or {}
            ks = keys + (["arcMid"] if coll == "walls" and o.get("arcMid") else [])
            miss = [k for k in ks if k not in src]
            if miss:
                fails.append(f"{o['id']}: thiếu nguồn cho {', '.join(miss)}")
            for k in ks:
                if k in o and o[k] is None and k in src and src[k] != "default":
                    fails.append(f"{o['id']}: {k} = null nhưng nguồn ghi '{src[k]}' (phải là 'default')")
    for it in P["issues"]:
        if it.get("target") and it["target"] not in ids:
            warns.append(f"{it['id']}: target {it['target']} không tồn tại")
    if not fails:
        oks.append(f"toàn vẹn: {len(P['walls'])} tường, {len(P['openings'])} cửa, {len(P['rooms'])} phòng, "
                   f"{len(P['fixtures'])} đồ, {len(P['surfaces'])} mặt hoàn thiện")
    return fails, warns, oks


def fix_areas(P):
    for r in P["rooms"]:
        r["area"] = round(abs(shoelace(pts(r["polygon"]))) / 1e6, 2)


def fill_surfaces(P, step=150.0, probe=60.0):
    """floor + ceiling per room; one wall-face per (wall, side, room) found by probing
    points just beyond each wall face along its length."""
    out = []
    polys = {r["id"]: pts(r["polygon"]) for r in P["rooms"]}
    for r in P["rooms"]:
        out.append({"id": f"S_{r['id']}_san", "room": r["id"], "kind": "floor", "wall": None, "side": None,
                    "material": None, "finishLevel": None})
        out.append({"id": f"S_{r['id']}_tran", "room": r["id"], "kind": "ceiling", "wall": None, "side": None,
                    "material": None, "finishLevel": None})
    for w in P["walls"]:
        pl = wall_polyline(w); L = poly_len(pl)
        for side in ("left", "right"):
            found = []
            k = max(2, int(L // step))
            for i in range(k + 1):
                s = min(max(L * i / k, 20), L - 20)
                p, d = point_at(pl, s)
                n = side_normal(d, side)
                q = (p[0] + n[0] * (w["thickness"] / 2 + probe), p[1] + n[1] * (w["thickness"] / 2 + probe))
                for rid, poly in polys.items():
                    if point_in_poly(q, poly) and rid not in found:
                        found.append(rid)
            for rid in found:
                out.append({"id": f"S_{w['id']}_{'T' if side == 'left' else 'P'}_{rid}", "room": rid,
                            "kind": "wall-face", "wall": w["id"], "side": side, "material": None,
                            "finishLevel": None})
    P["surfaces"] = out


# ---------- overlay ----------

def overlay(P, img_path, out_path, scale=3):
    from PIL import Image, ImageDraw, ImageFont
    cal = P["project"].get("imageCalibration")
    if not cal:
        raise SystemExit("thiếu imageCalibration: không vẽ đè được")
    img = Image.open(img_path).convert("RGB")
    img = img.resize((img.width * scale, img.height * scale), Image.LANCZOS)
    base = Image.new("RGBA", img.size); dr = ImageDraw.Draw(base)
    ox, oy = cal["originPx"]["x"], cal["originPx"]["y"]

    def px(p):
        return ((ox + p[0] / cal["mmPerPxX"]) * scale, (oy + p[1] / cal["mmPerPxY"]) * scale)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 11 * scale // 2)
    except OSError:
        font = ImageFont.load_default()
    for r in P["rooms"]:
        pl = [px(p) for p in pts(r["polygon"])]
        dr.polygon(pl, outline=(0, 90, 255, 255), fill=(0, 90, 255, 28), width=2)
        cx = sum(p[0] for p in pl) / len(pl); cy = sum(p[1] for p in pl) / len(pl)
        dr.text((cx, cy), r["id"], fill=(0, 60, 200, 255), font=font, anchor="mm")
    for w in P["walls"]:
        pl = wall_polyline(w, 16)
        for i in range(len(pl) - 1):
            a, b = pl[i], pl[i + 1]
            d = ((b[0] - a[0]), (b[1] - a[1])); L = math.hypot(*d) or 1; d = (d[0] / L, d[1] / L)
            n = (-d[1] * w["thickness"] / 2, d[0] * w["thickness"] / 2)
            quad = [px((a[0] + n[0], a[1] + n[1])), px((b[0] + n[0], b[1] + n[1])),
                    px((b[0] - n[0], b[1] - n[1])), px((a[0] - n[0], a[1] - n[1]))]
            col = (0, 160, 255, 90) if w["kind"] == "glass" else (255, 0, 0, 80)
            dr.polygon(quad, fill=col, outline=(200, 0, 0, 200))
    walls = {w["id"]: w for w in P["walls"]}
    for o in P["openings"]:
        w = walls[o["wall"]]; pl = wall_polyline(w)
        a, d = point_at(pl, o["offset"]); b, _ = point_at(pl, o["offset"] + o["width"])
        col = (0, 170, 0, 255) if "door" in o["type"] or o["type"] == "opening" else (255, 140, 0, 255)
        dr.line([px(a), px(b)], fill=col, width=4)
        if o.get("swing"):
            hinge, free = (a, b) if o["swing"]["hinge"] == "start" else (b, a)
            n = side_normal(d, o["swing"]["side"])
            tip = (hinge[0] + n[0] * o["width"], hinge[1] + n[1] * o["width"])
            dr.line([px(hinge), px(tip)], fill=col, width=2)
            # quarter arc from free jamb to leaf tip
            steps = 12
            arc = []
            for k in range(steps + 1):
                t = k / steps * math.pi / 2
                u = ((free[0] - hinge[0]) / o["width"], (free[1] - hinge[1]) / o["width"])
                arc.append(px((hinge[0] + o["width"] * (u[0] * math.cos(t) + n[0] * math.sin(t)),
                               hinge[1] + o["width"] * (u[1] * math.cos(t) + n[1] * math.sin(t)))))
            dr.line(arc, fill=col, width=1)
    for f in P["fixtures"]:
        c = (f["position"]["x"], f["position"]["y"]); w2, d2 = f["size"]["w"] / 2, f["size"]["d"] / 2
        th = math.radians(f["rotation"]); cs, sn = math.cos(th), math.sin(th)
        corners = [(-w2, -d2), (w2, -d2), (w2, d2), (-w2, d2)]
        q = [px((c[0] + x * cs - y * sn, c[1] + x * sn + y * cs)) for x, y in corners]
        dr.polygon(q, outline=(150, 0, 200, 220), width=2)
    Image.alpha_composite(img.convert("RGBA"), base).convert("RGB").save(out_path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("project")
    ap.add_argument("--schema"); ap.add_argument("--root")
    ap.add_argument("--fix-areas", action="store_true"); ap.add_argument("--fill-surfaces", action="store_true")
    ap.add_argument("--overlay")
    ap.add_argument("--validator", help="đường dẫn tools/validate.py của repo dự án")
    a = ap.parse_args()
    P = json.load(open(a.project))
    changed = False
    if a.fix_areas: fix_areas(P); changed = True
    if a.fill_surfaces: fill_surfaces(P); changed = True
    if changed:
        with open(a.project, "w") as fh:
            json.dump(P, fh, ensure_ascii=False, indent=1); fh.write("\n")
    schema, note = resolve_schema(a.project, a.schema)
    fails, warns, oks = run_checks(P, schema)
    if note: warns.append(note)
    # validator của repo dự án: kết quả của nó quyết định kết luận chung. Thứ tự tìm: --validator, biến môi trường
    # FLOORPLAN_VALIDATOR, đi ngược thư mục từ chính skill, rồi từ project.json. Không thấy -> KHÔNG được kết luận "đạt".
    v = a.validator or os.environ.get("FLOORPLAN_VALIDATOR") or \
        find_up(HERE, os.path.join("tools", "validate.py")) or \
        find_up(os.path.dirname(os.path.abspath(a.project)), os.path.join("tools", "validate.py"))
    vwarn = 0; vfound = bool(v and os.path.exists(v))
    if vfound:
        import re, subprocess
        r = subprocess.run([sys.executable, v, os.path.abspath(a.project)], capture_output=True, text=True)
        out = r.stdout + r.stderr
        m = re.search(r"Cảnh báo \((\d+)\)", out); vwarn = int(m.group(1)) if m else 0
        wl = [l.strip()[2:] for l in out.split("Cảnh báo", 1)[1].splitlines()[1:] if l.strip().startswith("- ")][:vwarn] if m else []
        for w in wl:
            warns.append(f"validator: {w}")
        if r.returncode == 0:
            oks.append(f"validator {v}: ĐẠT, {vwarn} cảnh báo")
        else:
            lines = [l.strip() for l in out.splitlines() if l.strip().startswith("-") or "Error" in l]
            fails.append(f"validator {v}: KHÔNG ĐẠT" + ("".join("\n      " + l for l in lines[:15]) if lines else ""))
    for m_ in oks: print("ĐẠT  ", m_)
    for m_ in warns: print("LƯU Ý", m_)
    for m_ in fails: print("LỖI  ", m_)
    swarn = len([w for w in warns if not w.startswith("validator:")])
    if fails:
        print(f"KẾT LUẬN: KHÔNG ĐẠT ({len(fails)} lỗi)")
    elif not vfound:
        print("KẾT LUẬN: CHƯA KẾT LUẬN — không tìm thấy tools/validate.py (dùng --validator hoặc FLOORPLAN_VALIDATOR). "
              f"Phép kiểm của skill không lỗi, {swarn} lưu ý.")
    else:
        print(f"KẾT LUẬN: ĐẠT — validator {vwarn} cảnh báo; skill {swarn} lưu ý")
    if a.overlay:
        overlay(P, resolve_image(P, a.project, a.root), a.overlay); print("ảnh đè:", a.overlay)
    sys.exit(1 if fails else (0 if vfound else 2))


if __name__ == "__main__":
    main()
