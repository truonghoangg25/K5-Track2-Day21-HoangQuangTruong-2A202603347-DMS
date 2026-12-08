# G03 · Báo cáo QC

**Người 2** Hoàng Quang Trường (2A202603347). Phạm vi gán nhãn gồm c2 và c1-r2 độc lập, tổng cộng 960 frame, 7 ảnh và 350 landmark. **Người 1 (A)** gán c1 và c3 (960 frame, 8 ảnh, 400 landmark) và làm data engineer / QC. Gói G03 gồm ba clip mô phỏng 30 fps và ba ảnh LaPa. Hai người chạy CVAT riêng. Bản c1-r2 đã được niêm phong SHA-256 trước khi đối chiếu với c1 của A.

## Ca khó và kết quả trước/sau

- **c2 quay ngang.** Độ mở mí ở frame 253–280 và 305–321 đo được 23 px, bằng mốc mở trên clip. Đã sửa 45 frame từ mắt `unknown` sang `open` và hiệu chỉnh 16 điểm mí ở anchor 261 theo đường bao ảnh. Gaze vẫn `unknown` khi chưa thấy rõ đích nhìn. Đoạn 53–63 là `outside`. Sự kiện nhìn điện thoại giữ mốc 99–128, đủ 30 frame.
- **c2r đeo kính tối.** Cả hai tròng kính che mắt. Giữ 16 điểm ước lượng ở `occluded` với lý do `sunglasses`, dựa vào lưới mặt và vùng tròng kính. Hai cờ `VISIBILITY_MIN` được B ghi `false_positive` trong review log.
- **c1 và c3 sát ngưỡng.** Lượt 1 có 4 event `true` nhưng ngắn hơn ngưỡng: c1 ngáp 29 frame, nhắm mắt 15 và 3 frame; c3 nhắm mắt 15 frame (ca 15/16 frame). A xem frame kề rồi đặt event `false`, state giữ nguyên. Các đoạn ngắn bị cắt ở cuối clip (c1 466–479, c3 472–479) được đánh `partial_event`, đưa vào `pending` và loại khỏi phép đo event dương tính.
- **c3 bị che.** Mắt và miệng bị che ở 228–254, 296–329, 360–394; state đặt `unknown` nhưng event vẫn để `false` (xem mục QC).

| Phạm vi | BEFORE | AFTER |
|---|---|---|
| c2, kiểm từ ZIP CVAT | 480 frame, 4 ảnh và 200 điểm. Có 2 cờ review, 0 error và 0 blocker. | Cùng độ phủ và số cờ. Đã xác minh 45 frame và 16 điểm hiệu chỉnh. Hai cờ còn lại là ca kính tối. |
| G03, 6 ZIP gộp (1440 frame, 12 ảnh, 600 điểm) | 15 cờ: 0 blocker, 4 error, 11 review. | 5 cờ: 0 blocker, 0 error, 5 review (2 pending ở biên clip, 3 `VISIBILITY_MIN` false positive). Review log: 12 `fixed`, 3 `false_positive`. |

## Đồng thuận và cách phân xử c1

Theo `qc/agreement.json` (trước phân xử), có bất đồng ở 54/480 frame (11,25%). Trong đó 54 frame có `gaze=road` ở bản A và `gaze=unknown` ở bản B. Hai mắt, eye tổng hợp, mouth và head khớp 100% trên các giá trị được tính. Một event nhắm mắt ghép khớp tại 18–33, lệch 0 frame ở cả hai biên. Mỗi bản có một đoạn pending bị loại khỏi phép đo. Đủ 150 điểm trên ba ảnh và khớp visibility. Có 133/150 điểm trong dung sai và 17 điểm vượt ±5 px mỗi trục.

Khi phân xử, hai người xem lại ảnh và các frame kề rồi ghi bằng chứng cho từng quyết định (`qc/adjudication_c1.md`). Gaze khi nhắm mắt theo B (`unknown`, thiếu bằng chứng về đích nhìn); `eyes_closed_event` ở 188–193 theo B (`unknown` khi eye không quan sát được). Với landmark, xem đường viền và vị trí tương đối tại anchor 28, 81 và 191: p32, p34 (viền môi trên 2/6, 4/6) sửa theo B; chóp mũi p11–p13 và mi mắt phải p23–p26 ở anchor 191 A xem lại và giữ. Sau phân xử 140/150 điểm trong dung sai (`qc/agreement_after_adjudication.json`). Lệch có hệ thống ở môi trên và chóp mũi cho thấy A đã giữ vị trí kế thừa từ bản nháp MediaPipe (hiệu ứng neo).

## Quyết định QC

Tỉ lệ lỗi đã xác nhận theo từng tầng, mẫu số riêng (`qc/qc_input_*.yaml`, `qc/qc_summary.json`):

| Tầng | BEFORE | AFTER |
|---|---:|---:|
| Frame state (n = 1440) | 183 · 12,7 % | 149 · 10,3 % |
| Điểm landmark (n = 600) | 0 % | 0 % |
| Event (n = 9 / 5) | 4 · 44 % | 0 % |
| **Quyết định** | **Rework (batch)** | **Rework (batch)** |

AFTER vẫn Rework vì 149 frame state sai đã xác nhận nhưng không sửa trước hạn nộp: event để `false` khi bằng chứng không quan sát được (guideline §4.2 yêu cầu `unknown`) ở c3 (mắt 174–192, 228–254; miệng 296–329, 360–394; gaze 228–254) và c1 (`phone_event` khi gaze `unknown` 18–33, 71–85; gaze còn `road` ở 238–240). Checker cơ bản không bắt trường hợp event `false` dưới bằng chứng không quan sát được, nên lỗi này lộ ra khi đối chiếu bản độc lập và rà theo guideline. Sửa các đoạn trên đưa tầng state về 0 % và đủ điều kiện Release.

## Hạn chế

Agreement đo mức giống nhau giữa hai người gán trên một clip tổng hợp, ba anchor và một event đủ điều kiện; c3, c2 và ảnh LaPa không có bản độc lập. Hai người gán cũng là người phân xử nên thiếu người đánh giá thứ ba. Ca kính che còn phụ thuộc khả năng ước lượng vị trí. Gói dữ liệu không có gold đã phân xử để tính accuracy. C1-r2 được gán độc lập có AI hỗ trợ theo ngoại lệ đã xác nhận. Bản nháp MediaPipe của A không biết che khuất và gắn giá trị event trên mọi keyframe box, gây lỗi lượt 1 và phần lỗi còn lại ở AFTER. Bonus E thiếu baseline gán tay hợp lệ.

Phiếu QC ghi đủ 54 dòng: 41 `pass`, 3 `fail` (c1 B6, c3 A3, c3 B6: event dưới bằng chứng không quan sát được), 4 `n/a` và 6 mục để trống vì không có bản đối chiếu (c3 A2, A7, B3, B4; A7 của c1r, c3r). Căn cứ và phạm vi mẫu được ghi theo từng dòng.
