# S1 Optimisation Log · Tesla T4 (Colab)

## Baseline (`baseline`)
- **Bằng chứng:** [`results/s1/bench_baseline.json`](../../results/s1/bench_baseline.json), [`results/s1/profile_baseline_summary.json`](../../results/s1/profile_baseline_summary.json)
- **Cấu hình:** `BATCH_SIZE = 16`, `INFER_BATCH = 16`, `NUM_WORKERS = 0`, FP32, resize PIL + normalize trên CPU từng ảnh.
- **Số đo:**
  - Profile (median/step): `data_wait = 6.14 ms`, `move+compute = 17.32 ms` (Self CPU `1.090s` vs Self CUDA `439.7ms`).
  - Train: `774 img/s` (`12.91 s/epoch`, `loss_tail_mean = 1.9100`).
  - Infer: `1850 img/s` (`batch = 16`, `p50 = 3.33 ms`, `p95 = 4.01 ms`, `cold = 0.19 s`, `agreement = 1.000`).

---

## Lượt 1 — `worker-2` *(thay đổi không giúp ích)*
- **Bằng chứng:** [`results/s1/bench_worker-2.json`](../../results/s1/bench_worker-2.json)
- **Nút thắt thấy trước khi sửa:** `data_wait = 6.14 ms/step` (~26% tổng thời gian step) với `NUM_WORKERS = 0`, dự đoán main process tự chuẩn bị ảnh tuần tự khiến GPU chờ.
- **Đổi gì (1 thay đổi):** Đổi `NUM_WORKERS = 0` → `NUM_WORKERS = 2` trong `lab/s1/pipeline.py`.
- **Số trước / sau:**
  - Train: `774 → 796 img/s` (`1.03×`, epoch `12.9s → 12.6s`).
  - Infer: `1850 → 1809 img/s` (`0.98×`, **chậm hơn**), `p50: 3.33 → 4.91 ms`, `p95: 4.01 → 7.49 ms`, `cold: 0.19 → 0.3s`, `agreement = 1.000`.
- **Vì sao không giúp ích:** Colab chỉ có **2 vCPU**; việc tạo 2 worker process + chi phí IPC truyền tensor qua hàng đợi và tranh chấp CPU với main process làm tăng cold start và tăng p95 latency của inference gần gấp đôi, trong khi nút thắt lớn hơn nằm ở batch quá nhỏ (`16`), tiền xử lý PIL trên CPU và phần `move+compute` (`17.3 ms/step`). → **Hoàn lại `NUM_WORKERS = 0` trước lượt tiếp theo.**

---

## Lượt 2 — `batch-128`
- **Bằng chứng:** [`results/s1/bench_batch-128.json`](../../results/s1/bench_batch-128.json)
- **Nút thắt thấy trước khi sửa:** Quan sát `nvidia-smi dmon` thấy GPU chưa bão hòa (`sm ~5x%`, `mem ~3x%`) vì `BATCH_SIZE = 16`, `INFER_BATCH = 16` quá nhỏ trên Tesla T4 15 GB, gây nhiều overhead khởi chạy kernel mỗi step.
- **Đổi gì (1 thay đổi):** Hoàn `NUM_WORKERS = 0`, tăng `BATCH_SIZE = 16 → 128` và `INFER_BATCH = 16 → 128` trong `lab/s1/pipeline.py`.
- **Số trước / sau:**
  - Train: `774 → 1528 img/s` (`1.97×`, epoch `12.9s → 6.5s`).
  - Infer: `1850 → 2446 img/s` (`1.32×`), `p50: 3.33 → 8.28 ms`, `p95: 4.01 → 11.72 ms`, `cold: 0.2s`, `agreement = 1.000`.
- **Vì sao:** Tăng batch 8× giảm số lần gọi kernel trên GPU và tăng độ bão hòa SM nên train gần tăng gấp đôi (`1.97×`). Tuy nhiên `p95` latency theo batch tăng (`4.01 → 11.72 ms`, đánh đổi throughput–latency khi batch lớn gấp 8×) và throughput infer tổng mới đạt `2446 img/s` (~52.3 ms/batch) dù GPU chỉ tốn `p50 = 8.28 ms/batch` — chứng tỏ **~84% thời gian inference đang nghẽn ở CPU** (resize PIL + normalize từng ảnh).

---

## Lượt 3 — `gpu-preproc`
- **Bằng chứng:** [`results/s1/bench_gpu-preproc.json`](../../results/s1/bench_gpu-preproc.json)
- **Nút thắt thấy trước khi sửa:** Sau `batch-128`, CPU bị nghẽn nặng vì `ParcelImages.__getitem__` dùng PIL phóng ảnh 32×32 → 64×64, chuyển `float32` và normalize từng ảnh trên CPU, đồng thời phải đẩy tensor `float32` 64×64 (lớn gấp 16× so với `uint8` 32×32) qua PCIe.
- **Đổi gì (1 thay đổi):** Cho `ParcelImages` trả thẳng tensor `uint8` gốc `(3, 32, 32)`, chuyển bước chia `255.0`, resize bilinear lên `64×64` (`F.interpolate`) và normalize sang chạy theo batch trên GPU trong `train_one_epoch` và `infer_step`.
- **Số trước / sau:**
  - Train: `1528 → 2656 img/s` (`3.43×` so với baseline, epoch `6.5s → 3.8s`).
  - Infer: `2446 → 11467 img/s` (`6.20×` so với baseline, tăng ~4.7× so với `batch-128`), `p50: 8.28 → 9.23 ms`, `p95: 11.72 → 9.85 ms`, `cold: 0.3s`, `agreement = 0.998` (đạt ≥ 0.98).
- **Vì sao:** Loại bỏ hoàn toàn nút thắt PIL trên CPU và giảm 16× lượng dữ liệu truyền qua PCIe (`uint8 32×32` thay vì `float32 64×64`), giúp GPU nhận batch gần như liên tục (throughput infer `11.5k img/s` tiến sát tốc độ tính thuần của GPU `128 / 9.23 ms ≈ 13.9k img/s`). Sai số làm tròn nhỏ giữa bilinear GPU và PIL vẫn giữ độ khớp dự đoán `0.998`.
