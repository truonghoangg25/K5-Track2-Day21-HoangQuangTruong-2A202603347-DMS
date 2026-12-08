# Phân xử bất đồng c1 (A = bản gốc, B = bản độc lập `-r2`)

Đo trước phân xử: `qc/agreement.json` (`compare --ref work/after --pred work/overlap --intersect`).
Đo sau phân xử: `agreement_after_adjudication.json`. Bản tham chiếu sau phân xử là bản A trong `exports/after/`.

## Trạng thái và event (480 frame)

Trước phân xử: eye_left, eye_right, eye, mouth, head trùng 100 % (kappa 1,0); event eyes_closed 18–33 trùng từng
frame (tIoU 1,0). Bất đồng chỉ ở gaze và các event phụ thuộc: 54/480 frame (11,25 %).

| Bất đồng | A | B | Quyết định |
|---|---|---|---|
| `eyes_closed_event` f188–193 (eye=unknown, hai mắt lệch) | false | unknown | **Theo B**: bằng chứng `eye` không quan sát được → event unknown. A đã sửa. |
| `gaze` khi nhắm mắt f18–33, f71–85 | road | unknown + ambiguous_target | **Theo B**: nhắm mắt thì không thấy hướng nhìn. A đã sửa gaze + review_reason. |
| `gaze` f238–240 (chớp mắt 3 frame) | road | unknown | Theo B về nguyên tắc; A sửa review_reason nhưng **gaze còn road trên keyframe 239** (chưa sửa, tính là lỗi còn lại). |
| `phone_event` f18–33, f71–85, f238–240 | false | unknown | Theo B về nguyên tắc (evidence gaze = unknown → event unknown); **A chưa sửa** (tính là lỗi còn lại). |
| `gaze` f188–193 (một mắt còn mở) | road | unknown | **Theo A**: một mắt mở vẫn thấy hướng nhìn. |
| `gaze` f466–479 (nhắm mắt, chạm cuối clip) | road | unknown | **Theo A**: nhóm giữ road, review_reason=partial_event. Không thống nhất hoàn toàn với quy ước "nhắm mắt → unknown"; ghi là hạn chế. |

Lỗi còn lại sau phân xử được tính vào `qc/qc_input_after.yaml` (34 frame state).

## Landmark (3 ảnh tổng hợp, 150 điểm)

Trước phân xử: 133/150 điểm trong dung sai ±5 px, 17 điểm lệch; trạng thái điểm trùng 150/150; NME 0,0101.

| Điểm | Lệch B so với A (trước) | Quyết định |
|---|---|---|
| p32, p34 (viền môi trên ở 2/6, 4/6) — 3 ảnh | 5–8 px theo trục x | **Theo B**: A đặt rộng hơn mức chia đều (vị trí kế thừa bản nháp MediaPipe). A đã sửa → hết lệch. |
| p11–p13 (sống mũi 1/3, 2/3, chóp) — 3 ảnh | B thấp hơn 5–9 px | A xem lại, dời chóp mũi xuống ~2 px; **giữ vị trí A** (A xác định chóp mũi cao hơn B ~7 px). |
| p23–p26 (mi trên, góc ngoài mắt phải) — ảnh f191 | 6–7 px | A xem lại, **giữ vị trí A**. |

Sau phân xử: 140/150 điểm trong dung sai, 10 điểm lệch đã được xem và giữ theo A; NME 0,0093.

Hạn chế: nhóm chỉ có 2 người nên người phân xử là chính annotator A (không có người thứ ba trung lập). Việc giữ
vị trí A ở mũi và mắt phải là quyết định của A sau khi xem lại, chưa có người thứ ba xác nhận.
