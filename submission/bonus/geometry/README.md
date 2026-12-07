# Geometry checker

Chạy từ gốc repo.

```bash
python -m pytest -q submission/bonus/geometry
python -m submission.bonus.benchmark geometry
python -m dms_lab.student_extensions.run --module submission.bonus.geometry.checker --input work/after --out reports/x-geometry-after
```

Tọa độ được chuẩn hóa theo đường chéo box mặt. `X_EDGE_CROSS` tìm giao cắt thực sự giữa các cạnh có đầu mút visible và tách khỏi đường kéo dài của cạnh đối diện. `X_POINT_ORDER` xem thứ tự ID quanh trục khép kín nối hai khoé ở mắt và môi. `X_INNER_LIP` kiểm điểm môi trong nằm trong hoặc gần biên môi ngoài. Dung sai biên 1,2% đường chéo mặt. Điểm trùng, cạnh suy biến, cạnh thiếu điểm và đoạn thẳng trùng của mắt nhắm hay môi khép được xử lý riêng. Cụm môi ngoài thiếu điểm visible khiến containment được bỏ qua.

Tài liệu kỹ thuật đã đọc là [CGAL Polygon_2](https://doc.cgal.org/latest/Polygon/classCGAL_1_1Polygon__2.html). Tài liệu phân biệt orientation, bounded side và boundary, đồng thời nêu điều kiện polygon đơn giản. Checker dùng dấu tích có hướng cho giao cắt và quy tắc chẵn lẻ cho điểm nằm trong sau khi loại giao cắt thực sự.

13 ca tổng hợp bao gồm đổi ID, đảo hai cung, môi trong vượt biên, nhân ba kích cỡ, xoay và co một mắt, landmark che khuất, mắt nhắm và môi khép. Geometry có TP 4, FP 0, TN 7, FN 2, precision 1,000, recall 0,667, F1 0,800. Baseline landmark cùng bộ ca có TP 0, FP 0, TN 7, FN 6, F1 0,000. Xem thời gian trung bình của 100 lượt và từng ca trong [results.json](results.json).

Hai FN là lỗi nhỏ nằm trong vùng dung sai và lỗi ở điểm occluded. Cả hai phản ánh giới hạn của việc ưu tiên bằng chứng nhìn rõ. FP bằng 0 trên tập ca này. Pose và phối cảnh ngoài tập ca có thể làm nhãn order cần review dù hợp lệ. Hai fixture công khai không sinh cờ Geometry. G03 chưa có export đã xác nhận để đo.
