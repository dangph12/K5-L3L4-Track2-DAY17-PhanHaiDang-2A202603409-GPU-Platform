# Thiết kế Scale 100× · AI Notification Digest Platform

> Dự án thực tế: Tổng hợp thông báo đa nguồn (Zalo, Messenger, Gmail, Telegram…) và tóm tắt tin quan trọng bằng AI cho **nhân viên văn phòng / chủ cửa hàng** qua web & mobile app. Mọi con số khớp 1-1 với [`design.yaml`](design.yaml).

---

## 1. Ứng dụng và tải (`100 → 10,000` active users/ngày)

- **2 luồng xử lý:**
  1. **Scheduled Digest (08:00):** Cron chia đều user theo `blake2b(user_id)` → `prefilter-worker` (1 câu SQL batch + lọc 70% rác) → `llm-digest-worker` gọi OpenAI async → lưu DB/Redis & push app.
  2. **On-demand Chatbot:** User hỏi trực tiếp qua `api-gateway` → đẩy vào **queue ưu tiên cao** (`priority_digest_queue`, mục tiêu p95 ≤ 8 s) để không kẹt sau đợt 08:00.
- **Giả định tải & lý do:**
  - `10,000` digest/ngày + `5,000` chatbot/ngày (`0.5`/user) = **`15,000` req/ngày** (`avg = 0.174 RPS`).
  - **Đỉnh 08:00:** `80%` user (`8,000`) nhận tin trong **SLO p95 = 5 phút (`300 s`)** = `26.67 RPS` + `3.33 RPS` chatbot → **`λ_peak = 30.0 RPS`** (`peak_to_avg = 172×`).
  - **Token (giả định):** ~`120` tin thô/user/ngày (`~3,000` token) → lọc **70% rác** còn ~`36` tin → **`1,200` input / `300` output tokens**. `10%` user không có tin quan trọng nên bỏ qua LLM (`load_share = 0.9`).
- **Nếu tải tăng 3× (`90 RPS`):** Redis hấp thụ đột biến, KEDA scale tối đa `12` pod, bật **Staggered Pre-computation (`07:45–08:00`)** rồi phát đồng loạt lúc `08:00`.

---

## 2. Nút thắt & bằng chứng từ S1 / S2

| Tầng | Bản chất | Bằng chứng S1 / S2 & lỗi thực tế |
|---|---|---|
| `api-gateway` (FastAPI) | **IO-bound** | S2 `W3`: `async` đạt **`7.13×`** (gần gấp đôi `processes` `3.82×`) với RAM thấp — xử lý triệt để lỗi **OOM 1 GB + 2 GB swap** cũ. |
| `prefilter-worker` | **SQL + CPU** | Lỗi cũ **>5 GB Neon DB / 2 tuần** do N+1 query. Từ S1 (`gpu-preproc` **`11,467 img/s`**, `6.20×` nhờ gom batch/giảm truyền tải) & S2 (`W1` Amdahl **`s ≈ 0.31–0.43`**, `W2` C-lib **`3.61×`**): đổi sang **1 câu SQL batch** + lọc rác thư viện C để cắt **70% dữ liệu** trước LLM. |
| `llm-digest-worker` | **IO-bound nặng** | Chờ OpenAI `3.0 s`, CPU ~15%. S2 Autoscaler: `policy_cpu` giữ 1 worker làm **`p95_wait = 104 s`** (`cost = 14,747`), còn `policy_queue` đạt **`p95_wait = 1.0 s`** (`cost = 375`, **rẻ hơn 39.3×**). |
| Chia lịch 08:00 | **Sharding** | S2 `shard.py` (`blake2b` full ID): **`imbalance = 1.03×`**, `0` mất, `0` trùng → dùng `hash(user_id)` tránh gửi trùng/lệch tải. |

---

## 3. Sizing (`replicas_peak = ceil(λ·share / (X·ρ))`, `L = λW`, `λ·T_cold`)

| Tầng | Bound | `λ_tier` | `X` (RPS/pod) | `ρ` | `min → peak` | `W` (s) | `L = λW` | `T_cold` (s) | Headroom `λ·T_cold` |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `api-gateway` | IO | 30.0 | 25.0 | 0.6 | `2 → 2` | 0.08 | **2.4** | 5.0 | 150 req |
| `prefilter-worker` | CPU | 30.0 | 15.0 | 0.7 | `1 → 3` | 0.12 | **3.6** | 6.0 | 180 jobs |
| `llm-digest-worker` | IO | 27.0 | 5.0 | 0.7 | `1 → 8` | 3.00 | **81.0** | 8.0 | 216 jobs |

- Mỗi pod `llm-digest-worker` dùng `asyncio.Semaphore(16)` (`16 / 3.0 s = 5.33 RPS`, chọn `X = 5.0`). Ở peak: `L = 81` gọi OpenAI đồng thời (`1,620 RPM`, `~1.94M input TPM`, nằm trong OpenAI Tier 2/3). `216` job đệm lúc cold start được xả trong `< 6 s` (<< SLO `300 s`).

---

## 4. Kiến trúc & tín hiệu scale

```mermaid
flowchart LR
  Src["Zalo / Messenger /<br/>Gmail / Telegram"] --> Ingest["Connector<br/>(Idempotent Upsert)"] --> DB[("Neon Postgres<br/>+ PgBouncer")]
  User["Web / Mobile<br/>(10k users)"] -->|Chatbot| GW["Tier 1: api-gateway<br/>FastAPI (2 pods)"]
  Cron["08:00 Cron<br/>(blake2b shard)"] --> Q1[("Redis:<br/>prefilter_queue")]
  GW -->|Priority| Q1
  Q1 -->|KEDA queue_depth| T2["Tier 2: prefilter-worker<br/>Batch SQL + 70% Filter (1-3)"]
  T2 <-->|1 Query/User| DB
  T2 -->|90%| Q2[("Redis: priority +<br/>digest_queue")]
  T2 -->|10% rỗng| Cache[("Redis Cache")]
  Q2 -->|KEDA queue_depth| T3["Tier 3: llm-digest-worker<br/>Async Semaphore(16) (1-8)"]
  T3 <-->|Token Bucket| OAI["OpenAI API<br/>(gpt-4o-mini)"]
  T3 --> DB & Push["App Push"]
```

- `api-gateway`: `Deployment` scale theo **concurrency** (`min=2` cho HA).
- `prefilter-worker` & `llm-digest-worker`: `Deployment` + **KEDA `ScaledObject` theo `queue_depth`** (`cooldown = 120 s`). **Không dùng CPU HPA** vì S2 đã chứng minh worker IO-bound kịch tải vẫn chỉ ~15% CPU (< ngưỡng 60%).

---

## 5. GPU: Vì sao chọn 0 GPU tự host & Tính VRAM (Weights + KV Cache)

- **Chọn Hướng B (`0` GPU tự host, gọi OpenAI API):** tải quá nhọn (`peak_to_avg = 172×`, rảnh ~95% ngày), tránh chi phí thuê GPU 24/7, vận hành CUDA/vLLM và cold start model lớn (`20–40 s` vs `0.28 s` của model nhỏ ở S1).
- **Đối chiếu nếu tự host Qwen2.5-7B-Instruct (FP16) trên NVIDIA L4 (24 GB, dedicated):**
  - **Weights:** `7.6B × 2 B ≈ 15.2 GB`.
  - **KV Cache (28 layers, 4 KV heads GQA, `head_dim=128`, FP16):** `2 × 28 × 4 × 128 × 2 B = 56 KB/token` → `1,500 tokens/req ≈ 84 MB/req`.
  - VRAM còn lại (`24 - 15.2 - 2.0 overhead = 6.8 GB`) chứa tối đa `~80` req đồng thời → với `L = 81` và `ρ = 0.7` cần **2 GPU L4 dedicated** (không time-slicing vì LLM nhạy latency/VRAM).
- **Quota đa team (khi mở rộng):** Dùng **Kueue `ClusterQueue`** ưu tiên `on-demand-chatbot`, cho `scheduled-digest` chạy ở queue batch có thể bị preempt khi thiếu tài nguyên.

---

## 6. Manifests Kubernetes ([`manifests/`](manifests/))

1. [`llm-digest-worker-deployment.yaml`](manifests/llm-digest-worker-deployment.yaml): `Deployment` giới hạn cứng `256Mi–512Mi` RAM (ngăn OOM), `CONCURRENCY_LIMIT=16`, `readinessProbe` (`/readyz` kiểm tra Redis/DB/OpenAI sẵn sàng).
2. [`llm-digest-keda-scaledobject.yaml`](manifests/llm-digest-keda-scaledobject.yaml): KEDA `ScaledObject` scale `1 → 12` pod theo `digest_queue` và `priority_digest_queue` trên Redis (`cooldownPeriod: 120 s`).
3. [`api-gateway-deployment-service.yaml`](manifests/api-gateway-deployment-service.yaml): `Deployment` (`readinessProbe /readyz`) + `Service` + `PodDisruptionBudget` (`minAvailable: 1`).

---

## 7. Khi nó hỏng (4 tình huống đặc thù)

| Tình huống | Phát hiện | Phản ứng |
|---|---|---|
| **1. Bùng nổ transfer Neon DB do N+1 query** *(thực tế: >5 GB / 2 tuần)* | `db_queries_per_digest > 2`, `neon_egress_gb_daily > 0.5 GB`, `pgbouncer_wait_p95 > 100 ms` | Ép 1 câu SQL batch + projection + index `(user_id, created_at)`; đọc qua PgBouncer/Read Replica; circuit breaker fallback sang Redis cache nếu DB > 500 ms. |
| **2. Worker OOM / swap thrashing** *(thực tế: hết RAM 1 GB, vá 2 GB swap)* | `memory_working_set / limit > 80%`, `OOMKilled > 0`, `p95 > 10 s` | Tắt swap trên node; hard limit `512 MiB/pod`; cắt tối đa `200` tin/lượt + phân trang; đẩy user quá lớn sang queue chunked riêng. |
| **3. OpenAI HTTP 429 / chậm lúc 08:00** | `openai_429_rate > 2%`, `openai_p95 > 8 s`, `digest_queue > 500` quá 60 s | Token-bucket RPM/TPM trên Redis + retry backoff jitter; ưu tiên `priority_digest_queue` cho chatbot; failover model dự phòng hoặc trả Top-5 rule-based trước khi vỡ SLO 5 phút. |
| **4. Nguồn Zalo/Telegram/Gmail lỗi hoặc đẩy webhook trùng** | `connector_error_rate > 5%`, `duplicate_ratio > 10%`, `sync_lag > 600 s` | Upsert idempotent theo `(source, external_msg_id)`; tách queue theo từng nguồn; vẫn gửi tóm tắt các nguồn khỏe kèm ghi chú nguồn đang chậm. |

---

## 8. Chi phí & Phương án rẻ hơn (kèm điểm hòa vốn GPU)

- **Phương án chọn (OpenAI `gpt-4o-mini` + Pre-filter 70% rác):**
  - **GPU-giờ/ngày:** Min `0` · Peak `0` (`$0/h`).
  - **LLM API** (`$0.15/1M` in, `$0.60/1M` out): `1,200` in + `300` out = `$0.36 / 1k` lượt LLM × `0.9` = **`$0.324 / 1k` req** *(không lọc 70% rác tốn `$0.675 / 1k` req — đắt hơn 2×)*.
  - **Hạ tầng CPU + Neon DB + Redis:** `~$3.67/ngày` = **`$0.245 / 1k` req**.
  - **Tổng:** **`$0.57 / 1,000` req** (`$8.55/ngày` ≈ **`$256/tháng`** cho 10,000 user).
- **Điểm hòa vốn Self-host GPU (L4 `$0.80/h`):** 1 L4 chạy 24/7 tốn `$19.20/ngày` (`$576/tháng`, đắt hơn 2.2×). Chỉ hòa vốn từ **`19.20 / 0.000324 ≈ 59,000 req/ngày`** (`~40,000` active users — gấp 4× hiện tại).
- **Phương án rẻ hơn:** **OpenAI Batch API (-50% token)** + tính trước `07:30–08:00` giảm đỉnh còn `~8 RPS` (`2–3` pod) → tổng chỉ còn **`~$0.38 / 1,000` req** (-33%). **Cái giá phải trả:** không có SLA độ trễ chặt (không dùng được cho chatbot on-demand) và bỏ sót tin nhắn phát sinh trong khoảng `07:30–07:59`.
