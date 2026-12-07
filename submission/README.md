# Day 21 · G03 · Checkpoint

Học viên 2A202603347 · `drv-g03`. Toolkit `dms_lab 1.1.0`, guideline `dms-lab-v1.1`. Máy đã kiểm CVAT Community 2.74.1, Docker Desktop, Ubuntu WSL 2, Python 3.12.16. Preflight offline có 0 FAIL. Phiên bản CVAT này ngoài nhánh 2.75 mà lab đã kiểm thử.

## Lệnh đã chạy

Chạy từ gốc repo trên WSL. FFmpeg và FFprobe của lượt kiểm này đặt trong môi trường lab.

```bash
source .venv/bin/activate
export PATH="$PWD/.venv/ffmpeg:$PATH"
python -m dms_lab prepare --manifest data/manifests/clips.csv --out data/prepared --seed 21
python -m dms_lab preflight --config config/lab.yaml --cvat off
python -m pytest -q
python -m dms_lab demo rehearse --mode offline
python -m pytest -q submission/bonus submission/tools
python -m submission.tools.prelabel_g03 --out work/g03-prelabels-review
python -m submission.tools.review_queue --proposals work/g03-prelabels-review/proposals.json --out work/g03-prelabels-review/review.html
python -m dms_lab qc --form-template qc/qc_form.csv
python -m dms_lab qc --input qc/qc_input_after.yaml --before qc/qc_input_before.yaml --out qc/qc_summary.json
```

## Các mốc cần nhãn thật

Preflight live đạt 0 FAIL và xác thực PASS. CVAT 2.74.1 đã tạo đủ 8 task G03. Bộ kiểm live xác nhận schema, 480 frame mỗi task video, 4 ảnh ở mỗi task landmark chính và 3 ảnh tổng hợp ở landmark c1-r2. Hàng đợi local đã có mapping cho 6 job chính. CVAT báo cả 8 task chưa có annotation tại lượt bàn giao.

- Môi trường dùng PAT hoặc thông tin tài khoản CVAT trong `.env` ở gốc repo. Dùng `http://localhost:8080`. Chạy `python -m dms_lab preflight --config config/lab.yaml --cvat on` và kiểm tra `0 FAIL`, `PASS CVAT auth`.
- Chạy `python -m submission.tools.cvat_verify --out work/cvat-g03-existing.json` để kiểm task hiện có. Sau đó chạy tuần tự `python -m dms_lab create-tasks --clips c1 --apply`, đổi c1 thành c2 rồi c3, sau đó chạy `python -m dms_lab create-tasks --clips c1 --replica 2 --apply`. Lượt thực tế đã dry-run trước khi chạy cả bốn lệnh. Bản r2 cần người gán độc lập giữ kín với người gán c1 đến khi hoàn tất.
- Sau khi tạo, dùng `python -m submission.tools.cvat_verify --complete --out work/cvat-g03-verified.json` để đối chiếu 8 task, schema, media và các manifest local. Báo cáo giữ ở máy. Truyền báo cáo xác minh vào `--tasks` khi dựng hàng đợi local. Bản đã tạo ở `work/g03-prelabels-v2/review-cvat-g03.html` mở các job và frame đã đối chiếu; mục LaPa có vị trí mặt cần gán, zoom và danh sách point ID. Giải thích cụm và visibility trong [STUDENT_LAB.md](../STUDENT_LAB.md#43-landmark-7-cụm-50-điểm-cùng-một-group).
- Sau khi lưu lượt đầu, `python -m dms_lab export --out exports/before-raw`. Gom 6 ZIP từ người sở hữu từng task nếu nhóm dùng nhiều máy. Kiểm và làm sạch bản sao rồi chạy normalize và check.

```bash
python -m submission.tools.qc_support sanitize exports/before-raw exports/before
python -m dms_lab normalize --input exports/before --out work/before
python -m submission.tools.qc_support coverage work/before
python -m dms_lab check --input work/before --out reports/before
python -m submission.tools.qc_support review-log reports/before/issues.csv qc/review_log.csv
python -m submission.tools.review_queue --issues qc/review_log.csv --out reports/before/review.html
```

- Xác minh flag trên đúng máy của người gán. Ghi quyết định và bằng chứng vào `qc/review_log.csv`. Sửa trên CVAT rồi export, sanitize, normalize và check vào các thư mục `after` mới. So cờ bằng `python -m submission.tools.qc_support diff reports/before reports/after qc/before-after.json`.
- Trợ lý sự kiện dùng `python -m submission.tools.event_boundaries --states work/after/states.csv --confirmed --out work/event_boundaries.csv` sau khi người gán xác nhận state. Người gán đối chiếu mốc và ghi vào CVAT khi xem lại.
- Xuất bản độc lập bằng `python -m dms_lab export --replica 2 --out exports/overlap-raw`. Dùng `python -m submission.tools.qc_support --replica 2 sanitize exports/overlap-raw exports/overlap`. Sau normalize vào `work/overlap`, chạy `python -m submission.tools.qc_support --replica 2 coverage work/overlap` và `python -m dms_lab compare --ref work/after --pred work/overlap --intersect --out qc/agreement.json`. Sinh hàng đợi phân xử bằng `python -m submission.tools.qc_support disagreements work/after work/overlap qc/disagreements.csv`.
- Khi gom bản nộp, chạy lại `sanitize --strip-live-ids` từ ZIP gốc từng lượt vào thư mục nộp mới. Chạy `normalize` và `check` từ các ZIP đã bỏ ID, dùng cả hai manifest gốc trong `submission/manifest`. Rà lại log review và báo cáo để bỏ ID task, ID job và liên kết CVAT nội bộ trước khi đưa vào Git. Giữ URL và bản export nguyên gốc để đối chiếu tại máy.
- Điền phiếu, mẫu số đã kiểm tra theo từng tầng và kết quả phân xử thật trước khi cập nhật quyết định QC. Gom các tệp theo [SUBMISSION.md](../SUBMISSION.md). Tên fork cá nhân hiện khác quy ước repo nhóm.

## Phân công chờ thành viên xác nhận

| Phần việc | Thành viên | Đóng góp đã xác nhận |
|---|---|---|
| c1 chính | | |
| c2 chính | | |
| c3 chính | | |
| c1 độc lập | | |
| Review, phân xử, QC và gom bài | | |

Xem [báo cáo checkpoint](report.md) và kết quả bonus trong [Temporal](bonus/temporal/README.md), [Geometry](bonus/geometry/README.md).
