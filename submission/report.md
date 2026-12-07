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
