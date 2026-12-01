# Section 2 · Findings (`CP3` & `CP4`)

Môi trường đo: Laptop Windows 10 (`AMD64`, 8 logical cores, Python `3.13.14`, start method `spawn` bắt buộc) — [`results/local.json`](../../results/local.json).

---

## 1. Dự đoán vs Số đo Matrix (`n_workers = 8`)

Bằng chứng: [`submission/s2/predictions.yaml`](predictions.yaml) (lưu trước khi đo: `predictions_mtime < matrix.time`), [`results/s2/matrix.json`](../../results/s2/matrix.json).

| Workload | Mode | Dự đoán (`n=8`) | Đo được (`n=8`) | Thời gian (s) | Đánh giá |
|---|---|---:|---:|---:|---|
| **W1** (`route_cost`, Python thuần, giữ GIL) | sequential | 1.00× | **1.00×** | 3.86 | Mốc |
| **W1** | threads | 1.00× | **1.03×** | 3.74 | Khớp |
| **W1** | processes | 4.50× | **1.55×** | 2.49 | **Đoán cao hơn thực tế** |
| **W1** | async | 1.00× | **1.02×** | 3.77 | Khớp |
| **W2** (`sha256` 160 MB, thư viện C nhả GIL) | sequential | 1.00× | **1.00×** | 7.57 | Mốc |
| **W2** | threads | 5.00× | **3.61×** | 2.10 | **Đoán hơi cao** |
| **W2** | processes | 4.50× | **2.52×** | 3.00 | **Đoán cao hơn thực tế** |
| **W2** | async | 1.00× | **0.99×** | 7.67 | Khớp |
| **W3** (`remote_call`, socket IO 60 ms) | sequential | 1.00× | **1.00×** | 6.65 | Mốc |
| **W3** | threads | 7.50× | **7.45×** | 0.89 | Khớp |
| **W3** | processes | 5.50× | **3.82×** | 1.74 | **Đoán cao hơn thực tế** |
| **W3** | async | 7.80× | **7.13×** | 0.93 | Khớp |

### Giải thích các ô đoán sai & cơ chế
- **Vì sao `W1/processes` (`1.55×` vs dự đoán `4.50×`), `W2/processes` (`2.52×` vs `4.50×`) và `W3/processes` (`3.82×` vs `5.50×`) đều thấp hơn đáng kể dự đoán:**
  - Trên Windows bắt buộc start method **`spawn`**, mỗi worker process phải khởi động một Python interpreter mới và import lại các module (`lab.s2.executors`, `lab.s2.workloads`). Chi phí khởi tạo 8 process + pickle/IPC tốn khoảng **~1.0–1.5 s**, chiếm tỷ trọng rất lớn so với tổng thời gian tính toán ngắn (chỉ ~0.8–1.0 s khi chia lên 8 worker).
  - Trong `W2`, `threads` (`3.61×`, `2.10 s`) vượt xa `processes` (`2.52×`, `3.00 s`) vì `hashlib.sha256` nhả GIL trong C nên threads chạy song song thực sự mà **không trả phí `spawn`** và dùng chung bộ đệm 1 MB trong bộ nhớ.
  - Trong `W3`, `threads` (`7.45×`, `0.89 s`) và `async` (`7.13×`, `0.93 s`) đều gần sát lý thuyết `8×` do overlap thời gian chờ socket 60 ms; còn `processes` (`3.82×`, `1.74 s`) tốn gần thêm ~0.85 s chỉ để dựng 8 process.
- **Vì sao `W2/threads` đạt `3.61×` thay vì `5.00×`:** CPU laptop có 8 logical cores (4 nhân vật lý + hyperthreading/SMT) và 16 tác vụ `sha256` 160 MB chịu giới hạn băng thông bộ nhớ/cache + thermal throttling khi chạy đồng thời, nên speed-up bão hòa quanh ~3.6× (sát số nhân vật lý).
- **Xác nhận đúng các quy luật nền:** `W1/threads` (`1.03×`) bị chặn bởi GIL; `W1/async` (`1.02×`) và `W2/async` (`0.99×`) bị chặn vì code CPU đồng bộ khóa event loop đơn luồng.

---

## 2. Đường cong Scaling W1 & Định luật Amdahl

Bằng chứng: [`results/s2/scale_w1_processes.json`](../../results/s2/scale_w1_processes.json) (`python run.py s2 scale --w w1 --mode processes --ns 1,2,4,8`).

| `n` (processes) | Thời gian (s) | Speed-up `S(n)` | Hiệu suất `S(n)/n` | `s` suy ra tại điểm `n` |
|---:|---:|---:|---:|---:|
| 1 | 4.76 | 1.00× | 100% | — |
| 2 | 2.77 | 1.72× | 86% | 0.162 |
| 4 | 2.39 | 2.00× | 50% | 0.335 |
| 8 | 2.71 | 1.76× | 22% | 0.507 |

- **Fit định luật Amdahl** `S(n) = 1 / (s + (1 − s) / n)` theo bình phương tối thiểu:
  - Trên cả 4 điểm `n ∈ {1, 2, 4, 8}`: **`s ≈ 0.43`** (trần lý thuyết `S_max = 1 / s ≈ 2.34×`).
  - Trên đoạn tăng `n ∈ {1, 2, 4}` (trước khi `n=8` suy giảm ngược): **`s ≈ 0.31`** (`S_max = 1 / s ≈ 3.21×`).
- **Ý nghĩa của `s` và phần không song song được:**
  - Dù bản thân 16 tác vụ `w1_route_cost` độc lập nhau, khoảng **31%–43%** tổng thời gian chạy thực tế bị chi phối bởi phần không song song được (hoặc tăng theo `n`): khởi tạo process pool dưới `spawn` trên Windows (`n=1` mất `4.76 s` so với `3.86 s` tuần tự, tức ~0.90 s overhead chỉ cho 1 worker), tuần tự hóa/pickle nhiệm vụ qua pipe, đóng pool, và đuôi chờ (straggler) khi 16 tác vụ chia cho nhiều worker.
  - Từ `n=4` lên `n=8`, thời gian tăng ngược từ `2.39 s → 2.71 s` (`S(8) = 1.76× < S(4) = 2.00×`, hiệu suất tụt còn `22%`): chi phí spawn thêm 4 process mới + tranh chấp tài nguyên trên 4 nhân vật lý vượt quá lợi ích chia nhỏ thêm 16 tác vụ vốn đã ngắn. Đây là biểu hiện rõ của overhead tăng theo `n` mà mô hình Amdahl đơn giản không bù được (và là lý do thực tế không chọn `n` lớn mù quáng).

---

## 3. Chia dữ liệu trên cụm 4 process (`shard`)

Bằng chứng: [`lab/s2/shard.py`](../../lab/s2/shard.py), [`results/s2/shard.json`](../../results/s2/shard.json).

- **Hai lỗi gốc đã phát hiện và sửa:**
  1. **Hash không ổn định giữa các process (`hash(key) % n`):** Python ngẫu nhiên hóa `PYTHONHASHSEED` cho mỗi process khi `spawn`, nên cùng một khóa băm ra rank khác nhau giữa các worker → gây mất kiện (`missing > 0`) và xử lý trùng (`duplicates > 0`). **Cách sửa:** thay bằng hàm băm xác định `hashlib.blake2b(..., digest_size=8)`.
  2. **Lệch tải do hot key (`parcel_id.split("-")[0]`):** chia theo mã kho (`HCM` chiếm 45%, `HN` 25%) làm một worker gánh gần nửa tổng tải (`imbalance ~1.84× > 1.25×`). **Cách sửa:** dùng toàn bộ `parcel_id` (có số thứ tự duy nhất) làm khóa chia để phân bố đều.
- **Kết quả sau sửa (6,000 kiện / 4 process):**
  - `processed_once = 6000`, `duplicates = 0`, `missing = 0`.
  - Phân bố theo rank: `rank 0: 1525` (`5.89 s`), `rank 1: 1447` (`5.51 s`), `rank 2: 1481` (`5.58 s`), `rank 3: 1547` (`5.72 s`).
  - **`imbalance = 1.03×`** (rất gần `1.00×`, đạt xa yêu cầu `≤ 1.25×`), `wall_s = 7.26 s`.

---

## 4. So sánh Autoscaler: Policy A (`cpu`) vs Policy B (`queue`)

Bằng chứng: [`lab/s2/policy.py`](../../lab/s2/policy.py), [`results/s2/autoscale_cpu_sim.json`](../../results/s2/autoscale_cpu_sim.json), [`results/s2/autoscale_queue_sim.json`](../../results/s2/autoscale_queue_sim.json), [`results/s2.json`](../../results/s2.json).

Điều kiện chạy chung: `seed = 1751` (sinh từ MSSV `2A202603409`), `cold_s = 0.28 s` (từ [`results/s1.json`](../../results/s1.json)), `capacity = 8.0 tasks/s/worker`, `SLO = 2.0 s`, `1466` tác vụ.

| Chỉ số | Policy A (`cpu`, HPA kiểu mẫu) | Policy B (`queue`, tự cài đặt) | So sánh |
|---|---:|---:|---|
| `p95_wait_s` | **104.0 s** | **1.0 s** | Giảm **104×** (đạt SLO ≤ 2 s) |
| `slo_violation_rate` | **92.8%** | **0.0%** | Xóa hoàn toàn vi phạm SLO |
| `worker_seconds` | **186** | **375** | Tăng ~2.0× chi phí compute |
| `late_task_seconds` | **72,806** | **0** | Giảm về 0 |
| **Tổng chi phí (`cost`)** | **14,747.2** | **375.0** | **Rẻ hơn 39.3×** |
| `scale_changes` | **0** | **7** | Phản ứng đúng theo tải |

### Phân tích cơ chế & đánh đổi
- **Vì sao Policy A (`cpu`) thất bại hoàn toàn:** Công việc của worker là **IO-bound** nên kể cả khi worker bận 100% và hàng đợi phình lên tới `863` tác vụ (`t = 69 s`), mức sử dụng CPU chỉ đạt tối đa **15%** — thấp hơn xa ngưỡng kích hoạt `target = 60%` của HPA. Kết quả là `policy_cpu` không scale lên lần nào (`scale_changes = 0`, giữ nguyên 1 worker), đẩy `p95_wait_s` lên `104 s` và chi phí phạt trễ chiếm 98.7% tổng chi phí (`0.2 × 72,806 = 14,561.2`).
- **Cách hoạt động của Policy B (`queue`):**
  - Ước lượng tốc độ đến `λ` từ thông lượng phục vụ thực tế cộng tốc độ tăng hàng đợi `(waiting - prev_waiting) / dt`, kết hợp ngoại suy xu hướng tăng theo `cold_s` (`lead_s = min(cold_s, 25s)`) để khởi động worker sớm trước khi backlog lớn.
  - Cộng phần xả tồn đọng `waiting / drain_s` (`drain_s = max(5s, 0.5 * cold_s)`), chừa headroom (`target_util = 0.80`), và so tổng mong muốn với **`ready + starting`** để tính đúng worker đang khởi động (không bỏ sót, không đếm hai lần).
  - Không scale-down khi `waiting > 0` và áp dụng cửa sổ ổn định `cooldown = clamp(cold_s, 15s, 30s)` để tránh tắt worker quá sớm rồi lại phải trả phí cold start.
- **Đánh đổi:** Policy B chấp nhận tăng chi phí worker-giây từ `186 → 375` (+189 worker-giây) để kéo `p95_wait_s` từ `104 s` xuống `1.0 s` và giảm tổng chi phí từ `14,747.2` xuống `375.0`. Khi kiểm tra thêm với `cold_s` lớn (`10 s` và `40 s`) trên các seed công khai (`11, 12, 13`), chi phí của `policy_queue` đạt **`0.56× – 0.81×`** so với policy tham chiếu (đều tốt hơn ngưỡng `≤ 1.25×`).
