# AIOps & MLOps Labs Portfolio 🚀

Đây là repository lưu trữ các bài thực hành (labs) về hệ thống MLOps và AIOps, tập trung vào việc quản lý vòng đời mô hình học máy và tự động hóa vận hành hệ thống thông qua Trí tuệ nhân tạo (AI/LLM). 

Repository này thuộc chương trình **AIO03** và được thực hiện bởi **Nguyễn Hữu Định**.

## 📂 Cấu trúc Repository

Repository bao gồm 2 dự án (labs) chính:

### 1. [Lab: MLOps Lifecycle](./lab-mlops-lifecycle)
Dự án tập trung vào việc xây dựng và quản lý toàn bộ vòng đời của một mô hình Machine Learning.
* **Nội dung:** Xây dựng quy trình theo dõi thử nghiệm (Experiment Tracking), lưu trữ mô hình (Model Registry) và theo dõi tài nguyên/độ chính xác.
* **Công nghệ sử dụng:** MLflow, Prometheus, Pushgateway, Grafana, Docker.
* **Chi tiết & Kết quả:** Xem tại [SUBMIT.md](./lab-mlops-lifecycle/dinh/SUBMIT.md) bên trong thư mục `dinh`.

### 2. [Lab: Closed-Loop AIOps](./lab-closed-loop)
Dự án xây dựng một hệ thống AIOps "vòng lặp kín" (Closed-Loop) cho phép tự động phát hiện, phân tích và tự động khắc phục sự cố hệ thống (Auto-remediation) với bộ não là một LLM.
* **Nội dung:** Giám sát các dịch vụ microservices, kích hoạt cảnh báo khi dịch vụ gián đoạn, sử dụng LLM phân tích nguyên nhân và tự động gọi script phục hồi hệ thống.
* **Công nghệ sử dụng:** LLM (DeepSeek-V4-Pro), Prometheus, Alertmanager, Grafana, Python, Docker Compose.
* **Chi tiết & Kết quả:** Hệ thống được chia làm 2 tùy chọn triển khai. Xem báo cáo chi tiết tại:
  * [Option A: Cơ bản](./lab-closed-loop/dinh_option_a/SUBMIT.md)
  * [Option B: Nâng cao](./lab-closed-loop/dinh_option_b/SUBMIT.md)

## 🛠 Yêu cầu hệ thống (Prerequisites)
Để chạy được các kịch bản trong repository này, môi trường của bạn cần cài đặt sẵn:
- **Docker** & **Docker Compose** (để khởi chạy các thành phần như Prometheus, Grafana, MLflow, Microservices...)
- **Python 3.10+** (để chạy các script giả lập mô hình hoặc Engine Orchestrator)
- Trình quản lý package Python (`pip` hoặc `uv`).

## 📝 Thông tin thêm
Tất cả sơ đồ kiến trúc hệ thống (Architecture Drawio) và hình ảnh minh chứng kết quả (Screenshots, Logs) cho từng phần đều được lưu trữ đầy đủ trong thư mục của mỗi lab tương ứng.

---
*Developed by [NguyenHuuDinh135](https://github.com/NguyenHuuDinh135).*
