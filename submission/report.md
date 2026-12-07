# G03 · Báo cáo Thành viên B

## Phạm vi và phân công

Hoàng Quang Trường (2A202603347), Thành viên 2 / B. Phần việc gồm c1-r2 thủ công độc lập trước, c2 MediaPipe-assisted sau, review QC và viết báo cáo. Thành viên A tổng hợp bài, đo đồng thuận và quyết định QC chính thức.

Gói G03 qua CRC/SHA-256 và preflight CVAT xác thực thành công, 0 lỗi và 1 cảnh báo phiên bản 2.74.1 trên máy B. Mỗi clip có 480 frame, 640 × 480, CFR 30 fps. Bốn task thuộc B đã được xác minh. c1-r2 có 3 ảnh tổng hợp và 150 điểm dự kiến. c2 có 3 ảnh tổng hợp, 1 ảnh LaPa và 200 điểm dự kiến. Ảnh LaPa do học viên tự gán.

## Thời gian và độ phủ

| Lượt | Phạm vi dự kiến | Kết quả và thời gian |
|---|---|---|
| c1-r2 thủ công | 480 frame, 3 ảnh, 150 điểm | Timer và job sẵn sàng. Chờ học viên lưu nhãn và nhật ký state/landmark. |
| c2 MediaPipe-assisted | 480 frame, 4 ảnh, 200 điểm | Chờ khóa c1-r2. Sẽ ghi riêng thời gian chạy gợi ý, review, sửa và tổng thực tế. |

Độ khó và modality giữa hai clip khác nhau. Số đo hai lượt mô tả khối lượng thực tế và cần đọc cùng bối cảnh này.

## Review và QC

Chờ hai ZIP c2 BEFORE, kiểm toàn bộ cờ c2, kiểm lại 13 dòng c1/c3 có bằng chứng, sửa c2 và xuất hai ZIP AFTER mới. Chờ khóa hai ZIP c1-r2 để Thành viên A chạy compare, sau đó hai người đối chiếu guideline và pixel để phân xử. Phiếu QC chờ review có bằng chứng. Quyết định chính thức do Thành viên A tổng hợp.

## Hạn chế

Hai annotator đồng thời là người phân xử. Chỉ số đồng thuận cần bản c1-r2 độc lập đã khóa và artifact từ Thành viên A. Chưa có mẫu xác nhận để báo cáo sai số, thời gian hay hiệu quả của MediaPipe.
