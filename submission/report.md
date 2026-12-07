# G03 · Báo cáo checkpoint

## Phạm vi

Gói đề qua CRC và đối chiếu SHA-256. Ba clip dài 16 giây, 640 × 480, CFR 30 fps, 480 frame/clip. PTS đọc bằng FFprobe từ 0 đến 15.966,667 ms, khớp frame map đến sai số làm tròn dưới 0,001 ms. Có 9 anchor tổng hợp và 3 ảnh LaPa dùng trong phạm vi giảng dạy phi thương mại. G03-c2 dùng `simulated_gray`. Hai nhóm ảnh dùng cùng sơ đồ 50 ID, ảnh LaPa do học viên trực tiếp gán.

## Các ca đã xem trên ảnh tổng hợp

- c1 frame 191 có hai mắt thể hiện khác nhau. Cần xác nhận từng mắt theo phía ảnh rồi dùng `unknown + asymmetric` khi một mắt nhắm và mắt còn lại mở hoặc hé.
- c2 frame 120 có vật giống điện thoại phía trái ảnh. Cần xem lân cận và xác định đích nhìn từ pixel trước khi gán `gaze=phone`.
- c3 frame 178 có che quanh mắt trái ảnh, frame 233 có kính tối và frame 319 có che vùng miệng. Từng cụm cần xác định còn đủ bằng chứng để ước lượng hay phải đặt `outside`.

Công cụ OpenCV đọc 1.440 frame và đề xuất box trên 1.429 frame. Nó đưa ra 350 gợi ý tọa độ trên 450 vị trí của 9 ảnh tổng hợp. 11 frame không có box và các trạng thái mơ hồ cần xem lại. Toàn bộ là `PRELABEL_NOT_REVIEWED`. Số gợi ý chỉ đo phạm vi thao tác hỗ trợ.

## Before, After, đồng thuận và QC

| Hạng mục | Kết quả hiện có |
|---|---|
| Before và After G03 | Chờ state, landmark và export đã xác nhận từ từng thành viên |
| Đồng thuận và phân xử | Chờ bản c1-r2 độc lập và người review |
| Mẫu QC state / landmark / event đã review | 0 / 0 / 0, tỷ lệ cả ba tầng chưa xác định |
| Quyết định Before và After | **Hold** do thiếu reference đã phân xử và mẫu đã kiểm |
| Đối chứng công cụ | Fixture sạch 0 cờ, fixture lỗi đúng 8 cờ; rehearsal offline PASS |

## Bonus

Temporal đạt F1 0,857 trên 15 ca tổng hợp có nhãn theo ca. Geometry đạt F1 0,800 trên 13 ca được dựng riêng. Cả hai module chạy trực tiếp bằng runner của Lab 21. Sai số và thời gian được ghi trong thư mục bonus. Chưa đánh giá trên export G03 có nhãn thật.

## Bàn giao

CVAT Community 2.74.1 đã xác thực và tạo đủ tám task G03. Xác minh trực tiếp bốn task video có tổng 1.920 frame và bốn task landmark có tổng 15 ảnh, gồm bản c1-r2. Hàng đợi local có link đến sáu job chính. Cả tám task còn trống tại thời điểm bàn giao. Cần 6 ZIP Before, 6 ZIP After và 2 ZIP overlap thật, vé review có bằng chứng và phiếu QC đủ người xác nhận để hoàn tất bài nhóm.
