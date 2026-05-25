import os
from pathlib import Path
import yaml

class ConfigError(Exception):
    pass

REQUIRED = [
    ("instance", "name"), ("instance", "project_id_prefix"),
    ("feishu", "profile"), ("feishu", "group_chat_id"),
]

class Config:
    def __init__(self, data, instance_dir):
        self.dir = Path(instance_dir).resolve()
        self.state_dir = self.dir / ".state"
        inst = data.get("instance", {})
        self.name = inst.get("name")
        self.display = inst.get("display", self.name)
        self.project_id_prefix = inst.get("project_id_prefix")
        self.type_code_pos = int(inst.get("type_code_pos", 5))
        self.feishu = data.get("feishu", {})
        self.bitable = data.get("bitable", {})
        self.agent = data.get("agent", {})
        self.pm = data.get("pm", {})
        self._raw = data

def load_config(instance_dir="."):
    path = Path(instance_dir) / "config.yaml"
    if not path.exists():
        raise ConfigError(f"找不到 {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    missing = [f"{a}.{b}" for a, b in REQUIRED
               if not (data.get(a) or {}).get(b)]
    if missing:
        raise ConfigError("config 缺必填项: " + ", ".join(missing))
    cfg = Config(data, instance_dir)
    cfg.state_dir.mkdir(exist_ok=True)
    return cfg
