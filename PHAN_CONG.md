# Phân công Day 21 · DMS (nhóm 2 người, gói g03)

Lab thiết kế cho 4–6 người, nhóm mình có 2 nên mỗi người nhận 2 phần gán nhãn (≈ 2 giờ) cộng vai phụ.
Chi tiết guideline và lệnh: [STUDENT_LAB.md](STUDENT_LAB.md), mốc thời gian: [CHECKPOINTS.md](CHECKPOINTS.md).

## Ràng buộc quan trọng nhất

Người gán **c1 bản độc lập (`-r2`) phải khác người gán c1 gốc**, và **không xem bản của nhau** cho tới khi cả hai gán
xong. Lab dùng hai bản này để đo đồng thuận (QC "độc lập + phân xử", 8 điểm).

## Phân chia

| | **Người 1** | **Người 2** |
|---|---|---|
| Gán nhãn | **c1**: video + 3 ảnh tổng hợp + 1 ảnh LaPa (quay nghiêng)<br>**c3**: video + 3 ảnh + 1 ảnh LaPa (há miệng / biểu cảm) | **c2**: video + 3 ảnh + 1 ảnh LaPa (bị che)<br>**c1-r2**: video c1 + 3 ảnh tổng hợp, gán **độc lập** |
| Khối lượng | 2 video, 8 ảnh | 2 video, 7 ảnh |
| Vai phụ | **Data engineer / QC**: gom ZIP, `normalize`, `check`, `compare`, viết `qc_input_*.yaml`, chạy `qc` | **Reviewer**: xem flag, điền `qc/review_log.csv`, phiếu `qc/qc_form.csv`<br>**Report**: `submission/report.md`, `submission/README.md` |
| Phân xử bất đồng c1 | cùng làm | cùng làm |

Người 1 làm data engineer vì link "open job/frame" trong `report.html` chỉ mở đúng task trên máy chạy `check`. Flag
của c2 sẽ được chuyển cho Người 2 mở theo `clip_id` + frame (hoặc tên ảnh) trên CVAT của mình.

## Chuẩn bị trên máy (mỗi người)

1. Clone fork của nhóm, cấu hình Git trong thư mục repo bằng email **noreply** của GitHub (Settings → Emails):
   ```sh
   git config user.name "TEN_HIEN_THI"
   git config user.email "EMAIL_NOREPLY_GITHUB"
   ```
2. Cài Python ≥ 3.10, Docker Desktop (WSL 2), FFmpeg (`ffmpeg -version`, `ffprobe -version` phải chạy được).
3. Chạy CVAT v2.75.0 cục bộ, mở `http://localhost:8080`, tạo tài khoản, rồi tạo Personal Access Token
   (Settings → Security) **hoặc** dùng user/mật khẩu.
4. Ở gốc repo:
   ```powershell
   py -3.12 -m venv .venv
   $env:Path = "$((Resolve-Path '.venv\Scripts').Path);$env:Path"
   python -m pip install -r requirements.txt
   Copy-Item .env.example .env          # rồi điền CVAT_TOKEN hoặc CVAT_USER/CVAT_PASSWORD
   Expand-Archive -LiteralPath 'day21-g03-package.zip' -DestinationPath '.'
   python -m dms_lab prepare --manifest data/manifests/clips.csv --out data/prepared --seed 21
   python -m dms_lab preflight --config config/lab.yaml --cvat on
   ```
   Chỉ tiếp tục khi có `0 FAIL` và `[PASS] CVAT auth`. HTTP 502 ngay sau khi bật CVAT là do server chưa khởi động
   xong — đợi vài phút rồi chạy lại.

## Tạo task (dry-run trước, đọc danh sách rồi mới `--apply`)

**Người 1:**
```powershell
python -m dms_lab create-tasks --clips c1,c3            # dry-run: 4 task
python -m dms_lab create-tasks --clips c1,c3 --apply
```

**Người 2:**
```powershell
python -m dms_lab create-tasks --clips c2               # dry-run
python -m dms_lab create-tasks --clips c2 --apply
python -m dms_lab create-tasks --clips c1 --replica 2   # dry-run
python -m dms_lab create-tasks --clips c1 --replica 2 --apply
```

Task được gộp vào `data/manifests/tasks.json` trên máy mỗi người. `export` mặc định chỉ lấy bản gốc, bản `-r2` chỉ
xuất khi chạy `--replica 2`, nên không bị lẫn.

## Thông tin khi gán

* `driver_id` cho cả 3 clip: **`drv-g03`**.
* `face_uid`: `g03-c1-drv` (ảnh tổng hợp), `g03-c1r-drv` (ảnh LaPa); tương tự c2, c3.
* Ảnh LaPa: chỉ gán **một** mặt có tâm gần:

  | Ảnh | Tâm mặt (x, y) px |
  |---|---|
  | `g03-c1r_lapa_...` | (740, 800) |
  | `g03-c2r_lapa_...` | (370, 442) |
  | `g03-c3r_lapa_...` | (296, 393) |

* Nên thử E1–E4 (STUDENT_LAB.md §5.1) khoảng 15 phút trước khi gán thật.

## Luồng làm việc sau khi gán

| Bước | Người 1 | Người 2 |
|---|---|---|
| 1. Lượt đầu | `export --out exports/before`, tự `normalize` + `check` phần mình | `export --out exports/before`, tự kiểm, **gửi 2 ZIP c2** cho Người 1 |
| 2. Gộp | chép đủ 6 ZIP vào `exports/before/`, `normalize` → `work/before`, `check` → `reports/before`, gửi `report.html` + `issues.csv` | — |
| 3. Review | sửa flag của c1, c3 trên CVAT | tạo `qc/review_log.csv` từ `issues.csv`, ghi `status` / `decision` / `evidence_ref` (≥ 3 dòng) **trước khi sửa**; sửa flag của c2 |
| 4. Lượt sau | `export --out exports/after`, gom 6 ZIP mới, `normalize` → `work/after`, `check` → `reports/after` | `export --out exports/after`, gửi 2 ZIP c2 mới |
| 5. Overlap | `normalize` → `work/overlap`, `compare --ref work/after --pred work/overlap --intersect --out qc/agreement.json` | `export --replica 2 --out exports/overlap`, gửi 2 ZIP `-r2` |
| 6. QC | viết `qc_input_before.yaml`, `qc_input_after.yaml`, chạy `qc` | điền `qc/qc_form.csv` |
| 7. Nộp | gom `submission/`, commit, push, tag `day21-submission` | viết `report.md`, `README.md` (lệnh chạy lại, phiên bản, bảng đóng góp) |

## Trao đổi giữa 2 máy

Code (script, README) đi qua Git: `git pull`. Dữ liệu (ZIP, report, review log) **không** đi qua Git (các thư mục
`exports/`, `work/`, `reports/`, `qc/` bị ignore) → gửi qua kênh riêng của nhóm.

| Ai gửi | Gửi gì | Khi nào | Người nhận đặt vào |
|---|---|---|---|
| Người 2 → Người 1 | 2 ZIP lượt 1: `day21-g03-state-g03-c2.zip`, `day21-g03-landmark-g03-c2.zip` | gán xong c2 | `exports/before/` |
| Người 1 → Người 2 | `reports/before/report.html`, `reports/before/issues.csv`, `qc/review_log.csv` (bản gộp 6 ZIP) | sau khi chạy bản gộp | thư mục bất kỳ để đọc / `qc/review_log.csv` |
| Người 2 → Người 1 | `qc/review_log.csv` đã điền các flag của c2 | review xong | `qc/review_log.csv` |
| Người 2 → Người 1 | 2 ZIP c2 lượt 2 (sau khi sửa) | sửa xong c2 | `exports/after/` |
| Người 2 → Người 1 | 2 ZIP `...-g03-c1-r2.zip` | gán xong bản độc lập | `exports/overlap/` |
| Người 1 → Người 2 | `qc/agreement.json`, `qc/qc_summary.json`, `qc/qc_form.csv`, số liệu trước/sau | sau compare + qc | để điền phiếu QC và viết `report.md` |

## Checklist Người 2

1. **Lấy code:** `git pull` trong fork. Cấu hình Git bằng email noreply (mục Chuẩn bị).
2. **Chuẩn bị máy** theo mục Chuẩn bị ở trên (`prepare`, `preflight --cvat on` phải `0 FAIL`).
3. **Tạo task** (dry-run trước, rồi `--apply`):
   ```powershell
   python -m dms_lab create-tasks --clips c2 --apply
   python -m dms_lab create-tasks --clips c1 --replica 2 --apply
   ```
4. **Gán `c1-r2` hoàn toàn bằng tay, trước tiên.** Không xem nhãn, report hay ZIP c1 của Người 1; **không** dùng script
   gợi ý (script đã chặn `-r2`, nhưng đừng import gì khác vào task này). Ghi lại **thời gian gán** từng ảnh và video:
   đây là mốc "gán tay" cho Bonus E.
5. **Gán c2.** Tuỳ chọn dùng gợi ý MediaPipe chạy local rồi review từng điểm/keyframe (ghi thời gian sửa):
   ```powershell
   python -m pip install mediapipe
   New-Item -ItemType Directory -Force work/models | Out-Null
   Invoke-WebRequest -UseBasicParsing 'https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task' -OutFile work/models/face_landmarker.task
   python submission/bonus/e_ai_assist/prelabel_landmarks.py          # dry-run, rồi --apply
   python submission/bonus/e_ai_assist/prelabel_states.py             # dry-run, rồi --apply
   ```
   Lưu ý khi review bản nháp video: mỗi keyframe (cứ 10 frame) mang giá trị event riêng — đổi event phải đổi trên
   **mọi** keyframe trong đoạn. MediaPipe không biết che khuất: đoạn có kính/tay/khẩu trang phải sửa thành
   `occluded`/`unknown` + `review_reason`. Head/gaze trong bản nháp không tin được.
6. **Lượt 1:**
   ```powershell
   python -m dms_lab export --out exports/before        # chỉ lấy bản gốc c2, không lấy -r2
   python scripts/sanitize_exports.py exports/before    # xoá username/email trong ZIP
   python -m dms_lab normalize --input exports/before --out work/before
   python -m dms_lab check --input work/before --out reports/before
   ```
   Gửi 2 ZIP trong `exports/before/` cho Người 1. **Chưa sửa gì** cho tới khi có review log.
7. **Review:** mở report gộp Người 1 gửi; với mỗi flag của c2 ghi `status` (`confirmed` / `fixed` / `false_positive` /
   `unresolved`), `decision`, `evidence_ref` (job/frame bạn đã xem) vào `qc/review_log.csv`, cột `reviewer` = `B`.
   Xem lại cả các dòng của c1/c3 Người 1 đã điền (vai reviewer). Gửi lại file.
8. **Sửa c2** trên CVAT, Save, rồi lượt 2:
   ```powershell
   python -m dms_lab export --out exports/after
   python scripts/sanitize_exports.py exports/after
   ```
   Gửi 2 ZIP trong `exports/after/`.
9. **Overlap:**
   ```powershell
   python -m dms_lab export --replica 2 --out exports/overlap
   python scripts/sanitize_exports.py exports/overlap
   ```
   Gửi 2 ZIP `-r2`. Sau đó hai người cùng phân xử các bất đồng c1 mà `compare` chỉ ra.
10. **Báo cáo:** điền `qc/qc_form.csv`, viết `submission/report.md`, điền dòng **B** trong bảng đóng góp của
    `submission/README.md`, gửi kèm thời gian gán tay vs sửa bản nháp (Bonus E).

## Lưu ý

* Chỉ gửi **ZIP annotations-only** (tắt "Save images") qua kênh riêng của nhóm. Không gửi ảnh, video, gói đề, `.env`.
* Trước khi gửi ZIP: chạy `python scripts/sanitize_exports.py <thư mục>` để xoá username / email trong `<owner>` /
  `<assignee>` (bản gốc được giữ ở `work/zip_backup/`).
* Không sửa tên ZIP (tên = tên task).
* Phân xử c1 do chính 2 người gán làm (không có người thứ ba) → ghi là hạn chế trong `report.md`.
* Bảng đóng góp chỉ được 2 điểm khi có ≥ 3 thành viên — nhóm 2 người nên hỏi giảng viên về ngoại lệ.
* Hạn nộp: **23:59 ngày làm lab** (giờ Việt Nam).
