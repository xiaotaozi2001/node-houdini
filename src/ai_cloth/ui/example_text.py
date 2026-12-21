"""Display the upstream metrics without changing the underlying report."""


def report_text(report, cache, chinese):
    def number(value, suffix=""):
        if value is None:
            return "—"
        return f"{value:.4f}".rstrip("0").rstrip(".") + suffix

    def title(zh, en):
        return zh if chinese else en

    checks = report["checks"]
    heading = "  |  ".join(
        (
            report["case"],
            str(report["samples"]) + title(" 个采样", " samples"),
            str(report["steps"]) + title(" 步", " steps"),
            f"{report['seconds']:.2f} s",
        )
    )
    depth = report["depth_mm"]
    depth_time = report["depth_time"] if depth else None
    lines = [
        (title("解算点数", "Simulation points"), report["points"]),
        (title("采样帧率", "Sample rate"), number(report["fps"], " fps")),
        (title("时长", "Duration"), number(report["duration"], " s")),
        (title("最大边长比", "Peak edge ratio"), number(report["edge_max"])),
        (title("最大拉伸时刻", "Peak stretch time"), number(report["edge_time"], " s")),
        (
            title("拉伸超过 4 倍的检查次数", "Checks above 4x stretch"),
            f"{report['stretched_checks']} / {checks}",
        ),
        (title("最大穿入深度", "Peak body depth"), number(depth, " mm")),
        (title("最大穿入时刻", "Peak penetration time"), number(depth_time, " s")),
        (
            title("单次查询最多丢弃的候选数", "Peak dropped candidates per query"),
            report["dropped"] if report["dropped"] is not None else "—",
        ),
        (title("缓存目录", "Cache folder"), cache),
    ]
    details = "\n".join(f"{key}    {value}" for key, value in lines)
    details += "\n\n" + title(
        "日志仅覆盖部分时刻，深度为零也可能存在穿插或自交。",
        "Sampled checks can miss penetration and self-intersections even at zero reported depth.",
    )
    return heading, details
