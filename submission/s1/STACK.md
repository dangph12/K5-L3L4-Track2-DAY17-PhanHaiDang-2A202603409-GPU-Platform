# GPU Stack · S1

Nguồn: [`results/env.json`](../../results/env.json) (Google Colab · Tesla T4).

## Chuỗi stack (phần cứng → framework)

```text
Hardware (GPU) : NVIDIA Tesla T4 (15360 MiB VRAM, compute capability 7.5 / sm_75)
OS & Driver    : Linux 6.6.159+ (x86_64, 2 vCPU) · NVIDIA Driver 580.82.07
CUDA Runtime   : CUDA 13.0
GPU Libraries  : cuDNN 92800
Framework      : PyTorch 2.14.1+cu130 (Python 3.13.16)
Application    : lab/s1/pipeline.py (ResNet-18)
```

## Câu hỏi

1. **Một wheel PyTorch build cho CUDA mới hơn mức driver hỗ trợ sẽ báo lỗi gì, và lỗi đó nằm ở tầng nào?**
   - PyTorch sẽ báo lỗi driver NVIDIA quá cũ / không đủ phiên bản để hỗ trợ CUDA yêu cầu (hoặc không nhận CUDA GPU).
   - Lỗi nằm ở **tầng giao tiếp giữa CUDA Runtime và NVIDIA Driver** (driver trên hệ điều hành không đáp ứng mức CUDA mà wheel PyTorch yêu cầu).

2. **Một image chỉ build cho `sm_90` chạy trên GPU của bạn sẽ ra sao?**
   - GPU của máy là **Tesla T4 (`sm_75`)**, cũ hơn kiến trúc mục tiêu `sm_90` (Hopper).
   - Khi chạy tính toán trên GPU, chương trình sẽ thất bại vì không có kernel tương thích với thiết bị (bất tương thích giữa kernel biên dịch sẵn trong image và kiến trúc phần cứng GPU).
