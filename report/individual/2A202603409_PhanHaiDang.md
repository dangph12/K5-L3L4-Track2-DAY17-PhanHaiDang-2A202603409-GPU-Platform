# Báo cáo cá nhân · Lab 17

## 1. Thông tin học viên

- Họ và tên: Phan Hải Đăng
- MSSV: 2A202603409
- Lớp: L3 · Track 2
- Email: 26ai.dangph5@vinuni.edu.vn
- Link repo bài nộp: https://github.com/dangph12/K5-L3L4-Track2-DAY17-PhanHaiDang-2A202603409-GPU-Platform
- Ngày học Day17 theo lịch lớp: 01/12/2026
- Môi trường S1 và laptop S2:
  - **S1 (Google Colab GPU — [env.json](../../results/env.json)):** Tesla T4 (15360 MiB VRAM, compute capability 7.5), NVIDIA driver `580.82.07`, PyTorch `2.14.1+cu130` (CUDA `13.0`, cuDNN `92800`), Linux `6.6.159+` (`x86_64`), Python `3.13.16`, 2 vCPU.
  - **S2/S3 (Laptop cá nhân — [local.json](../../results/local.json)):** Windows 10 (`AMD64`), 8 CPU cores, Python `3.13.14` (`py_ok: true`, `spawn_ok: true`, `io_ok: true`, `suggested_n_workers: 8`); GPU local GTX 1050 (4096 MiB, `torch: null`) không dùng để đo S1.
- Nguồn S1: Sử dụng **số đo GPU thật của mình trên Google Colab (Tesla T4)** thay vì fixture dự phòng, vì môi trường Colab nhận GPU qua CUDA (`cuda_available: true`, [env.json](../../results/env.json)) và dùng cùng MSSV `2A202603409` với laptop.

## 2. Tóm tắt cách làm

Bài làm đi theo chuỗi đo đạc → chẩn đoán → tối ưu → thiết kế scale từ **CP1 đến CP5**:
- **CP1:** Khai báo MSSV (`2A202603409`), kiểm tra môi trường GPU trên Colab T4 (`env.json`), tạo dữ liệu `cifar10k.npz` và kiểm tra laptop Windows (`local.json`).
- **CP2 (S1):** Đo baseline và profile trên Tesla T4 trước khi sửa code; thử nghiệm từng thay đổi riêng biệt (`worker-2` không giúp ích → hoàn lại; `batch-128`; `gpu-preproc`) trên [`lab/s1/pipeline.py`](../../lab/s1/pipeline.py), đối chiếu `agreement ≥ 98%` và `loss_tail_mean`, rồi export `results/s1.json`.
- **CP3–CP4 (S2):** Lưu dự đoán cho `n_workers = 8` trước khi đo matrix; sửa `spawn` (`demo_spawn.py`), `run_processes` và `run_async` (`executors.py`); đo đủ 12/12 ô matrix và đường scaling W1 để fit Amdahl `s`; sửa hai lỗi sharding (`shard.py`) và viết autoscaler theo hàng đợi (`policy_queue` trong `policy.py`) so sánh trực tiếp với `policy_cpu` trên seed cá nhân `1751` và `T_cold` từ S1.
- **CP5 (S3):** Áp dụng trực tiếp số đo S1/S2 để thiết kế scale 100× (`100 → 10,000` active users/ngày) cho dự án thực tế **AI Notification Digest Platform** (ẩn tên thương mại), giải quyết hai lỗi vận hành thực tế của nhóm (OOM 1 GB RAM và N+1 query trên Neon DB) kèm 3 Kubernetes manifest.

**Trạng thái & giới hạn bằng chứng:** Hoàn thành đủ **CP1–CP5** (không làm phần Bonus). Các con số token/thông báo trong S3 là giả định minh bạch (chưa đo telemetry production ở mức 10k user); ngưỡng speed-up S1 trong `grade` đang ở trạng thái tạm thời (`GPU_THRESHOLDS_CALIBRATED = False`).

## 3. Kết quả và bằng chứng

### S1 — GPU

- Tài liệu phân tích: [`STACK.md`](../../submission/s1/STACK.md), [`OPTIMISE.md`](../../submission/s1/OPTIMISE.md), code [`lab/s1/pipeline.py`](../../lab/s1/pipeline.py), kết quả xuất [`results/s1.json`](../../results/s1.json).
- Commits: `bf33d8f` (CP1 + baseline), `f91fdb3` (`STACK.md`), `88c0136` (CP2 hoàn chỉnh).
- Các lượt đo (raw JSON & profile summary):
  - **`baseline`** ([`bench_baseline.json`](../../results/s1/bench_baseline.json), [`profile_baseline_summary.json`](../../results/s1/profile_baseline_summary.json)): Train `774 img/s` (`loss_tail_mean = 1.9100`), Infer `1850 img/s` (`p95 = 4.01 ms`, `cold = 0.19 s`, `agreement = 1.000`), profile median `data_wait = 6.14 ms` vs `move+compute = 17.32 ms`.
  - **`worker-2`** ([`bench_worker-2.json`](../../results/s1/bench_worker-2.json)) — **thay đổi không giúp ích:** Train chỉ lên `796 img/s` (`1.03×`), còn Infer giảm xuống `1809 img/s` (`0.98×`) và `p95` tăng gần gấp đôi (`4.01 → 7.49 ms`) do Colab chỉ có 2 vCPU nên chi phí IPC/tranh chấp worker lớn hơn lợi ích → đã hoàn lại `NUM_WORKERS = 0`.
  - **`batch-128`** ([`bench_batch-128.json`](../../results/s1/bench_batch-128.json)): Train `1528 img/s` (`1.97×`, `loss_tail_mean = 1.7504`), Infer `2446 img/s` (`1.32×`, `p95 = 11.72 ms`, `agreement = 1.000`) — lộ rõ nghẽn tiền xử lý PIL trên CPU (~84% thời gian infer).
  - **`gpu-preproc` (tag được export vào `results/s1.json`)** ([`bench_gpu-preproc.json`](../../results/s1/bench_gpu-preproc.json)): Train `2656 img/s` (**`3.43×`**, `loss_tail_mean = 1.7617`), Infer `11467 img/s` (**`6.20×`**, `p50 = 9.23 ms`, `p95 = 9.85 ms`, `cold = 0.28 s`, `agreement = 0.998`).

### S2 — Cụm worker

- Tài liệu & kết quả tổng hợp: [`predictions.yaml`](../../submission/s2/predictions.yaml) (lưu trước khi đo: `predictions_mtime < matrix.time`, commit `b5808e0`), [`FINDINGS.md`](../../submission/s2/FINDINGS.md), [`results/s2.json`](../../results/s2.json).
- Commits: `b5808e0` (CP3 — spawn, executors, predictions, matrix, scaling), `b7b47ac` (CP4 — shard, policy_queue, autoscale, export).
- Bằng chứng từng phần:
  - **Spawn & Executors:** [`lab/s2/demo_spawn.py`](../../lab/s2/demo_spawn.py) (`✓ demo_spawn ran cleanly`), [`lab/s2/executors.py`](../../lab/s2/executors.py).
  - **Matrix 12/12 ô (`n_workers = 8`):** [`results/s2/matrix.json`](../../results/s2/matrix.json) — `W1`: threads `1.03×`, processes `1.55×`, async `1.02×`; `W2`: threads `3.61×`, processes `2.52×`, async `0.99×`; `W3`: threads `7.45×`, processes `3.82×`, async `7.13×`.
  - **Scaling W1 & Amdahl:** [`results/s2/scale_w1_processes.json`](../../results/s2/scale_w1_processes.json) — `S(1)=1.00×`, `S(2)=1.72×`, `S(4)=2.00×`, `S(8)=1.76×`; fit Amdahl `s ≈ 0.43` (cả 4 điểm) và `s ≈ 0.31` (`n=1,2,4`).
  - **Shard:** [`lab/s2/shard.py`](../../lab/s2/shard.py), [`results/s2/shard.json`](../../results/s2/shard.json) — `processed_once = 6000`, `duplicates = 0`, `missing = 0`, `imbalance = 1.03×` (≤ `1.25×`).
  - **Autoscaler (`seed = 1751`, `cold_s = 0.28 s`):** [`lab/s2/policy.py`](../../lab/s2/policy.py), [`results/s2/autoscale_cpu_sim.json`](../../results/s2/autoscale_cpu_sim.json) (`p95 = 104.0 s`, `cost = 14,747.2`) vs [`results/s2/autoscale_queue_sim.json`](../../results/s2/autoscale_queue_sim.json) (`p95 = 1.0 s`, `cost = 375.0`, rẻ hơn `39.3×`; trên 6 kịch bản public seed đạt `0.56× – 0.81×` so với policy tham chiếu).

### S3 — Thiết kế scale

- Ứng dụng được chọn: **AI Notification Digest Platform** (ẩn tên thương mại dự án thực tế — tổng hợp thông báo Zalo/Messenger/Gmail/Telegram và tóm tắt AI cho nhân viên văn phòng & chủ cửa hàng, scale `100 → 10,000` active users/ngày).
- Hồ sơ thiết kế: [`design.yaml`](../../submission/s3/design.yaml), [`DESIGN.md`](../../submission/s3/DESIGN.md) (trả lời đầy đủ 8 câu hỏi theo đúng các mục `## 1` đến `## 8`).
- 3 Kubernetes manifests trong `submission/s3/manifests/`:
  1. [`llm-digest-worker-deployment.yaml`](../../submission/s3/manifests/llm-digest-worker-deployment.yaml) (`Deployment` tầng gọi OpenAI API async, giới hạn RAM `256Mi–512Mi`, `readinessProbe /readyz`).
  2. [`llm-digest-keda-scaledobject.yaml`](../../submission/s3/manifests/llm-digest-keda-scaledobject.yaml) (KEDA `ScaledObject` scale `1 → 12` pod theo `digest_queue` và `priority_digest_queue`).
  3. [`api-gateway-deployment-service.yaml`](../../submission/s3/manifests/api-gateway-deployment-service.yaml) (`Deployment` + `Service` + `PodDisruptionBudget` cho `api-gateway`).
- Bonus: Không thực hiện.

## 4. Quyết định kỹ thuật

- **S1 — Chuyển tiền xử lý ảnh sang GPU thay vì tăng DataLoader worker (`88c0136`):** Khi `worker-2` làm tăng `p95` inference trên máy 2 vCPU, việc hoàn lại `NUM_WORKERS = 0` và chuyển resize/normalize sang GPU theo batch (`gpu-preproc`) vừa loại bỏ nghẽn CPU PIL vừa giảm 16× băng thông PCIe (`uint8 32×32` thay vì `float32 64×64`), đẩy inference lên `11,467 img/s` (`6.20×`).
- **S2 — Dùng `blake2b` + full `parcel_id` cho shard và điều khiển scale theo arrival rate + queue (`b7b47ac`):** Khắc phục đồng thời hai lỗi độc lập (`PYTHONHASHSEED` giữa process `spawn` và hot-key kho `HCM`); đồng thời thiết kế `policy_queue` dựa trên tốc độ đến, ngoại suy theo `cold_s`, tính đúng `ready + starting` và cooldown scale-down để giải quyết lỗi mù tải của `policy_cpu` trên tác vụ IO-bound.
- **S3 — Chọn OpenAI API + tầng lọc 70% tin rác + KEDA `queue_depth` thay vì tự host GPU / CPU HPA:** Với tải cực nhọn (`peak_to_avg = 172×`, dồn lúc 08:00), gọi `gpt-4o-mini` sau lọc rác chỉ tốn `$0.57 / 1,000` req (`$8.55/ngày`), rẻ hơn 2.2× so với giữ 1 GPU L4 chạy 24/7 (`$19.20/ngày`, điểm hòa vốn `~59,000 req/ngày` ≈ `40,000` user).

**Con số sẵn sàng bảo vệ trong vấn đáp 2 phút:**
- **Con số:** `replicas_peak = 8` pods và `L = 81.0` request đang chạy đồng thời ở tầng `llm-digest-worker` ([`design.yaml`](../../submission/s3/design.yaml), [`DESIGN.md`](../../submission/s3/DESIGN.md) mục 3).
- **Nguồn & đơn vị:** Từ tải đỉnh `λ_peak = 30.0 RPS` (`8,000` user lúc 08:00 / `300 s` SLO + `3.33 RPS` chatbot) nhân `load_share = 0.9` (bỏ 10% user không có tin quan trọng) cho `λ_tier = 27.0 req/s`. Mỗi pod dùng `asyncio.Semaphore(16)` với độ trễ OpenAI `W = 3.0 s` → `X = 5.0 req/s/pod`, mức tải mục tiêu `ρ = 0.7` → `replicas_peak = ceil(27.0 / (5.0 × 0.7)) = ceil(7.71) = 8` pods; Little's Law `L = 27.0 × 3.0 = 81.0` kết nối đồng thời.
- **Tác động khi đầu vào đổi:** Nếu OpenAI API chậm gấp đôi (`W: 3.0 s → 6.0 s`) mà giữ `Semaphore(16)`, thông lượng `X` giảm một nửa (`5.0 → 2.5 RPS/pod`) → `L` tăng lên `162` kết nối và `replicas_peak` phải tăng gấp đôi lên **`16` pods** (hoặc tăng concurrency lên 32/pod trong giới hạn RAM `512 MiB` và RPM/TPM OpenAI).

## 5. Khó khăn và cách xử lý

1. **Tải CIFAR-10 từ `cs.toronto.edu` bị bóp băng thông (~66 kB/s, dự kiến >40 phút) trên Colab:**
   - *Cách xử lý:* Tải đúng file `cifar-10-python.tar.gz` từ mirror Hugging Face vào `data/raw/` trước khi chạy `python run.py s1 data` để `torchvision` tự kiểm tra MD5 chuẩn (`c58f30108f718f92721af3b95e74349a`) và tạo `data/cifar10k.npz` mà không sửa file `FROZEN`.
2. **Tăng `NUM_WORKERS = 2` trên Colab 2 vCPU làm inference chậm hơn (`0.98×`, `p95: 4.01 → 7.49 ms`):**
   - *Cách xử lý:* Ghi nhận thành bước không giúp ích trong `OPTIMISE.md`, hoàn lại `NUM_WORKERS = 0`, và chuyển sang tối ưu batch size + GPU preprocessing.
3. **Chi phí `spawn` trên Windows làm `S(8) = 1.76× < S(4) = 2.00×` và lỗi không pickle được `lambda`:**
   - *Cách xử lý:* Thay `lambda` bằng hàm top-level `_call` trong `executors.py`, bọc `demo_spawn.py` trong `if __name__ == "__main__":`, giữ nguyên start method `spawn` và phân tích rõ overhead `spawn` bằng Amdahl `s`.
4. **Hai lỗi thực tế từ dự án ứng dụng (OOM trên server 1 GB phải vá 2 GB swap; transfer Neon DB >5 GB trong 2 tuần do N+1 query):**
   - *Cách xử lý trong thiết kế S3:* Tách `prefilter-worker` dùng 1 câu SQL batch + PgBouncer/index + giới hạn tối đa 200 tin/lượt + hard limit RAM `512 MiB/pod` không dùng swap.

## 6. Tự đánh giá

- **Đối chiếu CP1–CP5:** Hoàn thành **14/14** mục trên `python run.py status`, **21/21** mục trên `python run.py s3 check`, **11/11** bài test `tests/test_starter_contracts.py` đạt `OK`, **0** cảnh báo thay đổi file `FROZEN`.
- **Ước tính điểm script (`python run.py grade`) vs điểm TA:**
  - Phần **D (script ước tính công khai):** **`67/67`** (S1: `25/25`, S2: `30/30`, S3: `12/12`). Lưu ý: ngưỡng speed-up S1 đang là mục tiêu thực hành tạm thời (`GPU_THRESHOLDS_CALIBRATED = False`), và lượt chấm chính thức sẽ chạy thêm seed ẩn cho `policy_queue`.
  - Phần **J (TA chấm, 33 điểm + vấn đáp 2 phút):** Chưa chấm — bao gồm chất lượng phân tích `STACK.md`, `OPTIMISE.md`, `FINDINGS.md`, thiết kế `DESIGN.md` và trả lời vấn đáp.
  - **Bonus:** `0/10` (không làm).
- **Công cụ AI đã sử dụng:** Sử dụng trợ lý AI (Antigravity) để giải thích khái niệm (AMP/FP16, KV cache, KEDA, async FastAPI vs Node.js), tìm mirror tải CIFAR-10 khi server gốc bị bóp băng thông, rà soát công thức sizing/Amdahl và biên tập cấu trúc tài liệu. Toàn bộ lệnh đo trên Google Colab Tesla T4 và laptop Windows, quyết định chọn dự án/giả định S3, và việc chạy kiểm tra `status`/`s3 check`/`grade`/`unittest` đều được tự thực hiện và đối chiếu trực tiếp trên số liệu thật của máy mình.

## 7. Tài liệu tham khảo

- Mirror CIFAR-10 dùng cho bước chuẩn bị dữ liệu (được `torchvision` kiểm chứng MD5 gốc): https://huggingface.co/datasets/liangnanying/cifar-10-python
- Bảng giá OpenAI API (`gpt-4o-mini` và Batch API) dùng cho ước tính chi phí S3: https://openai.com/api/pricing/
- Thông số kiến trúc Qwen2.5-7B-Instruct (GQA 28 layers, 4 KV heads) dùng để tính KV cache đối chiếu trong S3: https://huggingface.co/Qwen/Qwen2.5-7B-Instruct
- Tài liệu KEDA Redis Lists Scaler & Kubernetes Probes dùng cho manifest S3: https://keda.sh/docs/scalers/redis-lists/ và https://kubernetes.io/docs/tasks/configure-pod-container/configure-liveness-readiness-startup-probes/
