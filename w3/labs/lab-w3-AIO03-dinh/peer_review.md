# Weekly Reflection & Peer Review - Week 2

**Q1. Responsibility**
*What tasks were you responsible for this week, and how did you make sure they were finished on time?*
> Tuần này em phụ trách bài thiết kế lại observability + AIOps stack cho Week 2, bao gồm: phân tích hệ thống hiện tại, xây dựng target architecture, cost model, component decision, ADR, migration plan, risk register và FINDINGS. Để đảm bảo hoàn thành đúng hạn, em đã áp dụng chiến lược chia nhỏ công việc theo từng artifact của đề (từ A1 đến A7). Cụ thể, em làm lần lượt từ vẽ diagram, lập bảng component, tính toán mô hình chi phí, cho đến việc vạch ra kế hoạch migrate 8 tuần.

**Q2. Quality of Work**
*Show examples of your work in the project this week. How did you make sure it met the group's standards?*
> Em đã hoàn thiện các file chính như `architecture-target.drawio/png`, `components.md`, `cost-model.md`, `migration-plan.md`, `risks.md`, `FINDINGS.md` và hai tài liệu ADR trong thư mục `adr/`. 
> Để đảm bảo chất lượng đáp ứng tiêu chuẩn của nhóm, em đã liên tục đối chiếu từng file với rubric của đề bài. Đồng thời, em bổ sung bằng chứng từ các file hệ thống cũ (`current-stack.md`, `services.json`, `incidents_history.json`, `pain_points.md`) và kiểm tra chéo (cross-check) với tài liệu pricing/docs public của Datadog, PagerDuty, Grafana, OpenTelemetry, Loki, Tempo, VictoriaMetrics để đảm bảo cost model và lựa chọn kiến trúc hoàn toàn có căn cứ thực tế.

**Q3. Collaboration**
*How did you help your teammates this week? Give 1-2 specific examples.*
> Em đã hỗ trợ nhóm thông qua 2 việc cụ thể:
> 1. **Quy chuẩn hóa tài liệu:** Em cấu trúc lại bài nộp rõ ràng (tách rõ thư mục `inputs/`, `diagrams/`, `assets/icons/`), kèm theo file `README.md` hướng dẫn thứ tự đọc và checklist theo rubric để các bạn dễ dàng tham khảo và rà soát.
> 2. **Chia sẻ kỹ năng trình bày:** Em hướng dẫn và chia sẻ cách trình bày diagram chuyên nghiệp hơn như: sử dụng đúng icon của vendor/tool, in đậm label mũi tên, và bổ sung legend giải thích màu luồng dữ liệu để người xem (mentor/teammate) có thể nắm bắt nhanh kiến trúc.

**Q4. Initiative**
*Describe 1-2 times you took initiative this week — started a task, suggested an idea, or found information without being asked.*
> 1. **Nghiên cứu chuyên sâu:** Em chủ động đẩy chất lượng bài làm vượt yêu cầu cơ bản bằng cách tự nghiên cứu tài liệu public trên Internet về pricing và kiến trúc để làm phần bằng chứng (evidence) mạnh mẽ và có tính thuyết phục cao hơn.
> 2. **Mở rộng phạm vi giải pháp (Bonus):** Em đã tự tạo thêm file `optional-bonus.md` bao gồm *capacity model, vendor exit-clause analysis, skills-gap plan* và *DR posture* để tăng độ hoàn chỉnh. Đồng thời, em chủ động phát hiện và sửa lại cost model để tránh lỗi tính trùng (double-count) giữa log platform và non-log observability backend.

**Q5. Communication**
*How did you keep your team informed (meetings, messages, shared docs)? Give 1-2 examples.*
> Em liên tục cập nhật tiến độ và kết quả công việc thông qua GitHub, file `README.md` và các file markdown được cấu trúc rõ ràng. 
> Ví dụ, em tích hợp sẵn rubric checklist ngay trong `README.md` để cả nhóm biết bài đã đáp ứng tiêu chí từ A1-A7 ở file nào. Bên cạnh đó, em ghi rõ các evidence trong `evidence-notes.md`, `cost-model.md`, `ADR` và `FINDINGS` để mentor hoặc các bạn trong nhóm có thể tự review trực tiếp được lý do thiết kế, số liệu chi phí, rủi ro và kế hoạch migration một cách tường minh, không cần phải họp giải thích lại nhiều lần.
