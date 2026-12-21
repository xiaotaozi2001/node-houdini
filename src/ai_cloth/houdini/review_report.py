"""Recheck the entire requested grid before showing or exporting a delivery verdict."""

import json
from datetime import datetime, timezone
from pathlib import Path

import hou


def review_status(row):
    return "issues" if any(row[k] for k in REVIEW_KEYS) else "clear"


def review_report(node):
    settings = review_settings(node)
    times = review_times(settings)
    rows, missing, affected = [], [], []
    reason = "Scan Range first"
    if node.isBypassed():
        raise hou.NodeError("Inspect is bypassed. Select an active inspection node.")
    try:
        bank, h = review_header(node)
    except hou.NodeError as exc:
        bank, h = None, None
        reason = str(exc)
    with hou.InterruptableOperation(
        "Verify review range", open_interrupt_dialog=True
    ) as op:
        for i, t in enumerate(times):
            if h is None:
                missing.append(dict(time=float(t), reason=reason))
            else:
                try:
                    row = review_sample(node, bank, h, i, t)
                except hou.OperationInterrupted:
                    raise
                except (hou.Error, ValueError) as exc:
                    missing.append(dict(time=float(t), reason=str(exc)))
                else:
                    rows.append(row)
                    if review_status(row) == "issues":
                        affected.append(float(t))
            op.updateProgress((i + 1) / len(times))
    if review_settings(node) != settings:
        raise hou.NodeError("Review settings changed while verifying. Check again.")
    return dict(
        checked=len(rows),
        requested=len(times),
        missing=missing,
        issues=affected,
        passed=not missing and not affected,
        settings=settings,
        rows=rows,
        layout=h["layout"] if h else None,
        cache=bank.attribValue("checksum") if bank else None,
        reviewed_utc=datetime.now(timezone.utc).isoformat(),
        note=node.evalParm("note"),
    )


def review_summary(node):
    report = review_report(node)
    zh = node.parm("language").evalAsString() == "zh"
    status = "通过 / PASS" if report["passed"] else "未通过 / FAIL"
    title = (
        "仅限所测时刻    已检查    缺失    有问题"
        if zh
        else "Sampled times only    Checked    Missing    Issues"
    )
    msg = (
        f"{title}\n{status}    {report['checked']}/{report['requested']}    "
        f"{len(report['missing'])}    {len(report['issues'])}"
    )
    details = [
        "时刻    人体    内点    层内    层间    来源    位移 mm"
        if zh
        else "Frame    Body    Inside    Within    Between    Source    Move mm"
    ]
    for row in report["rows"]:
        counts = "    ".join(str(len(row[k])) for k in REVIEW_KEYS)
        meta = row["meta"]
        shift = "—" if meta["max_mm"] is None else f"{meta['max_mm']:.3f}"
        details.append(f"{row['time']:g}    {counts}    {meta['source']}    {shift}")
    details += [f"{r['time']:g}    {r['reason']}" for r in report["missing"]]
    print(msg)
    if hou.isUIAvailable():
        hou.ui.displayMessage(msg, details="\n".join(details), details_expanded=True)
    return report


def review_jump(node, direction):
    report = review_report(node)
    times = sorted(
        report["issues"] + [r["time"] for r in report["missing"]], reverse=direction < 0
    )
    if times:
        hou.setFrame(
            next(
                (t for t in times if direction * (t - hou.frame()) > TIME_TOL), times[0]
            )
        )


def review_export(node):
    path = Path(node.evalParm("diagnostic"))
    if path.suffix.lower() != ".json":
        raise hou.NodeError("Choose an unused .json file")
    report = review_report(node)
    if not report["passed"] and not report["note"].strip():
        raise hou.NodeError("请填写例外原因。Enter a diagnostic reason before saving.")
    text = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2)
    try:
        with path.open("x", encoding="utf8") as stream:
            stream.write(text)
    except OSError as exc:
        raise hou.NodeError(str(exc)) from exc
    return report
