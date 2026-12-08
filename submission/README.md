# Day 21 · DMS — bài nộp nhóm g03

Nhóm 2 người, gói đề `day21-g03` (clip `g03-c1`, `g03-c2`, `g03-c3` + ảnh LaPa `g03-c1r`, `g03-c2r`, `g03-c3r`).
Báo cáo ca khó, số liệu trước/sau, phân xử và hạn chế: [report.md](report.md).

## Phiên bản

| Thành phần | Phiên bản |
|---|---|
| CVAT | Community 2.81.0 (toolkit đã kiểm trên 2.75; `preflight` báo WARN phiên bản, export/import PASS) |
| Toolkit | `dms_lab` 1.1.0 |
| Guideline | `dms-lab-v1.1` (schema `bai3-v1+lab-v1.1`) |
| Python | 3.12.9 |
| Bonus E (gợi ý nhãn, chạy local) | MediaPipe 1.3.0 FaceLandmarker float16 v1, OpenCV 5.1.0 |

## Phân công và đóng góp

| Thành viên | Vai trò | Đóng góp |
|---|---|---|
| A | Annotator c1, c3 · Data engineer / QC | Gán c1, c3 (video + landmark, có gợi ý MediaPipe rồi review từng điểm/keyframe); gom ZIP, `normalize`, `check`, `compare`; sửa các flag của c1, c3; viết `qc_input_*.yaml`, chạy `qc`. |
| B · Hoàng Quang Trường · 2A202603347 | Thành viên 2 · Annotator độc lập c1-r2, annotator c2, reviewer và report | Gán độc lập c1-r2 và gán c2 có AI hỗ trợ. Nhập 4 task, rà soát và hiệu chỉnh c2, xuất 6 ZIP. Điền phiếu QC phần B và viết báo cáo. Review A và phân xử đang chờ hồ sơ nhóm. |

Nhóm chỉ có 2 thành viên nên việc phân xử bất đồng c1 do chính 2 người gán cùng làm (xem hạn chế trong `report.md`).

## Thứ tự phần B

Theo ngoại lệ giảng viên đã xác nhận cho B, c1-r2 được gán độc lập từ pixel bằng OpenCV. C2 dùng OpenCV và MediaPipe local, gồm ảnh LaPa. Công cụ gợi ý của A vẫn giới hạn ở task gốc. Phần B không có baseline thời gian gán tay cho Bonus E.

Trên máy B, dùng manifest lọc đúng bốn task. Tải MediaPipe FaceLandmarker float16 v1 vào thư mục model dùng chung. Cài OpenCV, MediaPipe và thư viện GL/EGL của bản phân phối để chạy FaceLandmarker.

```bash
python -m submission.tools.member_b prepare --out work/member-b/verified
python -m submission.tools.member_b_ai draft --model /path/to/face_landmarker.task
python -m submission.tools.member_b_ai import
# Chỉ nhập sau khi có quyền --apply.
python -m submission.tools.member_b_ai import --apply
python -m submission.tools.member_b_export overlap
python -m submission.tools.member_b_export before
python -m submission.tools.member_b_refine
# Ghi quyết định review c2 trước khi sửa trên CVAT.
python -m submission.tools.member_b_refine --apply
python -m submission.tools.member_b_export after
```

Bản overlap phải có seal và SHA-256 trước khi mở nhãn c1 gốc của A. File QA có ảnh và tọa độ chỉ lưu local trong `work/member-b-ai/`. Công cụ xuất đặt ZIP đã lọc trong thư mục bàn giao.

## Lệnh chạy lại

Chạy từ gốc repo, venv đã kích hoạt, gói `day21-g03-package.zip` đã giải nén, CVAT local đang chạy và `.env` có
thông tin đăng nhập.

```powershell
# 0. Chuẩn bị
python -m dms_lab prepare --manifest data/manifests/clips.csv --out data/prepared --seed 21
python -m dms_lab preflight --config config/lab.yaml --cvat on

# 1. Tạo task (A: c1,c3 · B: c2 và bản độc lập c1)
python -m dms_lab create-tasks --clips c1,c3 --apply                 # máy A
python -m dms_lab create-tasks --clips c2 --apply                    # máy B
python -m dms_lab create-tasks --clips c1 --replica 2 --apply        # máy B

# 1b. (tuỳ chọn, Bonus E) gợi ý nhãn local cho task gốc — không bao giờ chạy cho bản -r2
python submission/bonus/e_ai_assist/prelabel_landmarks.py --apply
python submission/bonus/e_ai_assist/prelabel_states.py --apply

# 2. Lượt 1: mỗi người export, làm sạch tên/email trong ZIP, gom 6 ZIP vào exports/before trên máy A
python -m dms_lab export --out exports/before
python scripts/sanitize_exports.py exports/before
python -m dms_lab normalize --input exports/before --out work/before
python -m dms_lab check --input work/before --out reports/before

# 3. Review (qc/review_log.csv), sửa trên CVAT, export lượt 2
python -m dms_lab export --out exports/after
python scripts/sanitize_exports.py exports/after
python -m dms_lab normalize --input exports/after --out work/after
python -m dms_lab check --input work/after --out reports/after

# 4. Đồng thuận trên phần chung c1 (máy B export -r2, máy A đo)
python -m dms_lab export --replica 2 --out exports/overlap          # máy B
python scripts/sanitize_exports.py exports/overlap
python -m dms_lab normalize --input exports/overlap --out work/overlap
python -m dms_lab compare --ref work/after --pred work/overlap --intersect --out qc/agreement.json

# 5. Quyết định QC và phiếu QC
python -m dms_lab qc --input qc/qc_input_after.yaml --before qc/qc_input_before.yaml --out qc/qc_summary.json
python -m dms_lab qc --form-template qc/qc_form.csv
```

## Nội dung thư mục

| Đường dẫn | Nội dung |
|---|---|
| `manifest/` | `clips.csv`, `frame_map.csv` từ gói nhóm |
| `exports/before/`, `exports/after/` | 6 ZIP annotations-only mỗi lượt. Bản nộp tạo bằng `python -m submission.tools.qc_support --manifest submission/manifest sanitize <export gốc> <đích> --strip-live-ids`: bỏ owner/assignee, ID task/segment và URL job CVAT; payload nhãn được kiểm không đổi. SHA-256 gốc/sạch trong `exports/*.sha256.json` |
| `exports/overlap/` | 2 ZIP `day21-g03-*-g03-c1-r2` (sanitize với `--replica 2`) |
| `normalized/` | đầu ra `normalize --manifest submission/manifest` từ `exports/after/` đã bỏ ID (kết quả trùng bản chạy trên ZIP gốc) |
| `qc/before/`, `qc/after/` | `issues.csv`, `summary.json`, `report.html` chạy lại từ ZIP đã bỏ ID (cùng issue ID, không còn liên kết CVAT) |
| `qc/review_log.csv` | 15 flag lượt 1: 12 `fixed`, 3 `false_positive`, đủ decision và evidence_ref (đã bỏ job ID / URL) |
| `qc/agreement.json` | `compare --intersect` c1 **trước phân xử** |
| `qc/agreement_after_adjudication.json`, `qc/adjudication_c1.md` | đồng thuận sau phân xử và quyết định từng bất đồng |
| `qc/qc_input_before.yaml`, `qc/qc_input_after.yaml`, `qc/qc_summary.json` | mẫu số theo tầng, quyết định: before **Rework (batch)**, after **Rework (batch)** (frame state 10,3 %) |
| `qc/qc_form.csv` | phiếu QC 3 (A1–A8, B1–B7 mỗi clip); c1, c3 do A điền |
| `bonus/e_ai_assist/` | Bonus E: gợi ý landmark và track trạng thái bằng MediaPipe chạy local |

Không có ảnh, video, gói đề hay `.env` trong bài nộp.
