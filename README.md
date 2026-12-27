# resetguard-lab

Mô hình exact nhỏ của **chuẩn bị reset ngữ cảnh trước khi có nhu cầu**
(preparing context resets ahead of demand) cho policy điều hướng
streaming trên thiết bị: mỗi quyết định có ngân sách thời gian cố định,
nhưng khi phải dựng lại ngữ cảnh giới hạn (reset) thì quyết định đó bị
đứng hình. Lấy cảm hứng từ abstract của *ResetGuard: Preparing Context
Resets Ahead of Demand in On-Device Streaming Vision-Language Navigation*
(arXiv:2612.38133, nộp 23/12/2026).

Lab này **không tái lập** hệ thống, checkpoint hay số liệu của bài báo
(chỉ đọc abstract). Nó hình thức hoá chính cơ chế trong số học hữu tỉ
exact (`Fraction`, thư viện chuẩn thuần):

- **Worker đơn, thời gian rời rạc**: chu kỳ quyết định `period` tick,
  quyết định trực tiếp tốn `live` tick, còn `slack = period - live`
  tick rảnh mỗi chu kỳ. Reset cần `reset` block dựng lại (1 tick/block).
- **Exact lifecycle**: tái dùng đặc trưng thị giác theo danh tính quan
  sát, tiết kiệm `exact_reuse` block; phần còn lại là `remaining`.
- **Early lifecycle**: dùng tick slack của các chu kỳ trước reset để
  chuẩn bị trước prefix xác định trong KV state tương lai tách biệt;
  chuẩn bị nối lại được giữa các block; **chỉ kế hoạch hoàn chỉnh khớp
  yêu cầu reset mới được kích hoạt** (all-or-nothing). Lab đối chiếu
  thêm ngữ nghĩa phản thực "partial credit" (block đã chuẩn bị được
  tính công) để đo cái giá của ngưỡng kích hoạt.
- **Bất định**: dự đoán khớp yêu cầu với xác suất `q`; nếu mỗi chu kỳ
  yêu cầu đổi với hazard `p` thì dự đoán trước `lead` chu kỳ khớp với
  `q = (1-p)^lead`. Chi phí = phạt trễ + phạt vượt deadline theo tick
  + chi phí chuẩn bị theo tick.
- **Chính sách**: full recompute, Exact-only, Early lead cố định, DP
  tối ưu lịch chuẩn bị (state: chu kỳ còn lại × block đã chuẩn bị, đổi
  yêu cầu xoá phần đã chuẩn bị, được "vay" tick của quyết định trực
  tiếp và trả giá trễ), và phân bổ một quỹ slack cho hai reset cạnh
  tranh.

Instance chính: `period=8, live=5, slack=3, reset=18, exact_reuse=6`,
nên `remaining=12` và cần lead đúng 4 chu kỳ slack để hoàn chỉnh kế
hoạch. Phạt trễ 10, phạt vượt 1/tick, chi phí chuẩn bị 1/4/tick.

## Chạy

```bash
python3 -m unittest discover -s tests   # 26 test
python3 -m benchmarks.run               # 10 bảng exact (<1 giây)
```

## Phát hiện chính (exact, trong mô hình này)

1. **Đạt ngân sách trung bình mà vẫn đứng hình ở đuôi.** Instance
   chính: full recompute latency 23, Exact-only 17, Early hoàn chỉnh +
   khớp 5 (deadline 8). Nhưng trung bình trên chu kỳ 8 quyết định của
   Exact-only chỉ 6,5 ≤ 8 — ngân sách trung bình đạt, quyết định reset
   vẫn trễ 9 tick. Trung bình là thước đo sai cho cơ chế này; cái cần
   đo là latency của chu kỳ reset.
2. **Kích hoạt all-or-nothing tạo vách đứng, không phải dốc.** Lead
   0–3 (chuẩn bị 0/3/6/9 trong 12 block) cho latency đúng 17 như
   Exact-only, phần đã chuẩn bị lãng phí toàn bộ kể cả khi dự đoán
   khớp (lead 3 phí 9 tick vô ích); lead 4 nhảy thẳng xuống 5. Với
   partial credit, latency giảm đều 17→14→11→8→5. Census 648 kịch
   bản: lead thiếu đúng một chu kỳ so với mức hoàn chỉnh tệ hơn
   Exact-only một cách nghiêm ngặt ở 519/648 (80,09%) — chuẩn bị
   "gần đủ" là lựa chọn tệ nhất, tệ hơn không chuẩn bị.
3. **Ngưỡng khớp q\* thấp nhưng không bằng 0.** Lead 4 tốn 12 tick
   chuẩn bị (chi phí 3) để đổi lấy mức giảm chi phí 19 khi khớp, nên
   Early thắng Exact-only iff `q > 3/19 ≈ 0,158`. Ở q=1/2 chi phí kỳ
   vọng 12,5 so 19 của Exact-only, lãng phí kỳ vọng 6 tick; q=0 chi
   phí 22 — chuẩn bị sai dự đoán còn tệ hơn không chuẩn bị.
4. **Lead tối ưu là lead hoàn chỉnh tối thiểu, không dài hơn.** Dưới
   hazard đổi yêu cầu, lead dài hơn chỉ làm dự đoán cũ hơn mà không
   thêm năng lực (kế hoạch đã cạn nhu cầu): hazard 1/10, lead 4 chi
   phí 9,5341, lead 8 chi phí 13,8211. Hazard đủ cao thì bỏ hẳn
   Early: hazard 1/2, lead tối ưu là 0 (chi phí 19 so 20,8125 của
   lead 4). Census 648 kịch bản: Early lead tốt nhất thắng Exact-only
   nghiêm ngặt ở 444/648 (68,52%).
5. **DP thắng mọi lead cố định vì nó khởi động lại được.** Trong cùng
   thế giới hazard (đổi yêu cầu xoá phần đã chuẩn bị), DP tối ưu
   horizon 8: hazard 1/20 → 6,3068; 1/10 → 9,1134; 1/5 → 13,4316;
   1/3 → 17,0525; đều dưới lead cố định tốt nhất (6,5244 / 9,5341 /
   14,2176 / 18,2469). Lead cố định bắt đầu quá sớm thì phí tick vào
   dự đoán sẽ bị xoá; bắt đầu đúng lúc thì một lần đổi yêu cầu là
   không kịp dựng lại. DP cân hai rủi ro đó theo từng state.
6. **Vay tick của quyết định trực tiếp có thể đáng.** Horizon chỉ 3
   chu kỳ (slack tổng 9 < 12) thì không vay = Exact-only (19); cho
   vay tối đa 3 tick/chu kỳ, DP đạt 15,889 — hy sinh một quyết định
   trực tiếp trễ để cứu quyết định reset, vì phạt trễ của reset kèm
   9 tick vượt đắt hơn một lần trễ đơn.
7. **Exact reuse và Early là bổ sung qua ngưỡng, không cộng tuyến
   tính.** Lead cần thiết giảm theo bậc thang theo exact_reuse
   (0→6, 3→5, 6→4, 9→3, 12→2, 15→1, 18→0); với lead cố định, reuse
   cần thiết là `reset - lead*slack`. Slack là tài nguyên quyết định:
   live 5→7 (slack 3→1) đẩy lead cần từ 4 lên 12; slack 0 thì Early
   bất khả thi bất kể lead.
8. **Độ hạt block và overhead nối lại phân mảnh slack.** Block nguyên
   tử kích thước 2 trong slack 3 chỉ dùng được 2 tick/chu kỳ (lead
   4→6); block 4 > slack 3 thì chuẩn bị bất khả thi dù tổng slack đủ.
   Overhead nối lại 1/2/3 tick mỗi chu kỳ đẩy lead cần 4→6→12→bất
   khả thi. Chi phí kích hoạt cũng có ngưỡng: activation ≤3 còn kịp
   deadline, ≥4 thì Early hoàn chỉnh vẫn trễ.
9. **Hai reset một quỹ slack: chia đều có thể kích hoạt được 0.**
   Quỹ 12, hai reset cần 8+8: chia đều 6/6 kích hoạt 0, tập trung
   8/0 kích hoạt 1. Census 3.600 bộ (quỹ, nhu cầu A, nhu cầu B): chia
   đều tệ hơn nghiêm ngặt ở 1.078 (29,94%). Dưới kích hoạt
   all-or-nothing, phân bổ phải nghĩ theo ngưỡng hoàn chỉnh, không
   theo công bằng tỉ lệ.

## Giới hạn

Mô hình tick nguyên, một worker, chi phí tuyến tính; không có mô hình
chất lượng hành động, không có tương quan giữa đổi yêu cầu và nội dung
prefix, Exact reuse là hằng số cho trước chứ không suy từ chồng lấp
quan sát thật. Mọi con số là của mô hình này, không phải của bài báo.

## English summary

An exact, standard-library-only toy model of preparing a context reset
ahead of demand (inspired by the ResetGuard abstract, arXiv:2612.38133;
the paper's system and numbers are not reproduced). One worker, discrete
ticks, Exact identity reuse, Early preparation in slack ticks, and
all-or-nothing activation of a complete matching plan, all in
`Fraction` arithmetic. Findings: meeting the average decision budget
still stalls at the reset tail; all-or-nothing activation makes
"almost prepared" strictly worse than not preparing (519/648 census
scenarios); the match-probability threshold is q > 3/19 in the canonical
instance; the optimal lead is the minimum completing lead, and high
change hazard abandons Early entirely; an exact DP scheduler beats every
fixed lead by restarting after request changes; borrowing ticks from
live decisions can pay; block granularity and resume overhead fragment
slack; and splitting one slack pool evenly between two resets can
activate neither (1078/3600 census cases).
