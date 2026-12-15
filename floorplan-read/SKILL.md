---
name: floorplan-read
description: Đọc một ảnh mặt bằng 2D bất kỳ (PNG/JPG) ra project.json đúng lược đồ project.schema.json (tường theo đường tim, cửa, phòng thông thuỷ, nội thất cố định, nguồn gốc từng số, danh sách vấn đề), kèm báo cáo tiếng Việt và ảnh đè để người dùng duyệt. Dùng khi người dùng đưa ảnh mặt bằng và cần hình học đúng tỷ lệ cho 3D, phối cảnh hoặc khái toán.
---

# floorplan-read: đọc ảnh mặt bằng → `project.json`

Ví dụ đời thường: như thợ đo nhà cầm bản vẽ cũ. Số ghi trên bản vẽ giúp đo chính xác; nhưng nếu một con số
**cãi** với hình vẽ quá xa thì tin cái nhìn thấy (hình vẽ), ghi lại chỗ cãi nhau để chủ nhà xác nhận.
Chỗ nào phải đoán thì ghi rõ là đoán.

## Quy ước bắt buộc
- **Q1. Số ghi mâu thuẫn hình vẽ → dựng theo hình vẽ.** "Mâu thuẫn" = số ghi lệch khoảng đo trên ảnh quá
  ngưỡng max(10 mm, 2 × mm/px). Khi đó: **không** đưa số đó vào phép khớp (`fit_faces.py` tự loại, ghi vào
  `excludedDims`), phần hình học liên quan lấy theo ảnh với nguồn `estimated`, và tạo issue `conflict` nêu **cả số ghi
  lẫn số đo** (`build.py` tự sinh). Số ghi lệch trong ngưỡng thì vẫn dùng để khớp (chính xác hơn ±1 px của ảnh).
- **Q2. Không gian khách, bếp, ăn liên thông là một phòng.** Hộp kỹ thuật, gen, ô đặt máy giặt, hộp ống **không là
  phòng**: dựng thành tường đặc/khối (một bức tường dày phủ trọn ô đó, `kind: "interior"`), ghi issue `guess`.
- **Q3. Mặc định khi bản vẽ không ghi:** cửa đi, cửa trượt và lối mở không cánh cao **2200** (cửa sổ **không** áp
  2200), bậu cửa đi 0; trần **2700**; cửa sổ:
  `sillHeight` và `height` = `null` (chờ nhập). Mọi giá trị mặc định mang nguồn `"default"` và có issue. Giá trị `null`
  chỉ được mang nguồn `"default"`.
- **Q4. Ảnh chỉ để tham khảo, không có kích thước tổng:** độ dày tường bao lấy theo ảnh, nguồn `estimated`, có issue.
- **Q5. Gốc toạ độ = góc trên-trái của mép ngoài tường bao.** Gờ, bồn cây, sân, hàng rào, lan can, ô văng nằm ngoài
  tường bao **không** tính vào gốc. Cửa sổ lồi ra ngoài tường bao: cửa sổ dựng trên **tường chính**, phần lồi là đồ
  (`fixtures`), không dời gốc. Trục X sang phải, Y xuống dưới, mm, tường theo đường tim.
- **Q6. Tách không gian mở thành phòng riêng chỉ khi có một trong ba dấu hiệu:** (a) có tường hoặc cửa ngăn;
  (b) lối thắt hẹp ≤ 1,2 m (hành lang); (c) khác hẳn công năng hoặc vật liệu (cầu thang, ban công). Khách–bếp–ăn vẫn là
  một phòng (Q2). **Cách kiểm (b):** đo bề rộng thông thuỷ của lối đi (giữa hai mặt tường/tủ cố định đối diện);
  lối có bề rộng **≤ 1200 mm trên chiều dài ≥ 1500 mm** là hành lang → tách phòng `corridor` bằng đường ảo ở hai đầu lối
  thắt. Luôn ghi vào issue các bề rộng đã đo (kể cả khi không tách). Có vật đứng độc lập giữa phòng (giếng thang máy,
  cột): lược đồ chưa hỗ trợ phòng có lỗ, nên **chia đa giác bằng đường ảo đi qua vật đó** (hai nửa ghép lại), vật đó
  dựng thành khối tường, ghi issue `guess`.
- **Q7. Bề rộng cửa đi, cửa sổ, lối mở đo theo ô chờ tường:** khoảng hở giữa hai đầu **thân tường**, không đo thông
  thuỷ giữa nét chặn/khung. `offset` tính tới đầu tường (mép ô chờ).
- Mỗi trường kích thước có khoá trong `sources`: `drawing` (chép số ghi), `computed` (tính từ số ghi / mặt đã khớp),
  `estimated` (đo ảnh), `default` (mặc định). Không "học thuộc" một bản vẽ: mọi số lấy từ ảnh đang đọc.

## Công cụ (thư mục `scripts/`)
Cần Python 3 + `numpy`, `pillow`, `jsonschema` (không cần scipy). Thiếu thì cài: `pip install numpy pillow jsonschema`
(`shapely` chỉ cần nếu repo dự án có `tools/validate.py` dùng nó).
| Script | Việc |
|---|---|
| `measure.py` | Cắt/phóng ảnh (`crop`), mặt nạ tường, đo mặt tường dưới điểm ảnh theo hàng/cột, đo ô chờ cửa (`gap`, Q7), khớp bán kính góc cong. 3 chế độ: `color` (tường tô màu), `dark` (tô đen/xám), `outline` (chỉ hai nét viền). |
| `fit_faces.py` | Khớp vị trí mm của các mặt tường từ số đo ảnh + chuỗi số ghi (tỷ lệ theo tổng chiều dài, số dài nặng ký hơn số ngắn); tự loại số mâu thuẫn (Q1); báo chuỗi khép vòng không khớp. |
| `build.py` | Dựng `project.json` từ `plan.json` (mô tả mặt bằng bằng tên mặt tường) + `fit.json`; tự điền nguồn, mặc định Q3, nguồn `estimated` cho hình học dính số bị loại (Q1), làm tròn bề dày tường trong, issues mâu thuẫn. |
| `check.py` | Kiểm schema + toàn vẹn + nguồn + phòng chồng chân tường + đầu tường hở; gọi `tools/validate.py` của repo dự án nếu có; tính lại diện tích; sinh mặt hoàn thiện; vẽ ảnh đè. |

Skill tự chứa: kèm bản sao lược đồ ở `schema/project.schema.json` (dùng khi không tìm thấy lược đồ của repo dự án).
Chi tiết, mẫu file và mẹo: `reference.md`. Đường dẫn script trong tài liệu này tính từ thư mục skill
(ví dụ `scripts/check.py`); chạy từ chỗ khác thì thay bằng đường dẫn tới thư mục skill.

## Quy trình

### Bước 1. Xem tổng thể, nhận đơn vị → HỎI XÁC NHẬN
1. Mở ảnh (Read), ghi kích thước px. Phóng to từng vùng: `measure.py IMG crop x0 y0 x1 y1 6 out.png`, rồi Read.
2. Đoán đơn vị: `110, 181, 308` cho phòng ở → **cm**; `1100, 3080` → **mm**; có chữ "mm/cm" thì theo chữ.
   Kiểm chéo: (số ghi) ÷ (khoảng px) phải ra cùng một tỷ lệ ở nhiều chỗ.
3. **Hỏi người dùng xác nhận đơn vị** (AskUserQuestion). `drawingUnitConfirmed` để `false` cho tới khi chính người dùng
   trả lời câu hỏi đó; báo cáo chỉ **đề xuất** đơn vị.
4. **Hỏi chiều cao trần.** Chưa có thì để `ceilingHeight: null` trong `plan.json` (→ 2700, default, issue).

### Bước 2. Đo mặt tường trên ảnh (`measure.py`)
1. Chọn chế độ theo cách vẽ tường; xem mặt nạ (`measure.py IMG mask out.png --mode …`) để chắc chỉ còn tường.
   Tường màu be/ấm: thêm `--chroma` (độ chênh R−B loại nét đen/xám của đồ đạc, gạch).
2. Đo mặt tường (`runs r<hàng> c<cột>`) ở chỗ không có chữ/đồ đè; đặt tên từng mặt (`xLi` = mặt trong tường trái…).
3. **Cửa đi, cửa sổ, lối mở (Q7):** bề rộng = **ô chờ tường**, khoảng hở giữa hai đầu thân tường; nét chặn/khung cửa và
   nét cánh nằm trong ô chờ, không tính là tường: `measure.py IMG gap c<cột> a b` trên đường tim tường (đo ở 2 hàng/cột,
   tránh hàng có kính/khung chạy ngang). Cửa nằm ở khe **không có tường** (giữa hai khối, đầu tủ): vẫn dựng một đoạn
   tường lanh tô/ô chờ bao quanh cửa để cửa có tường chứa, ghi issue `guess`.
4. Tường cong: đo tâm đoạn tường ở nhiều hàng/cột qua đoạn cong, `measure.py arc … --corner … --quadrant …`.
5. Ô đặc có lõi rỗng (hộp kỹ thuật, cột) → ghi mép ngoài để dựng khối đặc (Q2).
   Bề dày tường trong chỉ đo ảnh: `build.py` tự làm tròn về 100, 110, 120, 200, 220 khi lệch ≤ 1 px (mặt bị khoá bởi số
   ghi thì không dời).
   **Vách kính** (vách tắm, vách kính mỏng) **không có cửa trên vách** → dựng thành **đồ** (`fixtures`, `sanitary` hoặc
   `joinery`), không dựng tường, để phòng không chồng lên chân vách. Vách kính có cửa → tường `glass` và cắt đa giác phòng
   theo mặt vách.
6. Trường hợp đặc biệt (lan can kính, cửa sổ lồi, gờ/bồn cây ngoài nhà, tường viền): xem `reference.md` §4.

### Bước 3. Chuỗi kích thước và khớp hai trục (`fit_faces.py`)
1. Chép mọi chuỗi số. Với mỗi số, xác định **vạch chặn đầu và cuối** nằm ở mặt nào (phóng to). Vạch chặn **giữa** một
   chuỗi có thể không nằm trên mặt tường nào: khi đó chỉ dùng **tổng chuỗi** giữa hai vạch chặn nằm trên mặt tường
   (ví dụ 51|106 mà vạch giữa rơi vào giữa khối hộp → dùng 1570). Không chắc → không dùng, liệt kê trong issues.
   Chuỗi có vạch chặn **không rơi vào mặt tường nào** (kể cả hai đầu) → **không đưa vào phép khớp**, ghi issue `conflict`
   nêu số ghi và vị trí vạch. Tổng chuỗi kích thước đồ đạc mà khớp đúng một khoảng giữa hai mặt tường thì dùng được.
2. Ghi `faces.json` (mặt tường px + mép cửa + `dims [từ, đến, mm, nhãn]`, gốc = góc ngoài trên-trái, Q5). Có kích thước
   bao thì thêm vào `dims` để kiểm "tổng chuỗi = kích thước bao".
3. `python3 scripts/fit_faces.py faces.json > fit.json`. Đọc: `mmPerPx` hai trục, `excludedDims` (Q1: số bị loại, kèm số
   đo), `dimConflicts` (chuỗi khép vòng không khớp, ví dụ 65+112+60 ≠ bề rộng phòng → issue `conflict` tự sinh), `pixelResidualMax`.

### Bước 4. Mô tả mặt bằng (`plan.json`) và dựng (`build.py`)
Viết `plan.json` (mẫu: `reference.md` §3): tường (ngang/đứng theo cặp mặt, hoặc tổng quát/cong), cửa (`at` = hai đầu ô chờ tường),
phòng (đa giác thông thuỷ theo tên mặt, chiều kim đồng hồ, có thể chèn cung), nội thất (`box` theo số ghi), issues đoán.
- Cửa: `swing.hinge` = bản lề phía `start`/`end`; `swing.side` = cánh mở sang trái/phải khi **nhìn trên bản vẽ, đi từ
  start → end** (Y hướng xuống: bên trái hướng +X là phía trên).
- Phòng: tên tiếng Việt, `type` theo enum; tách/gộp theo Q2, Q6; không tự vạch ranh ảo ngoài trường hợp Q6.
- Nội thất: `joinery` (đồ gỗ may đo: dùng số ghi), `loose`, `sanitary`, `appliance`.
- Đồ nằm ngoài mọi phòng (ví dụ hộp cửa sổ lồi ngoài tường bao): gán vào **phòng gần nhất** (phòng có cạnh gần tâm đồ
  nhất) và ghi issue `guess`.
`python3 scripts/build.py plan.json fit.json project.json`

### Bước 5. Tự kiểm trước khi giao
`python3 scripts/check.py project.json --fix-areas --fill-surfaces --overlay overlay.png`
- `check.py` tự tìm và chạy `tools/validate.py` của repo dự án (đi ngược lên từ `project.json`); validator báo lỗi thì
  kết quả chung là **LỖI** và báo cáo **không được** ghi "đạt". Sửa rồi chạy lại tới khi đạt.
  Thứ tự tìm validator: `--validator`, biến môi trường `FLOORPLAN_VALIDATOR`, đi ngược thư mục từ chính skill, rồi từ
  `project.json`. Không tìm thấy → dòng cuối là "CHƯA KẾT LUẬN" (mã thoát 2): báo cáo không được ghi "đạt".
  Báo cáo ghi **đúng số cảnh báo** theo dòng "KẾT LUẬN" (validator và skill tách riêng).
- Phải **ĐẠT**: schema; id duy nhất, tham chiếu đúng; mọi trường kích thước có nguồn, `null` chỉ mang `default`; phòng
  kín, không tự cắt, không chồng lấn nhau và không chồng lên chân tường (> 0,01 m²); cửa nằm trong tường, không chồng
  nhau; diện tích tính từ đa giác. "Đầu tường hở" là cảnh báo: đúng bản vẽ (mảng tường cụt) thì ghi issue, sai thì sửa.
- **Soát ảnh đè bằng mắt** (Read): tường đỏ trùng mảng tường gốc, khung phòng xanh khớp mặt tường, cung cửa xanh lá
  trùng cung cửa gốc (sai thì sửa `hinge/side`), khung đồ tím trùng đồ, mép cửa trùng đầu tường.

### Bước 6. Báo cáo tiếng Việt và xin duyệt (`bao-cao.md`, mẫu `reference.md` §5)
1. Kết luận trước. Đơn vị, tỷ lệ mm/px hai trục.
2. **Sai số**: tính cho cả mặt tường **và cửa** (bề rộng, vị trí). Mặt có số ghi: độ lệch số ghi ↔ ảnh lớn nhất (`fit.json`).
   Phần chỉ đo ảnh (cửa, độ dày tường…): ±1 px mỗi mép (ghi rõ mm), bề rộng = hai mép.
3. Bảng phòng + diện tích; số ước lượng; mâu thuẫn (số ghi và số đo); dữ liệu thiếu (trần, cao cửa, bậu, dầm, cột, cốt sàn).
4. Ảnh đè làm bằng chứng.
5. **Câu hỏi duyệt rõ ràng**, đánh số, trả lời được bằng "đồng ý / sửa thành…": (1) xác nhận đơn vị; (2) xác nhận từng
   nhóm số ước lượng/mặc định; (3) xác nhận ảnh đè khớp bản vẽ; (4) các cách hiểu cần chọn.
   Duyệt xong: `approval.status: "approved"`, `approvedAt`, `approvedBy`, `confirmed: true`, `issues[].resolved: true`.
   Sửa hình học sau khi duyệt → tăng `approval.version`, về `draft`, xin duyệt lại.

## Đầu ra
`data/<du-an>/`: `project.json`, `bao-cao.md`, `overlay.png`, cùng `faces.json`, `fit.json`, `plan.json` để truy vết và chạy lại.
