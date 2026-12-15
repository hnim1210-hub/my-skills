# floorplan-read: tài liệu kỹ thuật

## 1. Ngưỡng chính xác
| Loại | Ví dụ | Ngưỡng |
|---|---|---|
| (a) số ghi trên bản vẽ | 308 cm → 3080 mm | chép, quy đổi đúng 100% |
| (b) hình học ràng buộc bởi số ghi | mặt tường giữa hai số chuỗi | lệch ≤ 10 mm (`fit_faces` giữ số ghi gần như cứng) |
| (c) hình học chỉ đo ảnh | độ dày tường, mép cửa | lệch ≤ max(10 mm, 2 × mm/px) |

Số ghi lệch ảnh quá ngưỡng (c) → Q1: loại khỏi phép khớp, dựng theo ảnh, issue `conflict`.
Ảnh nhỏ (~20 mm/px) thì ±1 px ≈ ±20 mm mỗi mép: nói rõ trong báo cáo, khuyên gửi ảnh/PDF nét hơn nếu cần.

## 2. Đo trên ảnh (`measure.py`)
- **color**: tường tô màu. `--color R,G,B` hoặc tự chọn màu đậm phổ biến nhất. `--chroma` dùng độ chênh R−B (tường be;
  loại nét đen/xám trung tính). Độ phủ mép (0..1) cho phép đo dưới điểm ảnh: mép đầu = `i − cov[i−1]`, mép cuối = `j + cov[j]`.
- **dark**: tường tô đen/xám đặc (`--thr` độ sáng).
- **outline**: tường chỉ có hai nét viền, ruột trắng. Mặt tường = **tâm** mỗi nét viền; cặp nét cách nhau ≤ `--maxwall` px
  là một đoạn tường. Tường có gạch chéo (hatch) bên trong: dùng outline, bỏ qua nét chéo (ngắn, xiên).
- **gap** (Q7): đo ô chờ tường trên đường tim tường, khoảng `a b` phải bao cả hai đầu tường: từ giữa khe đi ra hai phía tới
  đoạn ≥ 3 px tô đều (thân tường, sáng hay đậm đều được); mép ô chờ = **tâm nét viền đầu tường** (nét đậm liền thân tường,
  số lẻ px), không có nét viền thì lấy biên thân tường. Nét cánh/khung tách rời thân tường bị bỏ qua. Không thấy tường hai
  phía → báo "không thấy", đổi hàng/cột hoặc nới khoảng. Đo ở 2 hàng/cột rồi lấy trung bình.
- **crop**: `measure.py IMG crop x0 y0 x1 y1 k out.png` cắt và phóng ×k để đọc số, vạch chặn (không cần scipy).
- **arc**: khớp bán kính đường tim một góc cong tiếp xúc đường tim tường đứng và ngang.
- Luôn soát mặt nạ phóng ×2 bằng mắt: chữ, ký hiệu, đồ đạc cùng màu tường phải được tránh khi chọn hàng/cột đo.

## 3. Mẫu file
`faces.json` (số giả, minh hoạ):
```json
{"sigmaPx": 0.5, "sigmaDim": 1.0,
 "x": {"origin": "xo", "faces": {"xo": 40.0, "xLi": 52.0, "xP1a": 200.0, "xD1a": 160.5, "xD1b": 192.0},
       "dims": [["xLi", "xP1a", 3000, "120+150+30"]]},
 "y": {"origin": "yo", "faces": {"yo": 30.0, "yTi": 42.0, "yHa": 182.0, "yHb": 190.0},
       "dims": [["yTi", "yHa", 2800, "280"]]}}
```
`plan.json` (rút gọn, số giả):
```json
{"project": {"name": "Căn hộ mẫu", "sourceImage": "inputs/mat-bang.png", "drawingUnit": "cm",
             "drawingUnitConfirmed": false, "ceilingHeight": null},
 "vars": {"xl": "mid(xo,xLi)", "yt": "mid(yo,yTi)", "xr": "mid(xRi,xRo)"},
 "walls": [{"id": "W01", "kind": "exterior", "start": ["xl","yt"], "end": ["xr","yt"], "thickness": "yTi-yo"},
           {"id": "W05", "kind": "interior", "h": ["yHa","yHb"], "x": ["xLi","xRi"]},
           {"id": "W09", "kind": "interior", "h": ["yTi","yBoxB"], "x": ["xBoxA","xRi"]}],
 "openings": [{"id": "D01", "wall": "W05", "type": "door", "at": ["xD1a","xD1b"], "swing": {"hinge":"end","side":"left"}},
              {"id": "S01", "wall": "W04", "type": "window", "at": ["yW1a","yW1b"]}],
 "rooms": [{"id": "R01", "name": "Phòng ngủ", "type": "bedroom",
            "polygon": [["xLi","yTi"],["xP1a","yTi"],["xP1a","yHa"],["xLi","yHa"]]}],
 "fixtures": [{"id": "F01", "room": "R01", "category": "joinery", "name": "Tủ áo (sâu 60)",
               "box": ["xLi","yTi","xLi+1800","yTi+600"], "sources": {"position":"computed","size":"drawing"}}],
 "issues": [{"kind": "guess", "target": "W09", "message": "…"}]}
```
- Biểu thức: tên mặt, biến `vars`, `mid(a,b)`, `pxX(px)`/`pxY(px)` (đổi toạ độ ảnh → mm cho chi tiết không có trong bảng
  mặt), `cos`, `sin`, `radians`. Cung trong đa giác: `{"arc": {"c": [x,y], "r": e, "a0": độ, "a1": độ, "step": 10}}`
  (góc đo theo màn hình: 0° = +X, 90° = +Y xuống dưới).
- Tường bao nối tại giao điểm đường tim; tường trong bắt đầu/kết thúc ở **mặt** tường nó chạm.
- Khối đặc (hộp kỹ thuật, cột, gen): một tường `h` hoặc `v` có hai "mặt" là hai mép ngoài của khối (Q2).

## 4. Trường hợp đặc biệt
| Gặp | Cách dựng |
|---|---|
| Vách kính tắm, vách kính mỏng **không có cửa** | dựng thành **đồ** (`fixtures`, `sanitary`/`joinery`), kích thước theo số ghi; không dựng tường để phòng không chồng chân vách. |
| Vách kính **có cửa**, lan can kính | tường `kind: "glass"`, dày theo ảnh/số ghi, `height` = số ghi hoặc `null` + issue (lan can thường 1100); cắt đa giác phòng theo mặt vách. |
| Lan can xây / tường lửng | tường thường, `height` = số ghi hoặc `null` + issue. |
| Cửa sổ lồi ra ngoài tường bao | cửa sổ dựng trên **tường chính** (ô chờ trên tường bao); phần lồi (khung, bệ) là **đồ** (`fixtures`); không dời gốc toạ độ (Q5); issue `guess`. |
| Cửa ở khe không có tường | dựng một đoạn tường lanh tô/ô chờ (`kind: "interior"`) bao quanh cửa, cửa gắn vào đoạn đó; issue `guess`. |
| Bề dày tường trong chỉ đo ảnh | đo theo ảnh; `build.py` làm tròn về 100/110/120/200/220 khi lệch ≤ 1 px (mặt khoá bởi số ghi không dời). |
| Lối đi hẹp (Q6b) | bề rộng thông thuỷ ≤ 1200 mm trên chiều dài ≥ 1500 mm → phòng `corridor` riêng; ghi các bề rộng đo được vào issue. |
| Gờ, ô văng, bồn cây, sân, rãnh ngoài nhà | không phải tường bao, không tính vào gốc (Q5). Bỏ qua, hoặc ghi issue nếu ảnh hưởng (ví dụ ban công có bồn cây). |
| Ban công, lô gia | phòng riêng `balcony` (Q6c), tường bao phía ngoài là lan can (xem trên). |
| Cầu thang | phòng riêng `stair` (Q6c). |
| Giếng thang máy, cột giữa phòng | khối tường đặc; phòng bao quanh chia đôi bằng đường ảo qua khối (Q6), issue `guess`. |
| Tường chỉ có viền | `measure.py --mode outline`, mặt = tâm nét viền. |
| Cửa đi 2 cánh / trượt | một opening, `type` `door` (2 cánh: bề rộng ô chờ tổng) / `sliding-door` (`swing: null`). |

## 5. Mẫu báo cáo `bao-cao.md`
```
# Báo cáo đọc mặt bằng <tên>
**Kết luận:** <đạt tự kiểm / còn N việc cần Thiếu chủ duyệt>.
## Tỷ lệ và sai số (gồm cả cửa)
## Phòng và diện tích (thông thuỷ)
## Số ước lượng / mặc định · Mâu thuẫn (số ghi ↔ số đo) · Dữ liệu thiếu
## Bằng chứng (ảnh đè, kết quả check.py)
## Câu hỏi xin Thiếu chủ duyệt
1. Đơn vị bản vẽ là <cm> — đúng không?
2. Các số ước lượng/mặc định sau — đồng ý hay sửa thành …?
3. Ảnh đè: tường, cửa, phòng có trùng bản vẽ gốc không?
4. <cách hiểu cần chọn>
```
