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

Trình bày ngắn đường đi từ profile GPU đến cách chạy song song, policy scale và thiết kế ứng dụng. Nêu checkpoint đã hoàn thành, checkpoint chưa hoàn thành và giới hạn bằng chứng của mình.

## 3. Kết quả và bằng chứng

### S1 — GPU

Dẫn đến [STACK.md](../../submission/s1/STACK.md), [OPTIMISE.md](../../submission/s1/OPTIMISE.md) và [s1.json](../../results/s1.json). Ghi tag baseline, các tag tối ưu, tag được export và đường dẫn raw benchmark/profile tương ứng. Giải thích thay đổi không giúp ích trong OPTIMISE bằng số của chính mình.

### S2 — Cụm worker

Dẫn đến [dự đoán ban đầu](../../submission/s2/predictions.yaml), [FINDINGS.md](../../submission/s2/FINDINGS.md) và [s2.json](../../results/s2.json). Ghi commit lưu dự đoán trước matrix; chỉ ra bằng chứng spawn, matrix, scaling, shard và so sánh hai policy.

### S3 — Thiết kế scale

Dẫn đến [design.yaml](../../submission/s3/design.yaml), file `DESIGN.*` thực tế và từng manifest trong `submission/s3/manifests/`. Ghi ứng dụng được chọn và vị trí trả lời tám câu hỏi. Nếu làm bonus, dẫn đến các lệnh, số đo và giải thích tương ứng.

## 4. Quyết định kỹ thuật

Chọn các quyết định có tác động đến kết quả; dẫn số liệu và commit để giải thích vì sao chọn. Nêu một con số bạn có thể bảo vệ trong vấn đáp: nó được đo hoặc tính ở đâu, dùng đơn vị gì và thay đổi thế nào khi điều kiện đầu vào đổi.

## 5. Khó khăn và cách xử lý

Ghi lỗi thực tế, dấu hiệu quan sát, cách xử lý và kết quả kiểm tra lại. Nếu dùng fixture, mô tả giới hạn và những phần chưa được đo trên GPU thật.

## 6. Tự đánh giá

Đối chiếu CP1–CP5 và rubric. Dẫn kết quả tự kiểm, nêu các mục chưa đạt; phân biệt điểm script ước tính với điểm TA chưa chấm. Ghi công cụ AI đã dùng, mục đích và phần bạn tự kiểm chứng nếu có.

## 7. Tài liệu tham khảo

Liệt kê nguồn code, dữ liệu và tài liệu ngoài repo đã sử dụng, kèm link và phần được tham khảo. Nếu không dùng nguồn ngoài, ghi rõ.
