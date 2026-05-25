import argparse, os, time, json
from engine.lib.config import load_config
from engine import feishu

def fresh(events_path, max_age_h=24):
    if not os.path.exists(events_path):
        return False
    return (time.time() - os.path.getmtime(events_path)) < max_age_h * 3600

def check(cfg, restart=False):
    st = feishu.ws_status(cfg)
    ev = cfg.state_dir / "ws_events.jsonl"
    ok = st["running"] and fresh(str(ev))
    if not ok and restart:
        feishu.ws_start(cfg)
        return {"ok": False, "action": "restarted"}
    return {"ok": ok, "running": st["running"], "fresh": fresh(str(ev))}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--instance", default=".")
    ap.add_argument("--restart", action="store_true")
    a = ap.parse_args()
    print(json.dumps(check(load_config(a.instance), a.restart), ensure_ascii=False))

if __name__ == "__main__":
    main()
