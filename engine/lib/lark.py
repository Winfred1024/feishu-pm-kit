import os, json, subprocess

NODE_BIN = os.path.expanduser("~/.local/node-v20.17.0-linux-arm64/bin")

def lark(cfg, *args, parse=True):
    env = {**os.environ,
           "PATH": NODE_BIN + ":" + os.environ.get("PATH", ""),
           "LARK_CLI_NO_PROXY": "1", "HTTPS_PROXY": "", "https_proxy": ""}
    cmd = ["lark-cli", *args, "--profile", cfg.feishu["profile"]]
    r = subprocess.run(cmd, capture_output=True, text=True, env=env)
    if not parse:
        return r.stdout
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        return {"ok": False, "raw": r.stdout, "stderr": r.stderr}
