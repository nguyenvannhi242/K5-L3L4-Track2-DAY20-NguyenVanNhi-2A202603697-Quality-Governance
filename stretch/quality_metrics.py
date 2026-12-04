"""S13: xuất kết quả chất lượng thành metric Prometheus (Track 5 / Module 6: Prometheus + Grafana).

Job batch không sống đủ lâu để Prometheus scrape, nên mẫu chuẩn là đẩy lên Pushgateway
rồi Prometheus scrape Pushgateway với honor_labels: true. Bài này viết định dạng text exposition
bằng tay để hiểu nó; khi làm thật có thể dùng prometheus-client (CollectorRegistry + push_to_gateway).
"""
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from lib.clock import parse_utc

ACTION_LEVEL = {"PASS": 0, "WARN": 1, "QUARANTINE": 2, "HOLD": 3}


def render_metrics(rules: list, batch_action: str, finished_at: str) -> str:
    """Nhận kết quả luật [{"rule_id", "dimension", "pass_rate" (0–100 hoặc None), "eligible_count"}],
    hành động của batch (PASS/WARN/QUARANTINE/HOLD) và mốc kết thúc UTC "...Z".
    Trả văn bản text exposition 0.0.4, mỗi họ metric có dòng # HELP và # TYPE gauge:
    - n20_quality_rule_pass_ratio{dimension,rule_id}: pass_rate / 100, làm tròn 4 chữ số.
      Luật có pass_rate None (không có hàng đủ điều kiện) thì bỏ qua, không phát NaN.
    - n20_quality_rule_eligible_rows{dimension,rule_id}: eligible_count (mọi luật).
    - n20_quality_batch_action_level: theo ACTION_LEVEL.
    - n20_quality_last_success_timestamp_seconds: epoch giây của finished_at, chỉ khi batch PASS hoặc WARN.
    Nhãn sắp theo tên; giá trị nhãn thoát \\ thành \\\\, " thành \\" và xuống dòng thành \\n.
    Mẫu trong cùng họ sắp theo rule_id. Văn bản kết thúc bằng một ký tự xuống dòng.
    """
    if batch_action not in ACTION_LEVEL:
        raise ValueError(f"Hành động batch lạ: {batch_action}")

    def escape(value):
        return str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")

    def labels(rule):
        pairs = sorted({"dimension": rule["dimension"], "rule_id": rule["rule_id"]}.items())
        return "{" + ",".join(f'{key}="{escape(value)}"' for key, value in pairs) + "}"

    def family(name, help_text):
        return [f"# HELP {name} {help_text}", f"# TYPE {name} gauge"]

    ordered = sorted(rules, key=lambda rule: rule["rule_id"])
    lines = family("n20_quality_rule_pass_ratio", "Share of eligible units that passed the rule (0-1).")
    for rule in ordered:
        if rule["pass_rate"] is not None:
            lines.append(f"n20_quality_rule_pass_ratio{labels(rule)} {round(rule['pass_rate'] / 100, 4)}")
    lines += family("n20_quality_rule_eligible_rows", "Number of eligible units for the rule.")
    for rule in ordered:
        lines.append(f"n20_quality_rule_eligible_rows{labels(rule)} {rule['eligible_count']}")
    lines += family("n20_quality_batch_action_level", "Batch action: 0 PASS, 1 WARN, 2 QUARANTINE, 3 HOLD.")
    lines.append(f"n20_quality_batch_action_level {ACTION_LEVEL[batch_action]}")
    if batch_action in ("PASS", "WARN"):
        lines += family("n20_quality_last_success_timestamp_seconds",
                        "Unix time of the last batch that finished with PASS or WARN.")
        lines.append(f"n20_quality_last_success_timestamp_seconds {int(parse_utc(finished_at).timestamp())}")
    return "\n".join(lines) + "\n"


def push_metrics(text: str, gateway_url: str, job: str = "n20_quality") -> int:
    """Tùy chọn, cần Pushgateway (compose profile obs). Gửi PUT {gateway_url}/metrics/job/{job}
    với Content-Type "text/plain; version=0.0.4". Trả mã HTTP. Chỉ chạy với địa chỉ 127.0.0.1.
    """
    if urlparse(gateway_url).hostname != "127.0.0.1":
        raise ValueError("Chỉ đẩy metric tới 127.0.0.1")
    request = Request(f"{gateway_url.rstrip('/')}/metrics/job/{job}", data=text.encode("utf-8"),
                      method="PUT", headers={"Content-Type": "text/plain; version=0.0.4"})
    with urlopen(request, timeout=10) as response:
        return response.status
