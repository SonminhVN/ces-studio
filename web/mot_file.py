"""Gói web/dist thành MỘT file HTML chạy được khi bấm đúp, không cần máy chủ: python3 web/mot_file.py [file ra].
Chạy web/dung.sh trước. Cần Node: esbuild gộp các file JS, tự tải bằng npx."""
import base64
import json
import os
import re
import subprocess
import sys

WEB = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(WEB, "dist")
KIND = {".png": "image/png", ".jpg": "image/jpeg", ".js": "text/javascript", ".wasm": "application/wasm", ".onnx": "application/octet-stream", ".bin": "application/octet-stream"}


def b64(name):
    with open(os.path.join(DIST, name), "rb") as f:
        return base64.b64encode(f.read()).decode()


def text(name):
    with open(os.path.join(DIST, name), encoding="utf-8") as f:
        return f.read()


def build(out):
    js = subprocess.run(["npx", "--yes", "esbuild@0.28.2", os.path.join(DIST, "ces_studio.js"), "--bundle", "--format=iife", "--global-name=CES",
                         "--define:import.meta.url=\"\"", "--charset=utf8"], check=True, capture_output=True, text=True, encoding="utf-8").stdout
    own = ["soi.png"] + [f"{d}/{n}" for d in ("mau", "ai") for n in sorted(os.listdir(os.path.join(DIST, d)))]
    files = {n: f"data:{KIND[os.path.splitext(n)[1]]};base64,{b64(n)}" for n in own}
    page = text("index.html")
    head, rest = page.split('<script type="module">', 1)
    fail = rest[rest.index(").then("):rest.index("</script>")]
    head = re.sub(r'<link rel="stylesheet" href="style\.css[^"]*">', lambda _m: f"<style>\n{text('style.css')}</style>", head)
    script = f"""globalThis.CES_FILES = {json.dumps(files)};
{js}
const wasm = Uint8Array.from(atob("{b64('ces_studio_bg.wasm')}"), c => c.charCodeAt(0));
CES.default({{ module_or_path: wasm }}{fail}""".replace("</script", "<\\/script")
    with open(out, "w", encoding="utf-8") as f:
        f.write(f"{head}<script>\n{script}</script>\n</body>\n</html>\n")
    print(out, f"{os.path.getsize(out) / 1e6:.1f} MB")


if __name__ == "__main__":
    build(sys.argv[1] if len(sys.argv) > 1 else os.path.join(DIST, "CES_Studio_Web.html"))
