"""每下傷害回歸，不用開伺服器與瀏覽器（約 5 秒）。改每下傷害或交戰條件的程式後必跑：python experiments/dmgcheck/reg.py [--全部]
抽籤 32 項、自選 11 項（f2 左方暴擊、f3 右方天賦 25% 減傷要手勾，本來就不準）、蘭迪 10 項。基準（2026-12-28）：31/32 1.7%、6/11 11.0%、10/10 0.7%"""
import sys, json, html, re, subprocess, tempfile
from pathlib import Path
sys.dont_write_bytecode = True
import check as C, contextlib, io
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    d = Path(d); sys.argv, full = [str(C.H / "mk.py"), str(d)], "--全部" in sys.argv
    with contextlib.redirect_stdout(io.StringIO()): exec((C.H / "mk.py").read_text(encoding="utf-8").replace("__file__", repr(str(C.H / "mk.py"))))
    data = {f.name: json.loads(f.read_text(encoding="utf-8")) for f in d.glob("*.json")}
    page = d / "t.html"; t = page.read_text(encoding="utf-8")
    stub = "<script>const DD=" + json.dumps(data, ensure_ascii=False).replace("</", "<\\/") + ";window.fetch=async u=>({ok:true,json:async()=>JSON.parse(JSON.stringify(DD[String(u).split('/').pop().split('?')[0]]))});</script>"
    tail = f"<pre id=LAB></pre><script>addEventListener('load',async()=>{{let o=[];for(const f of ['zz','ff','hh'])try{{o.push(await window[f]({int(full)}))}}catch(e){{o.push('錯誤 '+f+' '+(e.stack||e))}}document.getElementById('LAB').textContent='@@'+o.join('\\n\\n')+'@@'}})</script></body>"
    page.write_text(t.replace('<script src="t.js">', stub + '<script src="t.js">').replace("</body>", tail), encoding="utf-8")
    exe = next(e for e in C.EDGE if Path(e).exists())
    p = subprocess.run([exe, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={d / 'prof'}", "--virtual-time-budget=60000", "--dump-dom", page.as_uri()], capture_output=True, timeout=200)
    m = re.search(r"@@(.*?)@@</pre>", p.stdout.decode("utf-8", "replace"), re.S)
    print(html.unescape(m.group(1)) if m else "頁面沒有跑出結果")
