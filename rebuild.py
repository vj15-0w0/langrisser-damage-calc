"""重建頁面並稽核（新手版已停更，不重建）。用法：python rebuild.py          只改頁面時
                      python rebuild.py --data   改了拆包或機制時，先重新產生資料"""
import contextlib, io, sys
from pathlib import Path

import audit_data, build_pvp, extract_game_data

ROOT = Path(__file__).resolve().parent


def quiet(fn, *args):
    """執行並收起過程輸出，失敗時才印最後 30 行。"""
    log = io.StringIO()
    try:
        with contextlib.redirect_stdout(log):
            code = fn(*args)
    except BaseException:
        print("\n".join(log.getvalue().splitlines()[-30:]))
        raise
    return code, log.getvalue()


if "--data" in sys.argv:
    quiet(extract_game_data.run_extract)
    print("資料已更新")
html = (ROOT / "index.html").read_text(encoding="utf-8")
js = (ROOT / "langrisser_calc_data.js").read_text(encoding="utf-8")
standalone = extract_game_data.build_standalone(html, js)
if not standalone:
    sys.exit("單檔版產生失敗")
pages = {
    "langrisser_damage_calc.html": html,
    "langrisser_damage_calc_standalone.html": standalone,
    "pvp.html": build_pvp.build(),
}
for name, text in pages.items():
    (ROOT / name).write_text(text, encoding="utf-8")
print("已重建：" + "、".join(pages))
code, log = quiet(audit_data.run_audit)
print("稽核 PASS" if not code else "稽核 FAIL\n" + "\n".join(log.splitlines()[-30:]))
sys.exit(code)
