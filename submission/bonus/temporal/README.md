# Temporal checker

Chạy từ gốc repo.

```bash
python -m pytest -q submission/bonus/temporal
python -m submission.bonus.benchmark temporal
python -m dms_lab.student_extensions.run --module submission.bonus.temporal.checker --input work/after --out reports/x-temporal-after
```

`X_STATE_FLICKER` tìm đoạn 1–2 frame có hai frame ổn định ở mỗi phía. Cờ heuristic yêu cầu nhìn lại pixel. Nháy hai mắt cùng lúc và đoạn miệng ngắn nằm ngoài rule. Ba cờ event kiểm khoảng false ở giữa chuỗi bằng chứng liên tục, chênh mốc theo ngưỡng của lab, và event definite khi bằng chứng không quan sát được. `X_PTS_DRIFT` kiểm độ lệch thời gian so với frame đầu. Điểm xuất phát dùng PTS đầu vào, nên lệch đồng loạt cả clip chưa được phát hiện.

Tài liệu kỹ thuật đã đọc là [SciPy median filtering](https://docs.scipy.org/doc/scipy/reference/generated/scipy.signal.medfilt.html). Cách dùng ngữ cảnh cửa sổ cục bộ gợi ý kiểm trạng thái hạng mục bằng run ngắn kẹp giữa hai nhóm ổn định. Checker giữ nguyên các mốc đầu/cuối và khoảng thiếu quan sát.

15 ca fixture nhỏ đều có nhãn valid/invalid định trước. Mỗi ca dương tính khi checker phát sinh ít nhất một cờ, gồm cả mức review. Kết quả Temporal là TP 6, FP 1, TN 7, FN 1, precision 0,857, recall 0,857 và F1 0,857. Baseline state/event cùng bộ ca có TP 3, FP 2, TN 6, FN 4, F1 0,500. Xem thời gian trung bình của 100 lượt và từng ca trong [results.json](results.json).

FP là cú liếc nhanh có chuỗi nhãn giống lỗi flicker. FN là một cụm sai dài bốn frame vượt cửa sổ 1–2 frame. Hai cờ baseline cho partial ở hai mép clip là cờ review hợp lệ về mặt workflow, được tính FP khi mục tiêu thực nghiệm là tìm lỗi thật. Một ca stale outside mô phỏng dữ liệu CSV sau normalize bị sai, vì normalizer chuẩn thường xóa giá trị đó. Fixture lỗi công khai cho ba cờ Temporal: biên event ở 45–49 và hai đoạn phone_event definite khi gaze unknown. Fixture sạch có 0 cờ. G03 chưa có export đã xác nhận để đo.
