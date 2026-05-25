import os, json, argparse
from engine.lib.config import load_config
from engine.lib.lark import lark, NODE_BIN

def fetch_messages(cfg, chat_id, page_size=30):
    data = lark(cfg, "im", "+chat-messages-list", "--chat-id", chat_id,
                "--page-size", str(page_size), "--sort", "desc", "--as", "bot")
    return data.get("data", {}).get("messages", []) if isinstance(data, dict) else []

def get_new(messages, last_id):
    if not messages:
        return []
    if not last_id:
        return list(reversed(messages))
    new = []
    for m in messages:
        if m["message_id"] == last_id:
            break
        new.append(m)
    return list(reversed(new))

def _read(p):
    try: return open(p).read().strip()
    except OSError: return None
def _write(p, v): open(p, "w").write(v + "\n")

def _norm(cfg, m):
    sid = m.get("sender", {}).get("id", "")
    return {"id": m["message_id"],
            "sender": cfg.feishu.get("team", {}).get(sid, m.get("sender", {}).get("name", "未知")),
            "sender_id": sid, "time": m.get("create_time", ""),
            "content": (lambda c: (json.loads(c).get("text", c) if c.startswith("{") else c))(m.get("content", "")),
            "type": m.get("msg_type", "text")}

def poll(cfg):
    result = {"group": [], "dm": {}}
    bp = cfg.state_dir / ".last_msg_id"
    gm = fetch_messages(cfg, cfg.feishu["group_chat_id"])
    last_gm = _read(str(bp))
    if gm: _write(str(bp), gm[0]["message_id"])
    for m in get_new(gm, last_gm):
        if m.get("sender", {}).get("sender_type") == "app": continue
        result["group"].append(_norm(cfg, m))
    for name, cid in cfg.feishu.get("dm_chat_ids", {}).items():
        dbp = cfg.state_dir / f".last_dm_{name}_id"
        dm = fetch_messages(cfg, cid)
        last_dm = _read(str(dbp))
        if dm: _write(str(dbp), dm[0]["message_id"])
        result["dm"][name] = [_norm(cfg, m) for m in get_new(dm, last_dm)
                              if m.get("sender", {}).get("sender_type") != "app"]
    return result

def mention(open_id, name):
    return f'<at user_id="{open_id}">{name}</at>'

def _resolve_to(cfg, to):
    return cfg.feishu["group_chat_id"] if to in (None, "group") else to

def send(cfg, to=None, text=None, markdown=None):
    chat = _resolve_to(cfg, to)
    args = ["im", "+messages-send", "--as", "bot", "--chat-id", chat]
    if markdown is not None:
        args += ["--markdown", markdown]
    else:
        args += ["--msg-type", "text", "--content", json.dumps({"text": text or ""}, ensure_ascii=False)]
    return lark(cfg, *args)

WS_LOG = "ws.log"; WS_EVENTS = "ws_events.jsonl"; WS_PID = "ws.pid"

def _proc_alive(pid):
    try:
        os.kill(pid, 0); return True
    except (OSError, ValueError):
        return False

def ws_start(cfg):
    import subprocess
    ev = cfg.state_dir / WS_EVENTS; lg = cfg.state_dir / WS_LOG; pid = cfg.state_dir / WS_PID
    if pid.exists() and _proc_alive(int(pid.read_text() or 0)):
        return {"ok": True, "msg": "already running"}
    env = {**os.environ, "PATH": NODE_BIN + ":" + os.environ.get("PATH", ""),
           "LARK_CLI_NO_PROXY": "1", "HTTPS_PROXY": "", "https_proxy": ""}
    cmd = ["lark-cli", "event", "+subscribe", "--as", "bot",
           "--event-types", "im.message.receive_v1,im.message.recalled_v1",
           "--compact", "--profile", cfg.feishu["profile"]]
    with open(ev, "a") as fo, open(lg, "a") as fl:
        p = subprocess.Popen(cmd, stdout=fo, stderr=fl, env=env, start_new_session=True)
    pid.write_text(str(p.pid))
    return {"ok": True, "pid": p.pid}

def ws_status(cfg):
    pid = cfg.state_dir / WS_PID
    alive = pid.exists() and _proc_alive(int(pid.read_text() or 0))
    return {"ok": True, "running": alive}

def ws_stop(cfg):
    pid = cfg.state_dir / WS_PID
    if pid.exists() and _proc_alive(int(pid.read_text() or 0)):
        os.kill(int(pid.read_text()), 15)
    return {"ok": True}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["poll", "send", "ws-start", "ws-stop", "ws-status"])
    ap.add_argument("--instance", default=".")
    ap.add_argument("--to"); ap.add_argument("--text"); ap.add_argument("--markdown")
    args = ap.parse_args()
    cfg = load_config(args.instance)
    if args.cmd == "poll":
        print(json.dumps(poll(cfg), ensure_ascii=False, indent=2))
    elif args.cmd == "send":
        print(json.dumps(send(cfg, args.to, args.text, args.markdown), ensure_ascii=False))
    elif args.cmd == "ws-start":
        print(json.dumps(ws_start(cfg), ensure_ascii=False))
    elif args.cmd == "ws-stop":
        print(json.dumps(ws_stop(cfg), ensure_ascii=False))
    elif args.cmd == "ws-status":
        print(json.dumps(ws_status(cfg), ensure_ascii=False))

if __name__ == "__main__":
    main()
