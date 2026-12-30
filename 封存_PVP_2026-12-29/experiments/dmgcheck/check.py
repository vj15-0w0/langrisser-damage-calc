"""文字版交戰檢查：給雙方陣容，列出每一句會影響這場的文字、算到了沒，再給每下傷害與損血預測。盲測寫預測前必跑。

  python experiments/dmgcheck/check.py 場景.txt [--全部] [--核心 資料夾]
場景檔（範例見 experiments/scenes/）：「攻=」「守=」開頭各一段，沒寫的欄位會列在【待補／待確認】
  距離=1                         攻=蕾雅/燦金輝翼/5星
  士兵=[SP] 假面女僕              裝備=武器/防具/頭飾/飾品（沒裝寫 無）      附魔=時鐘
  技能=名稱,名稱（帶上場的都寫，主動也寫；都沒有寫 無）
  面板=攻1380 防646 魔防630 技248（法師寫 智）       血量=目前/滿血      士兵血量=目前/滿血      士兵面板=攻+綠字/防+綠字/魔防+綠字（準備畫面的數字，例 856+145/421+4/370+3；綠字是指揮加成，沒寫就當練滿）
  移動=3    友軍=無|1格|2格      狀態=無|強化,弱化    先攻=是|否（自動判斷不出來才寫）
  圖示=無｜強:[指揮]範圍傷害後驅散…；弱:防禦-20%；他:冷卻（必填，兩邊都要在戰場點開圖示照抄；真的沒有圖示才寫 無；補算舊錄影寫 舊場次）
  預覽=攻或智/防或魔防（必填，照戰前預覽抄，會和「面板」核對，避免抄成準備畫面；舊場次免填）
  戰場士兵面板=攻/防/魔防（必填，點戰場詳細面板右側士兵的白字，沒看到的寫 -；用來抓漏算的天賦與光環，對不起來會擋下）
  護衛中=是（守方正在替隊友擋）   護衛=無｜英雄名（守方必填：旁邊有沒有人會替他擋）   隔2格出手=是（近戰英雄有「反擊 2 格」或射程加成才寫；面板射程是英雄與士兵較遠的那個，不能當依據）
  施放=龍魂逆刃（用技能開打時）  大心=無（職業不吃大心時）       開啟=文字片段,…  關閉=文字片段,…（改掉自動判斷）   友軍增傷=10  友軍減傷=10   層數=文字片段:1（計數型條件）
--核心：改用別的 index.html／pvp_template.html（例：experiments/freeze_dc），用來確認舊錯誤抓不抓得到
--更新拆包：重讀拆包的生效條件，寫到 raw_fx.json（遊戲改版後跑一次）
結束代碼：0 沒有待辦、1 有【待補／待確認】或 ⚠不一致、2 場景寫錯
"""
import sys, re, json, html, shutil, subprocess, tempfile
from pathlib import Path
sys.dont_write_bytecode = True
H = Path(__file__).resolve().parent; R = H.parents[1]; sys.path[:0] = [str(R), str(H.parent)]
EDGE = [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Google\Chrome\Application\chrome.exe"]
NAMES = "state btEvaluate btRun makeBuild applyAccountHero applyAccountCovenants btAs btTarget btBlankSide btFxOk btFxSources btHpPct getSharedMechanics getSoldierOwnItems getHeartMilestonesForBuild talentAtStar EQUIP_MAP RES_MAP SKILL_MAP btActive calcSoldierDamage".split()


def raw_fx():
    import battle_fx as F
    from raw_buff import T, BF, SK, SO, EQ, TT, TL, X, pm
    F.KIND = {**F.KIND, "ATMul": "atk", "MagicMul": "mag", "PsyDmgMul": "dp", "MagicDmgMul": "dm"}
    # battle_fx 不收的觸發條件（混合部隊、強弱化狀態等）這裡標成看不懂，避免誤報不一致
    old, known = F._cond, (1, 6, 7, 34, 40, 55, 89)
    F._cond = lambda b, combat: old(b, combat) + ([["?", f"類型{b.get('BuffType')}"]] if b.get("BuffType") not in known or (b.get("BuffType") == 6 and X.as_list(b.get("BuffTypeParam6"))) else [])
    P = json.loads((R / "langrisser_calc_data.json").read_text(encoding="utf-8"))
    fx = lambda i: F._uniq(F.flatten(X.as_list((SK.get(i) or {}).get("PassiveBuffs_ID")), BF, pm)) if i else []
    last = lambda v: (X.as_list(v) or [None])[-1]
    tab = lambda it: {str(k): v for k, v in ((k, fx(s)) for k, s in it) if v}
    out = {"soldiers": tab((s["id"], last(SO[s["id"]].get("Skills_ID"))) for s in P["soldiers"] if s["id"] in SO),
           "equips": tab((e["id"], last(EQ[e["id"]].get("SkillIds"))) for e in P["equips"] if e["id"] in EQ),
           "skills": tab((int(k), int(k)) for k, v in P["skills"].items() if k.isdigit() and "[被動]" in (v.get("desc") or "")),
           "tech": tab((q["id"], TL[last(TT[q["id"]]["TechLevelupInfoList"])].get("SoldierSkillID")) for a in P["soldier_tech"].values() for q in a["conditions"])}
    for a in P["soldier_tech"].values():  # 特訓（類型 21）是對特定兵種的克制，拆包沒有共用欄位，標成看不懂
        for q in a["conditions"]:
            s = SK.get(TL[last(TT[q["id"]]["TechLevelupInfoList"])].get("SoldierSkillID")) or {}
            if any((BF.get(b) or {}).get("BuffType") == 21 for b in X.as_list(s.get("PassiveBuffs_ID"))):
                out["tech"].setdefault(str(q["id"]), []).extend({"k": k, "w": "s", "v": 30, "if": [["?", "特訓"]]} for k in ("atk", "df", "mdf"))
    (H / "raw_fx.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("已更新 raw_fx.json：" + "、".join(f"{k} {len(v)}" for k, v in out.items()))


def wrong_soldier(s):
    """準備畫面的士兵本體數值像另一個版本（SP 與一般版名稱相同，畫面不標 SP）"""
    n, got = s.get("sol") or "", [s["v"][k] for k in ("sat", "sdf", "smd") if s.get("v", {}).get(k)]
    if len(got) != 3: return ""
    base = n.replace("[SP] ", ""); L = [x for x in json.loads((R / "langrisser_calc_data.json").read_text(encoding="utf-8"))["soldiers"] if x["name"].replace("[SP] ", "") == base]
    off = {x["name"]: max(abs(g / (x["ini"][k] * 19.17) - 1) for g, k in zip(got, ("AT", "DF", "MagicDF"))) for x in L}
    best = min(off, key=off.get, default=n)
    return best if best != n and off[best] < .025 < off.get(n, 1) else ""


def icon_fx(s, ic):
    """已經掛在身上的圖示直接帶進計算：超絕強化（攻防 +20%、魔防 +30%）與它附帶的增減傷、整隊護盾。手寫的欄位優先"""
    strong = "；".join(x for x in re.split(r"[；;]", ic) if x.strip().startswith("強"))
    if re.search(r"攻擊\+20%", strong) and re.search(r"防禦\+20%", strong) and re.search(r"魔防\+30%", strong):
        s["fb"] = True
        for key, rx in (("aup", r"造成傷害提升(\d+)%"), ("adr", r"遭受傷害降低(\d+)%")):
            m = re.search(rx, strong)
            if m: s.setdefault(key, float(m[1]))
    m = re.search(r"護盾\D{0,6}(\d{3,})", strong)
    if m: s["shield"] = float(m[1])


def evidence(s, role):
    """盲測前的證據：圖示有沒有點開、面板是不是抄戰前預覽。回傳缺少或矛盾的項目"""
    n, ic, out = s["hero"], s.pop("icons", None), []; s["old"] = ic == "舊場次"; icon_fx(s, ic or ""); pv = s.pop("preview", None)
    gd = s.pop("guard", None)
    if ic == "舊場次": return out
    if role == 1 and gd is None: out.append(f"{n}：沒填「護衛=」。看守方旁邊有沒有會替隊友擋攻擊的英雄；預覽畫面不會顯示（dk1）")
    elif role == 1 and gd != "無": out.append(f"{n}：會被 {gd} 護衛攔走，守方要改填 {gd}")
    if re.search(r"水中|水戰", ic or "") and not any("水中" in x for x in (s.get("on") or []) + (s.get("off") or [])): out.append(f"{n}：圖示和水中有關，請寫「開啟=在水中」（站在水上）或「關閉=在水中」（dk3）")
    ws = wrong_soldier(s)
    if ws: out.append(f"{n}：士兵面板的數值像「{ws}」，不是「{s.get('sol')}」")
    if not ic: out.append(f"{n}：沒填「圖示=」。到戰場點這一隊、再點左上頭像，把每個圖示的說明抄下來")
    else:
        parts = [] if ic == "無" else [x.strip() for x in re.split(r"[；;]", ic) if x.strip()]
        wrong = [x for x in parts if not re.match(r"[強弱他][:：].", x)]
        if wrong: out.append(f"{n}：圖示要以 強:／弱:／他: 開頭：{'、'.join(wrong)}")
        for x in parts:
            if re.search(r"可累積|可疊", x) and not re.search(r"層", x): out.append(f"{n}：「{x[:24]}」會累積，要寫目前幾層（dl2 海恩的雷 3 層只算到 1 層）")
        for c, key, w in (("強", "buffed", "強化"), ("弱", "debuffed", "弱化")):
            has = any(x[0] == c for x in parts)
            if not wrong and has != bool(s.get(key)): out.append(f"{n}：圖示{'有' if has else '沒有'}{w}，但「狀態=」寫的不一樣")
    p = s.get("panel") or {}
    if not pv: out.append(f"{n}：沒填「預覽=」。照戰前預覽抄 攻或智/防或魔防")
    else:
        if pv[0] not in (p.get("攻"), p.get("智")): out.append(f"{n}：預覽攻擊 {pv[0]:.0f} 和面板的攻 {p.get('攻')}、智 {p.get('智')} 都不同，面板可能抄成準備畫面")
        if pv[1] not in (p.get("防"), p.get("魔防")): out.append(f"{n}：預覽防禦 {pv[1]:.0f} 和面板的防 {p.get('防')}、魔防 {p.get('魔防')} 都不同，面板可能抄成準備畫面")
    return out


def scene(text):
    sc, cur = {"dist": 1, "side": []}, None
    two = lambda v: [float(x) for x in v.split("/")] if "/" in v else [float(v)] * 2
    lst = lambda v: [x.strip() for x in re.split(r"[,，、]", v) if x.strip()]
    for ln in text.splitlines():
        ln = ln.split("#")[0].strip()
        if not ln: continue
        k, sep, v = ln.partition("="); k, v = k.strip(), v.strip()
        if not sep: sys.exit(f"看不懂：{ln}")
        if k in ("攻", "守"):
            f = v.split("/"); cur = {"strict": True, "hero": f[0], "job": f[1] if len(f) > 1 else None, "star": int(re.sub(r"\D", "", f[2])) if len(f) > 2 else None, "v": {}, "H": 100, "S": 100}
            if (k == "守") != (len(sc["side"]) == 1): sys.exit("請先寫「攻=」再寫「守=」，各一段")
            sc["side"].append(cur); continue
        if k == "距離": sc["dist"] = 2 if float(v) > 1 else 1; continue
        if cur is None: sys.exit(f"「{k}」要寫在「攻=」或「守=」底下")
        if k == "士兵": cur["sol"] = v
        elif k == "裝備":
            cur["eq"] = v.split("/")
            if len(cur["eq"]) != 4: sys.exit("裝備要寫四格：武器/防具/頭飾/飾品")
        elif k == "附魔": cur["res"] = v
        elif k == "技能": cur["skills"] = [] if v == "無" else lst(v)
        elif k == "面板":
            cur["panel"] = {a: float(b) for a, b in re.findall(r"(魔防|攻|智|防|技)\s*(\d+)", v)}
        elif k == "血量": a, b = two(v); cur["v"]["hhp"] = b; cur["H"] = a / b * 100
        elif k == "士兵血量": a, b = two(v); cur["v"]["shp"] = b; cur["S"] = a / b * 100
        elif k == "士兵面板": 
            for a, g, t in zip(("sat", "sdf", "smd"), ("cat", "cdf", "cmd"), v.split("/")):
                n, _, c = t.partition("+"); cur["v"][a] = float(n)
                if c: cur["v"][g] = float(c) / float(n) * 100
        elif k == "戰場士兵面板": cur["field"] = [None if x.strip() == "-" else float(x) for x in v.split("/")]
        elif k == "移動": cur["move"] = float(v)
        elif k == "友軍": cur["ally"] = {"無": "0", "1格": "1", "2格": "2"}[v]
        elif k == "狀態": cur["state"] = v; cur["buffed"] = "強化" in v; cur["debuffed"] = "弱化" in v
        elif k == "先攻": cur["first"] = v == "是"
        elif k == "隔2格出手": cur["ctr2"] = v == "是"
        elif k == "後攻": cur["late"] = v == "是"
        elif k == "大心": cur["heart"] = v
        elif k == "施放": cur["act"] = v
        elif k == "圖示": cur["icons"] = v
        elif k == "護衛中": cur["guarding"] = v == "是"
        elif k == "護衛": cur["guard"] = v
        elif k == "預覽": cur["preview"] = two(v)
        elif k in ("開啟", "關閉"): cur["on" if k == "開啟" else "off"] = lst(v)
        elif k == "層數": cur["sl"] = {w: float(n) for w, _, n in (x.rpartition(":") for x in lst(v))}
        elif k in ("友軍增傷", "友軍減傷"): cur["aup" if k == "友軍增傷" else "adr"] = float(v)
        else: sys.exit(f"沒有這個欄位：{k}")
    if len(sc["side"]) != 2: sys.exit("要有「攻=」和「守=」兩段")
    bad = [m for i, s in enumerate(sc["side"]) for m in evidence(s, i)]
    if bad: sys.exit("還不能預測，先補齊（dj1、dj2 就是漏在這裡）：\n  " + "\n  ".join(bad))
    return sc


def run(scenes, full=False, core=None):
    """一次算多場，回傳文字清單"""
    import build_pvp as B
    B.ROOTS = list(dict.fromkeys(B.ROOTS + ["applyAccountCovenants"])); js = lambda x: json.dumps(x, ensure_ascii=False).replace("</", "<\\/")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        d = Path(d); root = R
        if core:
            root = d / "core"; root.mkdir()
            for f in ("index.html", "pvp_template.html"): shutil.copy(Path(core) / f, root)
            shutil.copy(R / "langrisser_calc_data.js", root)
        h = B.build(root)
        hook = "window.__bt={get GAME(){return GAME},get cfg(){return btCfg},HERO:()=>HERO_MAP,SOL:()=>SOLDIER_MAP," + ",".join(f"get {n}(){{return typeof {n}==='undefined'?undefined:{n}}}" for n in NAMES) + "};\n"
        i = h.rindex("})();", 0, h.rindex("</script>"))
        acct = json.loads((R / "account_export.json").read_text(encoding="utf-8")); raw = json.loads((H / "raw_fx.json").read_text(encoding="utf-8"))
        tail = f'<pre id="LAB"></pre><script>{(H / "lab.js").read_text(encoding="utf-8")}</script><script>(async()=>{{const o=[];for(const s of {js(scenes)})try{{o.push(await lab(s,{js(acct)},{js(raw)},{js(full)}))}}catch(e){{o.push("錯誤："+(e.stack||e))}}document.getElementById("LAB").textContent="@@"+o.join("@@")+"@@"}})()</script></body>'
        page = d / "t.html"; page.write_text((h[:i] + hook + h[i:]).replace("</body>", tail), encoding="utf-8")
        exe = next((e for e in EDGE if Path(e).exists()), None) or sys.exit("找不到 Edge 或 Chrome")
        p = subprocess.run([exe, "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={d / 'prof'}", "--virtual-time-budget=60000", "--dump-dom", page.as_uri()], capture_output=True, timeout=240)
        m = re.search(r'<pre id="LAB">@@(.*?)@@</pre>', p.stdout.decode("utf-8", "replace"), re.S)
        if not m: sys.exit("頁面沒有跑出結果；" + p.stderr.decode("utf-8", "replace")[-300:])
        return html.unescape(m.group(1)).split("@@")


if __name__ == "__main__":
    a = sys.argv[1:]
    if "--更新拆包" in a: raw_fx(); sys.exit()
    core = a.pop(a.index("--核心") + 1) if "--核心" in a else None
    files = [x for x in a if not x.startswith("--")]
    if not files: sys.exit(__doc__)
    code = 0
    for f, t in zip(files, run([scene(Path(f).read_text(encoding="utf-8")) for f in files], "--全部" in a, core)):
        print(f"===== {Path(f).stem} =====\n{t}\n")
        code = max(code, 2 if t.startswith("錯誤") else int("⚠" in t or "確認】0 項" not in t))
    sys.exit(code)
