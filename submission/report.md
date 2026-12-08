# G03 · Báo cáo Thành viên B

## Phạm vi

Hoàng Quang Trường (2A202603347) phụ trách c1-r2 độc lập, c2, review QC và báo cáo. Gói G03 qua kiểm tra CRC, SHA-256 và hash của 20 tệp dữ liệu. Video c1 và c2 đều 640 × 480, CFR 30 fps, 480 frame. C2 là video mô phỏng thang xám. Preflight CVAT local 2.74.1 có 29 kiểm tra, 0 FAIL và 1 WARN phiên bản.

Theo ngoại lệ giảng viên được người dùng xác nhận, c1-r2 dùng OpenCV độc lập từ pixel. C2 dùng OpenCV và MediaPipe FaceLandmarker chạy local. FaceLandmarker được dùng để bổ sung điểm mắt ở anchor quay ngang trong bản đầu và ước lượng landmark cho mặt đã chỉ định trong ảnh LaPa. Bản c1-r2 đã niêm phong hai ZIP với SHA-256 trước khi kiểm tra nhãn c1 của A trên server.

## Nhãn đã lưu và kiểm tra lại

| Phần việc | Độ phủ từ ZIP CVAT chuẩn hóa | Ca cần chú ý |
|---|---|---|
| c1-r2 state | 480 frame, 1 track tài xế | Nhắm mắt 18–33 đủ 16 frame. Đoạn 466–479 chạm cuối clip và có trạng thái pending. |
| c1-r2 landmark | 3 ảnh tổng hợp, 3 box, 21 skeleton, 150 điểm | Đủ 50 ID theo thứ tự khóa học trên mỗi ảnh. |
| c2 state | 480 frame, 1 track tài xế, 11 frame outside | Frame 53–63 mất mặt. Nhìn điện thoại 99–128 đủ 30 frame, có màn hình, tay cầm và hướng nhìn. |
| c2 landmark | 4 ảnh, 4 box, 28 skeleton, 200 điểm | Hai mắt LaPa có 16 điểm ước lượng dưới kính tối, đánh `occluded` với lý do `sunglasses`. |

Đã nhập và đọc lại 4/4 task. BEFORE, AFTER và OVERLAP có 2 ZIP annotation-only mỗi lượt. Checker đọc đúng toàn bộ frame và ID dự kiến.

## Rà soát c2 trước và sau

Đường bao mí ở hai đoạn quay ngang 253–280 và 305–321 cho độ mở 23 px, khớp mốc mở thực đo 23 px. Đã sửa `eye_left`, `eye_right` và `eye` thành `open` ở 45 frame và cập nhật `eyes_closed_event=false`. Gaze ở các đoạn đó vẫn `unknown` vì thiếu căn cứ về đích nhìn. Ở anchor 261, đã hiệu chỉnh 16 điểm mắt theo contour từ pixel. Độ chênh lớn nhất giữa điểm cũ và contour đo là 6,01 px theo khoảng cách Euclid.

| Kiểm tra | BEFORE | AFTER |
|---|---:|---:|
| Frame / ảnh / điểm | 480 / 4 / 200 | 480 / 4 / 200 |
| Cờ blocker / error | 0 / 0 | 0 / 0 |
| Cờ review từ checker cơ bản | 2 | 2 |
| Event phone đã xác nhận | 1 | 1 |

Hai cờ `VISIBILITY_MIN` được rà soát, giữ lại vì kính che cả hai mắt. Cả hai phản ánh ngưỡng đếm điểm visible và không được tính thành lỗi nhãn xác nhận. Có 0 cờ checker được giải quyết, 0 cờ mới và 2 cờ còn lại. Review ảnh và video phát hiện ba vấn đề bổ sung, gồm hai đoạn state và một anchor, đã sửa và kiểm tra trên bản xuất AFTER. Geometry và Temporal trên AFTER đều có 0 cờ. Sai số vị trí landmark vẫn cần reference đã phân xử.

## Review nhóm, QC và hạn chế

Đã ghi hai quyết định cho cờ c2 và ba sửa đổi có bằng chứng trong review log. Phiếu QC cập nhật 18 mục c2 và c2r, để mở bốn mục cần xác minh thêm. Hồ sơ 13 dòng review của A, agreement c1, adjudication và quyết định QC nhóm là **PENDING**. Kết quả kiểm tra độ phủ và cờ checker chưa cho phép tính độ chính xác hay tỷ lệ lỗi của toàn nhóm.

Thời gian chạy công cụ tạo payload và preview local là 3.052 giây trong lần ghi bằng chứng. Không có baseline gán tay để làm thí nghiệm Bonus E. Hai annotator cần cùng đối chiếu bất đồng c1 khi có bản của A.

## Kết quả nhóm (cập nhật sau khi gộp hồ sơ A và B)

Phần trên là báo cáo của B viết trước khi có hồ sơ của A; các mục "PENDING" được trả lời ở đây.

### Kiểm tra tự động trước / sau (6 ZIP gộp, 3 clip, 12 ảnh)

| | BEFORE | AFTER |
|---|---:|---:|
| Frame / ảnh / điểm | 1440 / 12 / 600 | 1440 / 12 / 600 |
| Blocker / error / review | 0 / 4 / 11 | 0 / 0 / 5 |
| Event (confirmed + pending) | 9 | 5 |

15 flag lượt 1 đều có quyết định trong `qc/review_log.csv`: 12 `fixed`, 3 `false_positive`. 4 error là event true
nhưng ngắn hơn ngưỡng (c1 yawn 29 frame, eyes_closed 15 và 3 frame; c3 eyes_closed 15 frame), đã đặt false.
5 flag còn lại ở AFTER: 2 event chạm cuối clip (pending, `partial_event`), 3 `VISIBILITY_MIN` false positive.

### Đồng thuận c1 và phân xử

`qc/agreement.json` (trước phân xử): eye_left, eye_right, eye, mouth, head trùng 100 % (kappa 1,0); event
eyes_closed 18–33 trùng từng frame; landmark 133/150 điểm trong ±5 px, NME 0,0101. Bất đồng ở gaze khi nhắm mắt và
các event phụ thuộc (54/480 frame) và 17 điểm landmark. Quyết định từng mục trong `qc/adjudication_c1.md`;
sau phân xử 140/150 điểm trong dung sai (`qc/agreement_after_adjudication.json`). Lệch có hệ thống ở môi trên và
chóp mũi cho thấy A đã giữ vị trí kế thừa từ bản nháp MediaPipe (hiệu ứng neo), một hạn chế của Bonus E.

### Quyết định QC (mẫu số riêng từng tầng)

| Tầng | BEFORE | AFTER |
|---|---:|---:|
| Frame state (n = 1440) | 183 lỗi · 12,7 % | 149 lỗi · 10,3 % |
| Điểm landmark (n = 600) | 0 % | 0 % |
| Event (n = 9 / 5) | 4 lỗi · 44 % | 0 % |
| **Quyết định** | **Rework (batch)** | **Rework (batch)** |

AFTER vẫn Rework vì 149 frame state sai đã xác nhận nhưng không sửa trước hạn nộp: event để `false` khi bằng chứng
không quan sát được (guideline §4.2 yêu cầu `unknown`) ở c3 (mắt bị che / lệch 174–192, 228–254; miệng bị che
296–329, 360–394; gaze 228–254) và c1 (phone_event khi gaze unknown 18–33, 71–85; gaze ở 238–240). Checker cơ bản
không bắt trường hợp event `false` dưới bằng chứng không quan sát được, nên lỗi này chỉ lộ ra khi đối chiếu bản độc
lập và rà theo guideline. Sửa các đoạn trên đưa tầng state về 0 % và đủ điều kiện Release.

### Hạn chế

* Nhóm 2 người: người phân xử c1 là chính annotator A, không có người thứ ba trung lập.
* Bản nháp MediaPipe (A) không biết che khuất và gắn giá trị event trên mọi keyframe box (10 frame/lần); cả hai gây
  lỗi lượt 1 (event không đổi theo state đã sửa) và lỗi còn lại ở AFTER.
* Không có baseline thời gian gán tay nên Bonus E không có số đo thời gian; c3 và ảnh LaPa không có bản độc lập nên vị
  trí landmark và biên event ở đó chỉ được một người review.
