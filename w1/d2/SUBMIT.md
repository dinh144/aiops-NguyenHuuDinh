# Assignment W1-D2: Log Mining + Parsing + Anomaly từ Log

## 1. Screenshots
**Anomaly Detection Plot**
![Anomaly Plot](results/anomaly_plot.png)

## 2. Logs
### Tuning Drain3
Thử nghiệm với các giá trị `drain_sim_th` khác nhau trên dataset BGL_2k.log:
- `sim_th = 0.3` -> 73 templates
- `sim_th = 0.5` -> 151 templates
- `sim_th = 0.7` -> 1459 templates

Nhận xét: Giá trị `0.5` cho ra số lượng template hợp lý (151 templates). Giá trị `0.3` gộp quá nhiều log khác nhau, trong khi `0.7` phân tách quá nhiều dẫn đến số lượng template quá lớn.

### Drain3 Output (Top-10 Templates)
Các template xuất hiện nhiều nhất:
```csv
template_id,template,count
"2","- <*> 2005.07.09 <*> <*> <*> RAS KERNEL INFO generating <*>",179
"5","- <*> <*> <*> <*> <*> RAS KERNEL INFO <*> double-hummer alignment exceptions",106
"6","- <*> <*> <*> <*> <*> RAS KERNEL INFO CE sym <*> at <*> mask <*>",91
"8","- <*> 2005.07.13 <*> <*> <*> RAS KERNEL INFO generating <*>",86
"9","- <*> <*> <*> <*> <*> RAS KERNEL INFO <*> floating point alignment exceptions",84
"11","- <*> <*> <*> <*> <*> RAS KERNEL INFO <*> tree receiver <*> in unrecoverable error state",67
"12","- <*> 2005.07.03 <*> <*> <*> RAS KERNEL INFO generating <*>",64
"14","- <*> 2005.07.14 <*> <*> <*> RAS KERNEL INFO generating <*>",63
"15","- <*> 2005.07.11 <*> <*> <*> RAS KERNEL INFO generating <*>",61
"16","- <*> <*> <*> <*> <*> RAS KERNEL INFO instruction cache parity error corrected",51
```

## 3. Reflection
- **Drain3 parse tốt không**: Drain3 parse rất tốt và hiệu quả, hoạt động nhanh. Các template trích xuất khá chính xác giữ lại phần nội dung quan trọng và che giấu đi các tham số biến đổi bằng `<*>`.
- **Template nào cho insight**: Các template như "instruction cache parity error corrected" hoặc "tree receiver in unrecoverable error state" cung cấp insight rất tốt về việc có những lỗi phần cứng hay network cụ thể xảy ra trên supercomputer.
- **Metric vs Log**: Metric chỉ cung cấp thông tin "cái gì" đang bị lỗi (ví dụ: CPU spike, request fail). Log cung cấp thông tin "tại sao" (ví dụ: fail do "connection timeout" hay do "unrecoverable error state").

---

## 4. Knowledge Check

**1. Giải thích Drain3 parse tree hoạt động thế nào (vẽ sơ đồ đơn giản)**
Drain3 hoạt động dựa trên cây phân tích cú pháp (parse tree) có độ sâu cố định. Tại mỗi level của cây, nó sử dụng một luật heuristics để quyết định nhánh tiếp theo:
- **Level 1 (Root -> Length):** Nhóm các log theo số lượng từ (ví dụ: Log có 10 từ đi vào một nhánh, 12 từ đi vào nhánh khác).
- **Level 2 (Length -> First Token):** Nhóm các log theo từ đầu tiên (thường là Log Level: INFO, ERROR, WARN).
- **Level 3+ (Token -> Similarity):** So sánh similarity giữa log line và các templates đã có ở lá (leaf). Nếu độ tương đồng >= ngưỡng (similarity threshold), log được gộp vào template hiện tại. Ngược lại, một template mới sẽ được tạo ra.

*Sơ đồ:*
```
Root
 ├── Length = 10
 │    ├── "ERROR"
 │    │    └── Template 1: "Database connection failed at <*>"
 │    └── "INFO"
 │         └── Template 2: "User <*> logged in successfully"
 ├── Length = 8
 ...
```

**2. Tại sao cần log parsing thay vì grep — cho ví dụ cụ thể**
- **Grep** dựa trên string matching. Khi một lỗi xảy ra với các tham số khác nhau (IP, Timestamp, ID), `grep` sẽ trả về hàng nghìn dòng khiến việc tìm ra xu hướng hay đếm tần suất trở nên rất khó. Không thể biết được chính xác loại sự kiện nào đang tăng vọt.
- **Log Parsing** giải quyết vấn đề bằng cách gộp tất cả các biến thể vào chung một khuôn mẫu (template). 
  - *Ví dụ:* `grep "timeout"` có thể tìm được `timeout at 10.0.0.1` và `timeout at 10.0.0.2`. Log parsing gom chúng thành `timeout at <*>` để ta biết được tổng cộng có 1000 lỗi timeout chung chung chứ không phải chia rải rác từng IP.

**3. Template count time series là gì, tại sao dùng nó để detect anomaly**
- **Template count time series** là quá trình đếm số lượng xuất hiện của mỗi "template" trong từng cửa sổ thời gian (window) và biểu diễn nó thành một time series.
- Dùng nó để detect anomaly bởi vì nó chuyển đổi dữ liệu phi cấu trúc (log text) thành dữ liệu cấu trúc dạng số học. Nhờ đó, ta có thể áp dụng các thuật toán như 3-sigma hay Isolation Forest tương tự như làm với CPU, RAM để phát hiện sự tăng đột biến của một loại lỗi.

**4. New template detection: tại sao template mới là signal quan trọng**
Khi hệ thống chạy ổn định, các sự kiện log thường lặp đi lặp lại. Một **template mới xuất hiện** đồng nghĩa với một sự kiện chưa từng xảy ra trong khoảng thời gian train. Đây là signal quan trọng nhất cho thấy:
- Một lỗi mới (bug trong code mới deploy).
- Lỗi bảo mật hoặc hành vi tấn công mạng chưa từng thấy.
- Sự thay đổi lớn trong cấu hình.

**5. Metric cho biết gì, log cho biết gì, kết hợp 2 cái thì được gì**
- **Metric** cho biết **"cái gì"** đang có vấn đề (vd: Error rate tăng mạnh lúc 10h).
- **Log** cho biết **"tại sao"** lại có vấn đề (vd: Từ 10h xuất hiện nhiều log "DB connection refused").
- **Kết hợp 2 cái (Cross-signal Analysis)**: Khi Metric báo có biến động, ta tìm khung thời gian đó, filter và parse Log để tìm ra loại template nào đang tăng đột biến cùng lúc. Kết quả là ta có thể nhanh chóng thu hẹp phạm vi và tìm ra **root cause (nguyên nhân gốc rễ)** chỉ trong vài phút thay vì đọc hàng triệu dòng log bằng mắt.

---

## 5. Phase 4 Challenge: BGL vs HDFS
Khi chạy thử `log_analyzer.py` trên 2 dataset với cùng số lượng 2000 dòng log:
- **BGL_2k.log**: Có tổng cộng **151 template unique**.
- **HDFS_2k.log**: Chỉ có **21 template unique**.

**Giải thích tại sao BGL lại có nhiều template hơn HDFS rất nhiều:**
- **BGL** là log từ một hệ thống Supercomputer. Hệ thống này bao gồm rất nhiều thành phần cứng (phân bổ theo Node, Rack, Card mạng, vv..) và các thành phần phần mềm phức tạp (OS Kernel, RAS, etc.) nên log sinh ra vô cùng đa dạng (từ lỗi cache, parity, connection, disk,...). Do đó Drain3 sinh ra nhiều template hơn để bắt các loại sự kiện khác nhau.
- **HDFS** là log từ một distributed file system. Kiến trúc của HDFS chủ yếu xoay quanh DataNode và NameNode với các thao tác lặp đi lặp lại rất chuẩn mực (Receiving block, Terminating packet, Deleting block...). Do đó, dù có hàng ngàn dòng log, chúng chỉ tập trung vào khoảng vài chục định dạng (template) cơ bản.

---

## 6. Bonus Tasks
Đã thực hiện script `bonus.py` với các nội dung sau:
**Bonus 1 & 2: Parse log ứng dụng thực tế (Nginx) & So sánh Structured JSON vs Unstructured Plain Text**
- Đã tạo ra 100 dòng Nginx log ảo định dạng Plain Text và JSON.
- **Kết quả khi chạy Drain3**:
  - *Unstructured*: Drain3 gom nhóm cực tốt thành 1 template chuẩn: `<*> - - <*> +0700] "GET <*> HTTP/1.1" <*> <*>`
  - *Structured (JSON)*: Drain3 gom thành template `{"ip": <*> "time": <*> +0700", "method": "GET", "url": <*> "status": <*> "bytes": <*>`
- **Nhận xét**: Đối với Log JSON có sẵn cấu trúc field, việc đưa qua một Parser chuyên biệt cho chuỗi văn bản như Drain3 là không cần thiết, đôi khi Drain3 có thể lỡ thay thế (`<*>`) luôn cả một số key cấu trúc nếu JSON phức tạp. Nếu có log JSON (Structured) thì nên parse bằng hàm `json.loads` và phân tích thẳng trên các fields.

**Bonus 3: Viết regex parser và so sánh với Drain3**
- Đã viết regex để trích xuất IP, time, method, url, status, bytes. Tỷ lệ khớp là 100%.
- **Ưu điểm của Regex**: Trích xuất chính xác 100% các giá trị (thậm chí bóc tách thành các cột Dataframe rõ ràng) nếu ta biết chắc chắn định dạng của log.
- **Khuyết điểm so với Drain3**: Phải bảo trì bằng tay. Nếu ngày mai Nginx đổi sang format của Apache, hay Dev đổi code sinh log, Regex sẽ bị gãy và phải sửa lại. Trong khi đó, **Drain3 tự động học** và sinh ra template mới thích ứng được với định dạng thay đổi mà không cần lập trình viên can thiệp.
