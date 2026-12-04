# Báo cáo công bố orders

Trả lời năm câu R7 bằng kết quả của chính lần chạy đã nộp. Mỗi câu 3–6 câu văn, toàn báo cáo tối đa 2 trang. Nêu số đo hoặc ID, đường dẫn và cơ chế tạo kết quả.

Giữ các tiêu đề và viết câu trả lời ngay dưới dòng nguồn số liệu.

## R1 · Chất lượng và đối soát

Trên dữ liệu tích hợp, từng chiều có bao nhiêu đơn vị lỗi và action nào được áp dụng? Rule nào dùng `WARN` thay cho `HOLD`, và điều gì xảy ra nếu đổi mức? Vì sao Gold so theo nhóm? Dẫn chênh lệch O-1042.

Nguồn số liệu: `results/quality.json` (khóa `integration`), `results/integration.json`, `results/gate.json` (`hold.order_diffs`).

Trên dữ liệu tích hợp (`results/integration.json`), Q01 có 32/4054 đơn vị lỗi và Q02 có 8/2000 (HOLD), Q03 có 9/4252 và Q04 có 27/4252 (QUARANTINE), Q05 có 162/4090 (WARN), còn Q06 có 60/4252, tức đạt 98,59% so với ngưỡng 95%, nên PASS và chỉ kèm cảnh báo nhận trễ. Q05 dùng WARN thay cho HOLD vì dedup đã gộp replay và cách ly các bản ghi xung đột; nâng lên HOLD sẽ chặn cả lô vì 162 khóa trùng dù Silver đã được xử lý đúng. Gold đối soát theo nhóm ngày, vùng và tiền tệ vì sai lệch giữa các nhóm có thể bù trừ khi cộng tổng, ví dụ một vùng thừa 240.000 đồng và vùng khác thiếu 240.000 đồng. Trong ca hold (`results/gate.json`), nhóm NORTH có candidate 700.000 đồng so với Silver 460.000 đồng, đúng bằng chênh lệch của O-1042 (Silver 240.000, candidate 480.000 do seq 42 bị đếm hai lần). Gate vì vậy trả GROUP_MISMATCH và giữ con trỏ gold-prev.

## R2 · Nguồn đối chứng

Chỉ ra một đơn cụ thể bị Q01 bắt nhưng qua Q04. Vì sao validity chưa đủ để bảo đảm accuracy và hệ thật cần nguồn đối chứng gì?

Nguồn số liệu: `results/quarantine.jsonl` (dòng `rule_id` = `Q01`), `data/integration/order_events.jsonl` (đọc dòng theo `raw_ref`), `data/integration/payments_ledger.csv`.

Đơn O-00141, seq 2 (`ingest_id` `orders:0:816`, `data/integration/order_events.jsonl#L817`) ghi 261.500 VND, còn `data/integration/payments_ledger.csv` ghi 261.000 VND cho cùng khóa, nên bị cách ly với `rule_id` Q01 trong `results/quarantine.jsonl`. Q04 cho qua vì 261.500 là số nguyên không âm và paid thuộc miền hợp lệ. Kiểu và miền giá trị chỉ kiểm tra tính hợp lệ. Q01 phát hiện số tiền lệch 500 đồng khi so cùng order_id và source_seq với sổ thanh toán. Trong hệ thống thật, dùng ledger đã đối soát làm nguồn chuẩn nội bộ, dùng dữ liệu cổng thanh toán để xác minh giao dịch và sao kê ngân hàng để xác minh khoản thực nhận.

## R3 · Hợp đồng và RACI

Giải thích ba kết quả bằng reason trong JUnit. Đề xuất version, thời gian giữ song song hai cột và người duyệt khi đổi `status` sang `order_status`. Ghi một dòng RACI từ ownership, có đúng một A. Nếu làm S2, đối chiếu với datacontract-cli.

Nguồn số liệu: `results/ci/results.xml`, `results/ci/summary.json`, `contracts/ownership.yaml`.

Trong `results/ci/results.xml`, candidate 1.5.0 đổi `status` thành `order_status` bị chặn với `BREAKING_REQUIRES_MAJOR` vì đổi tên tạo hai thay đổi phá tương thích mà chỉ tăng minor, candidate 2.0.0 chưa có phê duyệt khớp phiên bản và SHA-256 bị chặn với `MISSING_CONSUMER_APPROVAL`, còn candidate 2.0.0 đã đủ phê duyệt, migration khớp và fixture đạt nhận `MIGRATION_VERIFIED`. Tăng từ 1.4.0 lên 2.0.0 vì bỏ tên cột status làm hỏng các consumer còn đọc tên cũ. Đề xuất giữ hai tên trong một chu kỳ phát hành đủ để cả ba consumer chạy thử, rồi gỡ tên cũ sau khi cả ba xác nhận đã chuyển, CI nhận đủ phê duyệt và fixture migration đạt. Dòng RACI từ `contracts/ownership.yaml`: A orders_owner · R orders_steward, platform_custodian · C privacy_officer, revenue_dashboard, cancel_training_set, orders_agent; orders_owner chịu trách nhiệm cuối cùng và CI yêu cầu phê duyệt của cả ba consumer.

## R4 · Lineage và độ phủ

Nêu run ID thật của `normalize_orders` và đường tới `serving.orders_agent/order_status`. Coverage 2/3 cho phép kết luận gì về view và cần sự kiện nào để xác nhận?

Nguồn số liệu: `results/lineage/deck/events.jsonl`, `results/lineage/deck/impact.json`, `results/lineage/full/impact.json`.

Run `normalize_orders` có run ID `7924f02e-8cad-5692-bb04-7b3993fccb16`, cũng là `_ol_run_id` trên Silver, và đường tới view là `source.orders/status` → `bronze.order_events/after.status` → `silver.orders/status` → `serving.orders_agent/order_status` (`results/lineage/deck/events.jsonl`, `results/lineage/deck/impact.json`). Ca deck thiếu cạnh source.orders/status → bronze.order_events/after.status. Vì vậy, từ `source.orders/status` view chỉ ở mức `POSSIBLE_IMPACT`, còn từ `bronze.order_events/after.status` đã là `CONFIRMED_IMPACT` vì hai cạnh phía sau đã quan sát được (`results/lineage/deck/impact.json`); ca full đạt 3/3 và xác nhận toàn đường (`results/lineage/full/impact.json`). Sự kiện COMPLETE của job ingest_orders mang cạnh này trong facet columnLineage, nâng độ phủ từ 2/3 lên 3/3. Kết luận chắc chắn khi thiếu cạnh có thể khiến đội điều tra quy sai nguồn hoặc yêu cầu consumer thay đổi dựa trên một đường phụ thuộc chưa được xác nhận.

## R5 · Quyền đọc và lưu giữ

Đối chiếu một allow và một deny theo request ID. Nêu một ca detector báo nhầm hoặc bỏ sót, hoặc ghi rõ kết quả quan sát nếu không có lỗi. Nhãn hợp đồng bảo vệ gì khi detector bỏ sót? Dựa trên Luật 91/2025/QH15 và Nghị định 356/2025/NĐ-CP, trường nào cần bảo vệ, view đáp ứng đến đâu và đề xuất giữ quarantine bao lâu? Dẫn điều khoản theo [LEGAL_NOTES](../docs/LEGAL_NOTES.md).

Nguồn số liệu: `results/audit.jsonl`, `results/access.json`, `results/pii.json` (`errors`), `docs/LEGAL_NOTES.md`.

req-01 (agent_north, NORTH) nhận `ALLOW_REGION` và trả một dòng có email đã che thành `n***@orders.invalid` và số điện thoại trong ghi chú thành `[PHONE]`, còn req-03 (agent_north xin vùng SOUTH) nhận `REGION_DENIED` với 0 lượt SQL (`results/audit.jsonl`, `results/access.json`). Detector đạt TP=78, FP=0, FN=0 trên bộ dữ liệu công khai (`results/pii.json`), nên không quan sát thấy ca báo nhầm hay bỏ sót. Nhãn restricted mô tả chính sách, còn quyền chỉ đọc qua view và danh sách cột của view chặn cột CCCD gốc ngay cả khi detector bỏ sót, nhưng nếu CCCD nằm trong delivery_note và bộ che cũng bỏ sót thì dữ liệu vẫn có thể lộ. Họ tên, số điện thoại và số định danh thuộc danh mục dữ liệu cá nhân cơ bản theo Nghị định 356/2025/NĐ-CP Điều 3 khoản 1, 7 và 11, còn email và customer_id cần bảo vệ vì liên kết được với người cụ thể; view chỉ công bố order_id, region, order_status, amount_vnd, email đã che và ghi chú đã thay span. Đề xuất giữ quarantine 30 ngày, đủ để điều tra, đối soát và phát lại, rồi xóa an toàn khi hoàn thành mục đích, theo Điều 3 khoản 4 (thời gian lưu phù hợp với mục đích) và Điều 14 khoản 1, 3 (căn cứ và cách xóa, hủy an toàn) Luật 91/2025/QH15 ([toàn văn](https://congbao.cdnchinhphu.vn/CongBaoCP/VanBan/2025/6/45578/57730-1-2025971-97291-2025-qh15.pdf)). Câu hỏi gửi Pháp chế nếu áp dụng cho dữ liệu thật: “Căn cứ nào cho phép lưu bản ghi quarantine để đối soát và phát lại, và trường hợp nào buộc phải giữ lâu hơn?”
