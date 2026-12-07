# G03 · Báo cáo Thành viên B

## Phạm vi

Hoàng Quang Trường (2A202603347) phụ trách c1-r2 độc lập, c2, review QC và báo cáo. Gói G03 qua kiểm tra CRC, SHA-256 và hash của 20 tệp dữ liệu. Video c1 và c2 đều 640 × 480, CFR 30 fps, 480 frame. Preflight CVAT local 2.74.1 có 29 kiểm tra, 0 FAIL và 1 WARN phiên bản.

Theo ngoại lệ giảng viên được người dùng xác nhận, c1-r2 dùng OpenCV độc lập từ pixel. C2 dùng OpenCV và MediaPipe FaceLandmarker chạy local. OpenCV lấy đường bao mắt và môi. MediaPipe bổ sung điểm mắt ở anchor quay ngang của c2 và ước lượng điểm cho khuôn mặt được chỉ định trong LaPa.

## Kết quả kiểm tra nhãn

| Phần việc | Độ phủ của payload đã kiểm |
|---|---|
| c1-r2 state | 480 frame, 1 track tài xế |
| c1-r2 landmark | 3 ảnh, 3 box, 21 skeleton, 150 điểm |
| c2 state | 480 frame, 1 track tài xế, 11 frame outside |
| c2 landmark | 4 ảnh, 4 box, 28 skeleton, 200 điểm |

C1-r2 có sự kiện nhắm mắt ở frame 18–33. Đoạn 466–479 chạm cuối clip và được xếp pending. C2 có sự kiện nhìn điện thoại ở frame 99–128, với màn hình, tay cầm và hướng nhìn cùng xuất hiện. C2 mất mặt tài xế ở frame 53–63. Hai cụm mắt LaPa gồm 16 điểm được ước lượng dưới kính tối và đánh `occluded` với lý do `sunglasses`.

Baseline checker trên bản kiểm tra offline có một cờ `EVENT_DURATION` cho đoạn pending của c1-r2 và hai cờ `VISIBILITY_MIN` trên mắt LaPa. Geometry và Temporal đều có 0 cờ trên bản kiểm tra offline. Tọa độ từng điểm, độ chính xác và sai số ở ngưỡng 5 hoặc 20 px cần reference đã phân xử để đo.

## CVAT và bàn giao

Dry-run đã so khớp tên, mapping, kích thước và schema của bốn task CVAT. Tại lần kiểm tra đó, cả bốn task trống. Import, readback, ZIP BEFORE/AFTER/OVERLAP và niêm phong c1-r2 đang chờ quyền ghi `--apply`.

## Review và QC

Kết quả nhóm, 13 dòng review c1/c3 của A, agreement, adjudication và phiếu QC tổng hợp đang chờ bàn giao từ A. Kết quả checker offline chỉ phản ánh quy tắc đã chạy. Các cờ chưa được tính thành tỷ lệ lỗi xác nhận.

## Giới hạn

C1-r2 được gán độc lập bằng AI-assisted theo ngoại lệ. Bonus E thiếu baseline gán tay. Dữ liệu trao đổi chỉ dùng ZIP annotation-only đã lọc, sau khi xuất thực tế từ CVAT.
