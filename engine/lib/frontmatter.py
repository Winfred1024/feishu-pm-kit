import datetime
import yaml

def parse_md(path):
    with open(path, encoding="utf-8") as f:
        text = f.read()
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            try:
                meta = yaml.safe_load(parts[1]) or {}
            except yaml.YAMLError:
                meta = {}
            return (meta if isinstance(meta, dict) else {}), parts[2]
    return {}, text

def first_h1(body):
    for line in body.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return None

def is_blank(v):
    if v is None:
        return True
    s = str(v).strip()
    return s == "" or "待补充" in s

def to_num(v):
    try:
        return float(str(v).replace(",", "").replace("元", "").strip())
    except (ValueError, AttributeError):
        return None

def to_date(v):
    if isinstance(v, datetime.date):
        return v
    try:
        return datetime.datetime.strptime(str(v).strip(), "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None

def count_risk_rows(body):
    rows, in_sec = 0, False
    for ln in body.splitlines():
        if ln.startswith("## "):
            in_sec = ("七" in ln and "风险" in ln)
            continue
        if in_sec and ln.strip().startswith("|"):
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            joined = "".join(cells)
            if not joined or set(joined) <= set("-:"):
                continue
            if any(h in joined for h in ("时间", "事件类型", "描述", "处置", "成本影响")):
                continue
            rows += 1
    return rows
