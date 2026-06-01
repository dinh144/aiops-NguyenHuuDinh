# Bao cao Bai tap Tuan 1 - Day A: Metric Anomaly Detection
Nguyen Huu Dinh  
Repo: aiops-NguyenHuuDinh  

---

## 1. Bieu do ket qua phat hien loi cua cac mo hinh (3-Way Comparison)

Bieu do so sanh ket qua phat hien bât thương cua ba phuong phap duoc trien khai: STL Decomposition + 3-Sigma, EWMA (phan lam them) va isolation forest so voi khoang loi thưc tê (Ground Truth) to màu do nhat tren nền nhiêt do.

![Bieu do ket qua phat hien bât thương](detector_comparison.png)

### Bang tong hop hiêu năng do đac tu nhan Ground Truth:

| Mo hinh phat hien | Tham so / Ngương | Precison | Recal | f1-score | So diem bât thương phat hiên |
| :--- | :--- | :--- | :--- | :--- | :--- |
| STL + 3-Sigma | period = 24, threshold = 3.0 | 17.13% | 4.27% | 0.0684 | 181 diem |
| EWMA (Bonus) | alpha = 0.1, threshold = 1.5 | 16.94% | 20.11% | 0.1839 | 863 diem |
| isolation forest (Tot nhat) | contamiantion = 0.10 | 32.32% | 32.37% | 0.3235 | 727 diem |

---

## 2. Nhat ky chay thu nghiem tinh chinh tham so (Tuning Log)

Doi voi mo hinh isolation forest, qua trinh tinh chinh tham so contamiantion (ty le di thương mong muon) duoc thuc hien qua 4 muc khac nhau de tim ra cau hinh ok nhat:

```text
Contamination = 0.01 -> Precision: 79.45%, Recall: 7.99%, F1-Score: 0.1452
Contamination = 0.02 -> Precision: 66.44%, Recall: 13.36%, F1-Score: 0.2225
Contamination = 0.05 -> Precision: 43.96%, Recall: 22.04%, F1-Score: 0.2936
Contamination = 0.10 -> Precision: 32.32%, Recall: 32.37%, F1-Score: 0.3235
```

Kêt quả tinh chinh cho thay la khi tang contamiantion tu 0.01 len 0.10, cai recal tang rat manh tu 7.99% len 32.37%, giup bat duoc nhieu diem loi hon. Mac du precison bi giam tu 79.45% xuong 32.32% do mo hinh nhan nhieu canh bao gia, nhung f1-score dat tot nhat la 0.3235 o contamiantion = 0.10. Trong van hanh AIOps thi uu tien recal cao de khong sot loi la dung đan.

---

## 3. Thong tin file mo hinh da luu (Model Artifacts)

Mo hinh isolation forest ngon nhat sau khi train da duoc luu lai duoi dang file joblib de sau nay dem di dung cho production:
*   Duong dan file: isolation_forest_model.joblib
*   Dung luong: khoang 255 KB (nhe hon muc 1MB cua bai tap yeu cau)
*   Code load lai mo hinh:
    ```python
    import joblib
    model = joblib.load("isolation_forest_model.joblib")
    ```

---

## 4. Phan tich chi tiet va Phan bien (Reflection)

### Du lieu bai tap thuoc loai gi?
Qua EDA ban dau, du lieu nhiêt do phong nay co may đac trưng nhu sau:
*   Phan phoi: du liêu phan phoi gan nhu doi xung quanh trung binh vi skewness = -0.39 (nằm trong khoang gaussian chuẩn).
*   Chu ki: do thi ACF cho thay tinh chu kì ngay rat manh, cu lap lai moi 24 tiêng.
*   Dang loi: Sư cô cua dieu hoa o day la loi trang thai keo dai (Sustained anomaly) lien tuc nhieu tuan lien chu khong phai loi spike nhon roi thoi.

### Ly do lua chon cac phuong phap
*   Dung STL Decomposition + 3-Sigma vi du lieu co chu kì ngay manh. STL giup tach phan chu kì ra de quet loi tren phan du (resdiual) khong bi nhầm ngay voi dem.
*   Dung them EWMA (alpha = 0.1) vi day la thuât toan loc muot nhay voi loi drift base line cham ma tinh toan lai sieu nhe.
*   Dung isolation forest vi no ket hop duoc nhieu thuoc tinh (multivariate), rat hop cho loi keo dai nho vao may cai feature context tu thoi gian tao them.

### So sanh hiêu năng giua cac mo hinh va Trade-off
*   Chay thuc te ra kêt quả lam kha bat ngo vi mo hinh thong ke STL + 3-Sigma hiêu năng rat kem (Recal co 4.27%, F1 thi 0.0684). Nghi ki thi moi thay vi STL thich ung base line manh qua. Nhiet do giam sau 2 tuan lam bo loc Loess tu hieu day la xu huong binh thuong moi, khien resdiual troi ve dai an toan sau 1-2 ngay thoi nen bi lot luoi gan het.
*   Mo hinh EWMA (alpha = 0.1) chay ngon hon nhieu khi recal dat 20.11% (gap 5 lan STL). Vi alpha = 0.1 nho nen nho base line cũ lau, troi theo loi cham nen bao loi ben bi hon.
*   Mo hinh isolation forest kêt quả cao nhat voi f1-score 0.3235 (recal 32.37%). Nho tao dăc trưng context (lag va rolling mean 96 tieng), mo hinh biet bi lech so voi 4 ngay truoc nen de dang co lap duoc.
*   Ve trade-off: muon recal cao de bat het loi thi phai chiu precison thap (nhieu canh bao gia). Trong AIOps thi uu tien recal cao vi lot loi (outage gay out SLA) dat hon nhieu so voi oncall check canh bao gia.

### Lua chon thiet ke he thong tren Production
Kien truc tot nhat cho production thuc te la lai (hybrid):
*   Tang 1 (Streaming Filter): Dung thong ke nhe nhu EWMA hoac Rolling Z-Score de loc cuc nhanh loi spike nho voi chi phi sieu thap.
*   Tang 2 (Batch Checker): Dinh ki chay isolation forest (nhu moi 5-10 phut) tren feature context de quet loi drift cham va loi keo dai ma tang 1 bi lot luoi.

---

## 5. Phan lam them (Bonus): Trien khai EWMA va So sanh

Thuât toan EWMA duoc code them voi alpha = 0.1 va nguong toan cuc la 1.5. Chay ra Recal = 20.11%, thay rang EWMA la lua chon rat ngon neu he thong can hiêu năng tam trung ma chi phi tinh toan sieu nhe (sieu hop cho Edge/IoT hoac streaming lon).
