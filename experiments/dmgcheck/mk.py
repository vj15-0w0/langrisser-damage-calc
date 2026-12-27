"""每下傷害回歸測試。用現在的 index.html、pvp_template.html、資料檔建測試頁，改每下傷害的程式後必跑。
python experiments/dmgcheck/mk.py 暫存資料夾
再到該資料夾執行 python -m http.server 8796 --bind 127.0.0.1，瀏覽器開 http://127.0.0.1:8796/t.html，主控台輸入：
  await zz()  抽籤 32 項　await ff()  自選 11 項（f2 左方實測是暴擊、f3 右方天賦 25% 減傷要手勾，倍率要另外看）　await hh()  ho1、ho2 十項；參數帶 1 會列出全部條件
基準（2026-12-27）：抽籤平均誤差 1.7%、10% 內 31／32；ho 0.7%、10／10。用完刪掉暫存資料夾裡的 account_export*.json
"""
import sys, shutil; from pathlib import Path
sys.dont_write_bytecode = True; H = Path(__file__).resolve().parent; R = H.parents[1]; sys.path.insert(0, str(R))
if len(sys.argv) < 2: sys.exit(__doc__)
import build_pvp as B
B.ROOTS.append("applyAccountCovenants"); O = Path(sys.argv[1]); O.mkdir(parents=True, exist_ok=True); h = B.build()
hook = "  window.__bt={get GAME(){return GAME},state,get cfg(){return btCfg},btEvaluate,btRun,makeBuild,applyAccountHero,HERO:()=>HERO_MAP,SOL:()=>SOLDIER_MAP,applyAccountCovenants,btAs,btTarget,btBlankSide,getFinalStat,calcDamage,calcSoldierDamage};\n"
i = h.rindex("})();", 0, h.rindex("</script>"))
(O / "t.html").write_text((h[:i] + hook + h[i:]).replace("</body>", '<script src="t.js"></script></body>'), encoding="utf-8")
for f in ("t.js", "g.json", "account_export_z.json", "account_export_z3.json"): shutil.copy(H / f, O)
shutil.copy(R / "account_export.json", O); print("已建立", O / "t.html")
