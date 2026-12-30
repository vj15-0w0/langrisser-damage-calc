// 文字版交戰檢查（由 check.py 塞進 PVP 頁執行，計算全部沿用 PVP 頁的核心）
window.lab = async (sc, acct, RAW, all) => {
  const T = __bt, out = [], ask = [], say = t => out.push(t), need = (s, t) => ask.push(`${"攻守"[s]}：${t}`);
  const H = [...T.HERO().values()], norm = t => String(t || "").replace(/^\[(?:被動|\d件|鑄紋)\]/, "").replace(/[\s，,。；:："「」“”\[\]【】（）()、]/g, "");
  const nums = t => (String(t).match(/\d+(?:\.\d+)?/g) || []).map(Number), near = (a, b) => Math.abs(a - b) < 0.06;
  T.applyAccountCovenants(acct);
  const pick = (map, name, what, ok = () => true) => {
    const l = [...map.values()].filter(x => x.name === name), hit = l.find(ok) || l[0];
    if (!hit) { const like = [...map.values()].map(x => x.name).filter(n => n && [...name].filter(c => n.includes(c)).length >= Math.min(2, name.length)).slice(0, 8); throw Error(`找不到${what}「${name}」${like.length ? "，相近的有：" + [...new Set(like)].join("、") : ""}`); }
    return hit;
  };
  const SL = ["eqWeapon", "eqArmor", "eqHelm", "eqAcc"], SN = ["武器", "防具", "頭飾", "飾品"];
  const builds = sc.side.map((x, s) => {
    const h = pick(T.HERO(), x.hero, "英雄"), rec = acct.heroes.find(q => q.heroId === h.id);
    const b = T.makeBuild({ dmgGen: 0, skillMult: 1, equipPct: 0, critDmg: 0, dmgSkill: 0 });
    T.applyAccountHero(acct, rec || { heroId: h.id, star: 6, equips: {}, jobConnId: h.default_job_conn_id }, b);
    b.commonBuffs = x.fb ? { fb: true } : {};
    if (x.star) b.star = x.star; else need(s, `沒寫星級，當作 ${b.star} 星`);
    if (x.job) { const j = h.jobs.find(j => j.name === x.job || j.raw_name === x.job); if (!j) throw Error(`${h.name} 沒有職業「${x.job}」，有：${h.jobs.map(j => j.name).join("、")}`); b.jobConnId = j.conn_id; }
    else need(s, `沒寫職業，當作「${h.jobs.find(j => j.conn_id === b.jobConnId)?.name}」`);
    if (x.sol === "無") b.soldierId = 0;
    else if (x.sol) { const o = [...T.SOL().values()].filter(q => q.name === x.sol), q = o.find(q => h.soldier_ids.includes(q.id)); if (!q) throw Error(o.length ? `${h.name} 帶不了「${x.sol}」` : `找不到士兵「${x.sol}」`); b.soldierId = q.id; }
    else need(s, "沒寫士兵");
    if (x.eq) SL.forEach((k, i) => { const n = x.eq[i]; if (!n || n === "無") { b[k] = 0; return; } const e = pick(T.EQUIP_MAP, n, SN[i]); b[k] = e.id;
      if (x.strict && (e.hero_ids || []).length && !e.hero_ids.includes(h.id)) { const id = e.id + 800000; T.EQUIP_MAP.set(id, { ...e, id, skill_name: "", skill_desc: "", skill_props: [], scope: [], recv: [] }); b[k] = id; need(s, `「${e.name}」是別人的專屬裝備，特效不生效，只算基礎值`); } }); // dj2 實測
    else need(s, `沒寫裝備，用帳號的一般配裝：${SL.map(k => T.EQUIP_MAP.get(Number(b[k]))?.name || "無").join("、")}（訓練場讀的是巔峰配裝）`);
    if (x.res) b.resonanceId = x.res === "無" ? 0 : pick(T.RES_MAP, x.res, "附魔").id; else need(s, `沒寫附魔，當作「${T.RES_MAP.get(Number(b.resonanceId))?.name || "無"}」`);
    b.resonanceActive = !!Number(b.resonanceId);
    b.passiveSkillIds = [];
    for (const n of x.skills || []) { const k = h.skills.map(i => T.SKILL_MAP.get(Number(i))).find(k => k && k.name.replace(/[\u200b-\u200f\ufeff]/g, "") === n); if (!k) throw Error(`${h.name} 沒有技能「${n}」，有：${h.skills.map(i => T.SKILL_MAP.get(Number(i))?.name).filter(Boolean).join("、")}`); if (/\[被動\]/.test(k.desc || "")) b.passiveSkillIds.push(k.id); }
    return b;
  });
  T.state.arenaMode = false; T.state.builds = builds;
  const heartOff = (x, b) => x.heart === "無" ? Object.fromEntries(T.getHeartMilestonesForBuild(b).map(h => [h.key, false])) : {};
  Object.assign(T.cfg, { dist: sc.dist, crit: "normal", side: sc.side.map((x, s) => ({ ...T.btBlankSide(), ...(x.shield ? { shield: x.shield } : {}), ...(x.ctr2 ? { ctr2: true } : {}), ...(x.guarding ? { guard: true } : {}), ...(x.act ? { skill: (pick(T.HERO(), x.hero, "英雄").skills.map(i => T.SKILL_MAP.get(Number(i))).find(k => k && k.name === x.act) || {}).id } : {}), v: { ...x.v }, fx: {}, dr: {}, tr: { ...heartOff(x, builds[s]) }, sl: {}, H: x.H, S: x.S, ally: x.ally ?? "0", move: x.move ?? 0, buffed: !!x.buffed, debuffed: !!x.debuffed, aup: x.aup || 0, adr: x.adr || 0, first: x.first === true, late: !!x.late })) });
  let S = T.btEvaluate();
  // 面板值換成校正比例
  S.forEach((m, s) => {
    const p = sc.side[s].panel || {}, c = T.cfg.side[s], _ = p.技 && (c.v.dex = p.技), a = m.b.dmgType === "magic" ? p.智 : p.攻;
    if (a) c.fx[m.fxKey] = a / m.panel.atk; else need(s, `沒寫面板${m.b.dmgType === "magic" ? "智力" : "攻擊"}，用估算 ${m.panel.atk}`);
    for (const [k, v, zh] of [["def", p.防, "防禦"], ["mdef", p.魔防, "魔防"]]) {
      const seen = (k === "mdef") === m.panel.magic, base = seen ? m.panel.def : m.panel.other, f = S[1 - s], used = (f.b.dmgType === "magic") === (k === "mdef") || (f.sol && !!f.sol.magic === (k === "mdef"));
      if (v && base) c.fx[k] = v / base; else if (used && base) need(s, `沒寫面板${zh}（對方打得到），用估算 ${base}`);
    }
    for (const [k, zh] of [["hhp", "英雄滿血"], ["shp", "士兵滿血"], ["sat", "士兵攻擊"], ["sdf", "士兵防禦"], ["smd", "士兵魔防"]]) if (!c.v[k] && (k === "hhp" || m.solRef)) need(s, `沒寫${zh}，用估算 ${Math.round(m.auto[k])}`);
    if (m.solRef && c.v.cat == null) need(s, "士兵面板沒寫綠字指揮，當作練滿");
    if (sc.side[s].move == null && !s) need(s, "沒寫移動格數，當作 0");
    if (sc.side[s].ally == null) need(s, "沒寫附近友軍，當作沒有");
    if (sc.side[s].state == null) need(s, "沒寫身上狀態，當作沒有強化也沒有弱化");
  });
  S = T.btEvaluate();
  if (sc.side.some(x => x.heart === "無")) { S.forEach((m, s) => { if (sc.side[s].heart === "無") for (const c of m.cuts) if (/^大心/.test(c.name)) T.cfg.side[s].dr[c.id] = false; }); S = T.btEvaluate(); }
  // 手動指定：開啟／關閉＝文字片段
  S.forEach((m, s) => { for (const [list, on] of [[sc.side[s].on, true], [sc.side[s].off, false]]) for (const w of list || []) {
    const a = m.conds.filter(c => c.tag !== "sl" && (c.src + c.desc).includes(w)), b = m.cuts.filter(c => (c.name + c.text).includes(w)), n = on ? [] : m.conds.filter(c => c.tag === "sl" && (c.src + c.desc).includes(w)); // 計數型只能關成 0
    n.forEach(c => T.cfg.side[s].sl[c.id] = 0);
    if (!a.length && !b.length && !n.length) throw Error(`${m.hero.name}「${w}」對不到任何條件，有：${m.conds.map(c => c.src + "：" + c.desc.slice(0, 14)).join("、")}`);
    a.forEach(c => T.cfg.side[s].tr[c.id] = on); b.forEach(c => T.cfg.side[s].dr[c.id] = on);
  } });
  S.forEach((m, s) => { for (const [w, v] of Object.entries(sc.side[s].sl || {})) {
    const c = m.conds.filter(c => c.tag === "sl" && (c.id + c.src + c.desc).includes(w)); if (!c.length) throw Error(`${m.hero.name}「${w}」對不到計數條件`);
    c.forEach(c => T.cfg.side[s].sl[c.id] = v);
  } });
  // 勾選會改變估算面板，校正比例要在勾完後重算，否則預覽攻防會被多乘一次
  T.cfg.side.forEach(c => c.fx = {}); S = T.btEvaluate();
  S.forEach((m, s) => { const p = sc.side[s].panel || {}, c = T.cfg.side[s], a = m.b.dmgType === "magic" ? p.智 : p.攻;
    if (a) c.fx[m.fxKey] = a / m.panel.atk;
    for (const [k, v] of [["def", p.防], ["mdef", p.魔防]]) { const base = (k === "mdef") === m.panel.magic ? m.panel.def : m.panel.other; if (v && base) c.fx[k] = v / base; } });
  S = T.btEvaluate();

  // ---------- 逐條對照 ----------
  const FIRST = /先於敵(?:軍|方)|晚於敵(?:軍|方)/, FIX = /固定傷害/, PRE = /戰鬥前|戰前|受到傷害時|受到傷害前|進入戰鬥前/;
  const FIELD = [[/驅散|偷取/, "驅散"], [/免疫/, "免疫"], [/護衛|承受所有攻擊/, "護衛"], [/無法(?:進行)?反擊|無法還擊/, "不能反擊"], [/致命|不會死亡|不屈/, "不死"], [/反彈/, "反彈"], [/護盾|抵擋/, "護盾"], [/被動技能[^，]*無法生效|技能失效|裝備[^，]*失效/, "封技能"], [/反擊2格|射程[+＋提]|可以反擊/, "反擊距離"], [/戰前[^，]*恢復|戰鬥前[^，]*恢復/, "戰前回血"], [/近戰(?:傷害)?減免/, "近戰減免"]];
  const DMG = /(?:攻擊|智力|防禦|魔防|攻防|雙防|全屬性|傷害|暴擊|技巧|剋制|克制)[^，]*?(?:提升|降低|增加|減少|翻倍|[+＋-])[^，]*?(?:\d+%)?|無視[^，]*(?:防禦|剋制|克制)|造成傷害[^，]*\d+%/;
  const LATER = /(?:戰鬥|戰|攻擊|傷害|擊殺|死亡|使用|釋放)後|行動結束|擊殺|消滅|部署|回合開始|回合結束|使用[^，]*技能|觸發再行動|再行動|戰鬥外/;
  const GIVE = /使[^，]*(?:友軍|目標|敵軍)|友軍(?:獲得|遭受)|令周圍/;
  const rawOk = (list, me, foe) => { let r = false; for (const e of list) { if (e.if.some(c => c[0] === "?")) { r = r || null; continue; } if (T.btFxOk(e, me, foe)) return true; } return r; };
  const words = e => e.if.map(c => ({ role: ["", "主動方", "被攻擊方", "護衛時"][c[1]], dist: c[1] === 2 ? "遠程" : "近戰", hp: `${{ all: "整隊", hero: "英雄", sol: "士兵" }[c[1]]}血量${c[2]}${c[3]}%`, foehp: `對手血量${c[1]}${c[2]}%`, alone: `${c[1]}格內沒友軍`, ally: `${c[1]}格內有友軍`, cover: c[1] ? "防禦地形" : "非防禦地形" })[c[0]] || c.join("")).join("、") || "無條件";
  // 科技：整條拿掉再算一次，傷害有變才是真的有算到
  const HITS = l => l.map(m => ["ss", "sh", "hs", "hh"].map(k => m.auto[k])), base = JSON.stringify(HITS(S));
  // 雙方同兵種時科技表是共用的，所以換上一份只給這一方用的分身：查表用分身的鍵，其他地方仍是原本的兵種編號
  const techOff = (s, sol, id) => {
    const real = sol.army_id, key = `lab${s}`, L = T.GAME.soldier_tech[String(real)], old = T.state.builds[s].soldierId;
    const run = conds => {
      T.GAME.soldier_tech[key] = { ...L, conditions: conds };
      T.SOL().set(-1 - s, { ...sol, army_id: { valueOf: () => real, toString: () => key, toJSON: () => real } }); T.state.builds[s].soldierId = -1 - s;
      try { return HITS(T.btEvaluate()); } finally { T.state.builds[s].soldierId = old; T.SOL().delete(-1 - s); delete T.GAME.soldier_tech[key]; }
    };
    if (JSON.stringify(run(L.conditions)) !== base) throw Error("科技檢查的分身和本尊算出來不同");
    return run(L.conditions.filter(q => q.id !== id));
  };
  const same = (a, b) => { const A = new Set(a), B = new Set(b); let n = 0; for (const c of A) if (B.has(c)) n++; return n / Math.min(A.size, B.size) >= 0.7; };
  const rows = [[], []], fixed = [0, 0], firsts = [[], []];
  S.forEach((me, s) => {
    const foe = S[1 - s], x = sc.side[s], b = me.b, sol = me.solRef, gone = sol && !me.sol, src = [];
    const add = (name, text, raw, tag) => { if (text) src.push({ name, text: String(text), raw: raw || [], tag }); };
    add("天賦", T.talentAtStar(b, me.hero, me.job).desc, null);
    const cast = me.hero.casting || {};
    if (b.star >= 6 && cast.skill_desc) add("鑄紋技", cast.skill_desc);
    if (x.heart !== "無") for (const h of T.getHeartMilestonesForBuild(b)) if (!h.isLv10) add(`大心Lv${h.lv}`, h.desc);
    for (const k of SL) { const e = T.EQUIP_MAP.get(Number(b[k])); if (e) add(e.name, e.skill_desc, RAW.equips[e.id]); }
    const res = T.RES_MAP.get(Number(b.resonanceId)); if (res) add(res.name, res.desc4);
    for (const id of b.passiveSkillIds) { const k = T.SKILL_MAP.get(Number(id)); add(k.name, k.desc.split("\n").filter(l => /^\[(?:被動|指揮)\]/.test(l)).join("\n"), RAW.skills[k.id]); }
    if (sol) add("士兵特性", sol.skill_desc, RAW.soldiers[sol.id], "士兵");
    if (sol) for (const q of ((T.GAME.soldier_tech || {})[String(sol.army_id)] || {}).conditions || []) { add(`科技・${q.name}`, q.desc.replace(/^所有[^，]*，/, ""), RAW.tech[q.id], "士兵"); src[src.length - 1].tech = q.id; }
    // 計算紀錄
    const recs = [], rec = (n, t, on, vals, kind, id) => recs.push({ n: String(n || "").replace(/^[^:]*:/, ""), t: norm(t), on, vals: vals.map(v => Math.abs(Number(v))).filter(v => v > 0), kind, id });
    const sh = T.getSharedMechanics(b, me.sol), own = me.sol ? T.btAs(me.role, T.btTarget({ armyTag: foe.tag }), () => T.getSoldierOwnItems(b, me.sol)) : { passives: [], conditions: [], sliders: [] };
    const sp = me.job.is_sp && me.job.talent_name; for (const p of sh.passives) rec(p.src === sp || p.src === me.hero.talent_name || /天賦/.test(p.src) ? "天賦" : p.src, p.desc || p.label, true, [p.val], "常駐");
    for (const p of own.passives) rec("士兵特性", p.desc || "", true, [p.val], "常駐");
    for (const c of me.conds) { const o = [...sh.conditions, ...own.conditions, ...sh.sliders, ...own.sliders].find(q => (q.id || q.name) === c.id); rec(c.src, c.desc, c.tag === "sl" ? c.val > 0 : c.on, o ? (o.effects || []).map(e => e.val ?? e.per) : nums(c.desc), c.tag === "sl" ? `${c.val} ${c.unit || "層"}` : "條件", c.id); }
    for (const c of own.conditions) if (!me.conds.some(q => q.id === c.id)) rec("士兵特性", c.desc, c.on, c.effects.map(e => e.val), "條件");
    for (const c of own.sliders) if (!me.conds.some(q => q.id === c.id)) rec("士兵特性", c.desc, c.cur > 0, c.effects.map(e => e.per), `${c.cur} ${c.unit || "層"}`);
    for (const c of me.cuts) rec(c.name, c.text, c.on, [c.val, ...nums(c.text)], c.sol && c.hero ? "減傷" : c.sol ? "減傷・士兵" : "減傷・英雄");
    for (const c of foe.cuts) if (/^對手/.test(c.name)) rec(c.name.slice(2), c.text, c.on, [c.val], "給對手");
    for (const [n, , fx] of T.btFxSources(me)) for (const e of fx) rec(n, "", T.btFxOk(e, me, foe), [e.v], e.w[0] === "f" ? "給對手" : "防禦");
    // 換成拆包條件再判一次
    const KIND = st => /^(?:buffPct|atkPct|magPct)/.test(st) ? ["atk", "mag"] : /^dmg(?:Gen|Phys|Mag)$/.test(st) ? ["dp", "dm"] : [];
    const clash = new Map();
    for (const c of [...sh.conditions, ...own.conditions]) {
      const shown = me.conds.find(q => q.id === c.id), on = shown ? shown.on : c.on, name = String(c.src || "").replace(/^[^:]*:/, ""), S1 = src.find(q => q.name === (name === "特性" ? "士兵特性" : name));
      if (!S1 || !S1.raw.length || on == null || (T.cfg.side[s].tr[c.id] != null)) continue;
      for (const e of c.effects || []) {
        const hit = S1.raw.filter(r => r.if.length && KIND(e.stat).includes(r.k) && r.w[0] !== "f" && near(Math.abs(r.v), Math.abs(e.val)));
        if (!hit.length) continue;
        const r = rawOk(hit, me, foe);
        if (r != null && r !== !!on) clash.set(`${S1.name}|${c.desc}`, `程式判「${on ? "成立" : "不成立"}」，拆包條件「${[...new Set(hit.map(words))].join(" 或 ")}」判「${r ? "成立" : "不成立"}」`);
      }
    }
    // 條件判斷：先攻
    const judgeFirst = cl => {
      let t = cl, ok = [], why = [];
      const eat = (re, f) => { const m = t.match(re); if (m) { t = t.replace(m[0], ""); const [v, w] = f(m); ok.push(v); why.push(w); } };
      eat(/部隊(?:的)?(?:生命值?|血量)(?:百分比)?高於(\d+)%時?/, m => [T.btHpPct(me).all > +m[1], `部隊血量 ${T.btHpPct(me).all.toFixed(1)}%`]);
      const p = sc.side[s].panel || {}, q = sc.side[1 - s].panel || {};
      for (const [zh, k] of [["防禦", "防"], ["技巧", "技"], ["魔防", "魔防"]]) eat(new RegExp(`(?:如果|若)?自身${zh}高於敵軍`), () => p[k] && q[k] ? [p[k] > q[k], `${zh} ${p[k]} 對 ${q[k]}`] : [null, `${zh}沒抄，不能比`]);
      eat(/若目標部隊的移動方式不是「飛行」/, () => [!foe.job.fly, foe.job.fly ? "對手會飛" : "對手不會飛"]);
      eat(/\[混合部隊\]友軍/, () => { const mix = !!sol && Number(me.job.army_id) !== Number(sol.army_id); return [mix, mix ? "混合部隊" : "不是混合部隊"]; });
      eat(/主動(?:攻擊)?進入戰鬥(?:前|時)?/, () => [me.role === "atk", me.role === "atk" ? "主動方" : "不是主動方"]);
      eat(/被攻擊進入戰鬥(?:前|時)?/, () => [me.role === "def", me.role === "def" ? "被攻擊方" : "不是被攻擊方"]);
      if (/^\[[^\]]+\]/.test(cl)) return [false, "召喚物的效果"];
      if (/若|如果|擁有|機率|狀態|當|處於|層/.test(t.split(/先於|晚於/)[0]) || /[”"]$/.test(cl.trim())) { ok.push(null); why.push("要看身上狀態或機率"); }
      return [ok.includes(false) ? false : ok.includes(null) ? null : true, why.join("、")];
    };
    // 文字對不上紀錄時，直接把被動、裝備或共鳴拿掉再算一次；傷害有變就是有算到
    const drop = name => {
      const o = T.state.builds[s], keep = { ...o }, k = ["eqWeapon", "eqArmor", "eqHelm", "eqAcc"].find(z => (T.EQUIP_MAP.get(Number(o[z])) || {}).name === name);
      if ((o.passiveSkillIds || []).some(i => (T.SKILL_MAP.get(Number(i)) || {}).name === name)) o.passiveSkillIds = o.passiveSkillIds.filter(i => T.SKILL_MAP.get(Number(i)).name !== name);
      else if (k && !/[+＋]\d+%/.test((T.EQUIP_MAP.get(Number(o[k])) || {}).skill_desc || "")) o[k] = 0; // 帶面板加成的裝備拿掉一定會變，不能這樣判
      else return "";
      const v = HITS(T.btEvaluate()); Object.assign(o, keep); T.btEvaluate();
      return JSON.stringify(v) !== base ? `打兵 ${v[s][0]}→${JSON.parse(base)[s][0]}、打本體 ${v[s][3]}→${JSON.parse(base)[s][3]}；被打 ${v[1 - s].join("/")}→${JSON.parse(base)[1 - s].join("/")}` : "";
    };
    // 科技：拿掉有沒有差、拆包條件成不成立，兩者要一致
    for (const q of src.filter(q => q.tech)) {
      const lv = (st, why, l) => rows[s].push({ st, name: q.name, cl: q.text, why, lv: l });
      if (gone) { lv("略過", "士兵已全滅", 0); continue; }
      const v = techOff(s, sol, q.tech), b0 = JSON.parse(base), at = v[s].some((n, i) => i < 2 && n !== b0[s][i]), df = v[1 - s].some((n, i) => i % 2 === 0 && n !== b0[1 - s][i]);
      const eff = [at && `打兵 ${v[s][0]}→${b0[s][0]}`, df && `被兵打 ${v[1 - s][0]}→${b0[1 - s][0]}、被英雄打 ${v[1 - s][2]}→${b0[1 - s][2]}`].filter(Boolean).join("；");
      const phys = !!(foe.sol && !foe.sol.magic) || foe.b.dmgType !== "magic", mag = !!(foe.sol && foe.sol.magic) || foe.b.dmgType === "magic";
      const g = [["攻擊", at, q.raw.filter(r => ["atk", "dp", "dm"].includes(r.k))], ["防守", df, q.raw.filter(r => (["df", "rp"].includes(r.k) && phys) || (["mdf", "rm"].includes(r.k) && mag))]];
      const bad = g.map(([zh, on, l]) => { if (!l.length) return ""; const ok = rawOk(l, me, foe); return ok != null && ok !== on && !(zh === "防守" && ok && [0, 2].every(i => b0[1 - s][i] <= 1)) ? `${zh}端程式${on ? "有算" : "沒算"}，但拆包條件「${[...new Set(l.map(words))].join(" 或 ")}」判${ok ? "成立" : "不成立"}` : ""; }).filter(Boolean);
      if (bad.length) lv("⚠不一致", bad.join("；"), 4); else lv(eff ? "成立" : "不成立", eff || "拿掉也沒差", eff ? 2 : 1);
    }
    T.btEvaluate();
    for (const q of src.filter(q => !q.tech)) for (const line of q.text.split("\n")) for (const cl of line.replace(/“[^”]*”/g, m => m.replace(/。/g, "，")).split(/[。；]/).map(c => c.trim().replace(/^\[(?:被動|指揮|\d件)\]/, ""))) {
      const n = norm(cl); if (n.length < 4 || /^[（(](?:上限|最高)/.test(cl.trim())) continue;
      const v = nums(cl), mine = recs.filter(r => r.n === q.name || (q.name === "鑄紋技" && /^鑄紋/.test(r.n)) || (q.name === "士兵特性" && sol && r.n === sol.name)).filter(r => /^反之/.test(cl) ? r.t && /不存在|不處於/.test(r.t) : !(r.t && /不存在|不處於/.test(r.t) && !/不存在|不處於/.test(n))); // 「反之」只對到解析後寫成「不存在…」的那一筆
      const hit = mine.filter(r => /^反之/.test(cl) || (r.t && (n.includes(r.t.slice(0, 14)) || r.t.includes(n.slice(0, 14)))) || (!r.t && r.vals.some(a => v.some(z => near(a, z)))) || (r.kind === "常駐" && !LATER.test(cl) && !GIVE.test(cl) && r.vals.some(a => v.some(z => near(a, z)))) || (r.t && r.vals.some(a => v.some(z => near(a, z))) && same(n, r.t)));
      const push = (st, why, lv) => rows[s].push({ st, name: q.name, cl: cl.trim(), why, lv });
      const cz = [...clash.entries()].find(([k]) => k.startsWith(q.name + "|") && (n.includes(norm(k.split("|")[1]).slice(0, 14)) || norm(k.split("|")[1]).includes(n.slice(0, 14)) || norm(cl).includes(norm(k.split("|")[1]))));
      const own0 = q.tag === "士兵" && gone;
      if (own0) { push("略過", "士兵已全滅", 0); continue; }
      if (FIRST.test(cl) && !/獲得[^，]*[:：]/.test(cl.split(/先於|晚於/)[0]) && !LATER.test(cl.split(/先於|晚於/)[0])) { const [ok, why] = judgeFirst(cl), late = /晚於/.test(cl); firsts[s].push({ ok, late }); 
        const neg = /(?:不會|無法)先於/.test(cl), core = "firstBy" in me && !late && !neg ? me.firstBy.includes(q.name === "鑄紋技" ? "鑄紋" : q.name) : null; // 頁面自己的判斷要和文字一致
        if (neg) { firsts[s].pop(); push("戰局", "對手不能先攻，頁面會自動處理", 2); continue; }
        if (core != null && ok != null && core !== ok && !me.foe.cfg.noFirst) { push("⚠不一致", `文字判${ok ? "會" : "不會"}先攻（${why}），頁面判${core ? "會" : "不會"}`, 4); continue; }
        if (core != null) { firsts[s].pop(); firsts[s].push({ ok: core || ok, late }); if (core) { push("戰局", `先攻：${why || "成立"}，頁面已自動計入`, 3); continue; } }
        push(ok === true ? "戰局" : ok === false ? "不成立" : "待確認", `${late ? "後攻" : "先攻"}：${why || "沒有前提"}`, ok === false ? 1 : 3); continue; }
      if (FIX.test(cl) && "firstBy" in me && T.btActive) { // 新版頁面：固傷讀拆包
        const on = T.btActive(me, "fix").some(z => z[0] === q.name), any = T.btFxSources(me).some(z => z[0] === q.name && z[2].some(e => e.k === "fix"));
        if (on) { push("戰局", "戰前固傷，頁面已算進損血", 3); continue; }
        if (any && !/機率|後/.test(cl.split("造成")[0])) { push("不成立", "固傷條件這場不成立", 1); continue; }
      }
      const fx = cl.match(/(?:進入戰鬥前|戰鬥前|戰前)[^。]*?造成(\d+)%當前生命的\[?固定傷害/);
      if (fx) { fixed[1 - s] += Number(fx[1]); push("戰局", `戰前固傷 ${fx[1]}%，攻守都會觸發，已算進分配`, 3); continue; }
      if (cz) { push("⚠不一致", cz[1], 4); if (!DMG.test(cl)) continue; else continue; }
      const later = LATER.test(cl) && !PRE.test(cl.split("，")[0]), chance = /機率|隨機/.test(cl);
      if (!hit.some(r => r.on) && /^(?:(?:攻擊|智力|防禦|魔防|生命|技巧|全屬性|攻防|雙防)[、，]?)+(?:額外)?(?:提升|[+＋])\d+%$/.test(cl.trim())) { push("面板", "已含在面板值", 0); continue; }
      // 攻守方向就不對的，不必再看
      if (me.role === "atk" && /^(?:部隊)?(?:被|受到|遭受)[^，]{0,4}攻擊/.test(cl.trim()) || me.role === "def" && /^(?:部隊)?主動(?:攻擊)?/.test(cl.trim())) { push("不成立", me.role === "atk" ? "這場是主動方" : "這場是被攻擊方", 1); continue; }
      if (/每移動[1一]?格/.test(cl) && /遭受傷害(?:降低|減少)/.test(cl) && me.role === "atk" && !LATER.test(cl)) { // 減傷要跟著格數變
        const c = T.cfg.side[s], old = c.move, at = n => { c.move = n; return JSON.stringify(HITS(T.btEvaluate())[1 - s]); }, flat = at(1) === at(3); c.move = old; T.btEvaluate();
        if (flat) { push("⚠不一致", "改變移動格數，對方傷害卻不變", 4); continue; }
      }
      const f = FIELD.filter(([re]) => re.test(cl)).map(z => z[1]);
      if (hit.length) { const on = hit.filter(r => r.on), k = [...new Set((on.length ? on : hit).map(r => r.kind))].join("、"); push(on.length ? "成立" : "不成立", k, on.length ? 2 : 1); if (f.length && PRE.test(cl)) push("戰局", f.join("、") + "：戰前就會發生，模型不處理", 3); continue; }
      if (later && !(/獲得/.test(cl) && DMG.test(cl))) { push("戰後", "這場不影響", 0); continue; }
      if (later || (/獲得/.test(cl) && DMG.test(cl))) { push("狀態", "如果身上已經有就會影響，請看狀態圖示", 2); continue; }
      if (GIVE.test(cl) && !/戰鬥|戰前/.test(cl)) { push("給別人", "這場不影響自己", 0); continue; }
      if (f.length) { const war = /戰|攻擊|傷害/.test(cl) && !/冷卻|狀態變為|不可(?:免疫|驅散)[^，]*）?$/.test(cl); push(war ? "戰局" : "其他", f.join("、") + (chance ? "（有機率）" : ""), war && /驅散|不能反擊|封技能|反擊距離|護盾|反彈|戰前回血/.test(f.join()) ? 3 : 1); continue; }
      if (/冷卻|對友軍釋放|遭受固定傷害|^（|暴擊率降低/.test(cl) && !/進入戰鬥時[^，]*(?:攻擊|防禦|傷害)/.test(cl)) { push("其他", "不影響這一場的傷害", 0); continue; }
      if (DMG.test(cl) && q.text.split(/[。；\n]/).filter(z => DMG.test(z)).length === 1) { const w = drop(q.name); if (w) { push("成立", `拿掉有差：${w}`, 2); continue; } }
      if (/生命越高|血量越高/.test(cl) && q.name === "士兵特性" && mine.some(z => /階/.test(z.kind))) { const z = mine.find(z => /階/.test(z.kind)); push(z.on ? "成立" : "不成立", z.kind, z.on ? 2 : 1); continue; }
      if (DMG.test(cl) || (FIX.test(cl) && !later)) { const nk = /範圍(?:技能|傷害)|技能(?:造成)?傷害|暴擊|治療|技巧/.test(cl) && !/(?:攻擊|防禦|魔防|智力|攻防|全屬性)[^，]*\d+%/.test(cl); push(nk ? "其他" : "沒算", nk ? "只影響技能、暴擊或治療" : (FIX.test(cl) ? "固定傷害，要自己加到損血；" : "") + (chance ? "有機率，模型不算" : FIX.test(cl) ? "" : "計算核心沒有對應的紀錄"), nk ? 0 : 3); continue; }
      push("其他", "不影響傷害", 0);
    }
    if (!x.skills) {
      const l = me.hero.skills.map(i => T.SKILL_MAP.get(Number(i))).filter(k => k && /\[被動\]/.test(k.desc || "")).map(k => [k.name, k.desc.split("\n").filter(z => /^\[(?:被動|指揮)\]/.test(z)).join(" ").replace(/^\[被動\]/, "")]).filter(([, d]) => d.split(/[。；]/).some(c => (DMG.test(c) || FIRST.test(c) || PRE.test(c)) && !(LATER.test(c) && !PRE.test(c))));
      need(s, "沒抄技能。" + (l.length ? "會影響這場的被動有：" : "沒有會影響這場的被動")); for (const [n, d] of l) ask.push(`      ・${n}：${d.slice(0, 90)}`);
      for (const [n, d] of l) for (const c of d.split(/[。；]/)) if (FIRST.test(c) && !LATER.test(c.split(/先於|晚於/)[0])) { const [ok, why] = judgeFirst(c); if (ok !== false) ask.push(`      ★ 如果有帶「${n}」就可能先攻（${why}）`); }
    }
    for (const w of me.warn || []) need(s, w);
  });

  // ---------- 射程、士兵面板對帳 ----------
  const REACH = /反擊(?:射程)?[^，。；]{0,3}2格|2格距離的遠[端程]攻擊進行反擊|(?:部隊|英雄)的?(?:普通攻擊)?射程(?:[+＋]|提升)|普通攻擊射程(?:[+＋]|提升)|反擊射程(?:[+＋]|提升)/;
  const FIGHT = new Set(["role", "dist", "near", "foes", "foe<", "foe>", "foe=", "foe>=", "foehp", "move<=", "foearmy", "foetag", "sex", "dmg", "stat>", "foedeb", "moved", "foemoved", "cast", "normal"]);
  const inFight = (list, text) => list && list.length ? list.some(c => FIGHT.has(c[0])) : /主動|被[^，]*攻擊|進入戰鬥|戰鬥時|交戰|對戰|攻擊[^，]*時|移動/.test(text || "");
  S.forEach((me, s) => {
    const x = sc.side[s], b = me.b, bad = (name, cl, why) => rows[s].push({ st: "⚠不一致", name, cl, why, lv: 4 });
    if (x.ctr2 && me.job.is_melee && !x.act) {
      const text = [T.talentAtStar(b, me.hero, me.job).desc, (me.hero.casting || {}).skill_desc, ...SL.map(k => (T.EQUIP_MAP.get(Number(b[k])) || {}).skill_desc), ...b.passiveSkillIds.map(i => (T.SKILL_MAP.get(Number(i)) || {}).desc)].join("\n");
      if (!REACH.test(text)) bad("隔2格出手", "是", "近戰職業，天賦、裝備、被動都沒寫反擊 2 格或射程加成；面板射程可能只是士兵的");
    }
    if (me.sol && !x.field && !x.old) need(s, "沒寫戰場士兵面板，漏算的天賦或光環抓不到");
    if (!me.sol || !x.field) return;
    const sh = T.getSharedMechanics(b, me.sol), own = T.btAs(me.role, T.btTarget({ armyTag: S[1 - s].tag }), () => T.getSoldierOwnItems(b, me.sol)), tech = ((T.GAME.soldier_tech || {})[String(me.sol.army_id)] || {}).conditions || [];
    // 攻擊：把計算紀錄的每個來源分成「常駐」與「進戰才有」
    const war = [], spot = []; // [來源, 數值]；spot 是看旁邊有沒有友軍的，移動前後會變
    const POS = l => (l || []).some(c => c[0] === "alone" || (c[0] === "ally" && c[1] < 99));
    for (const c of [...sh.conditions, ...own.conditions]) { const q = tech.find(q => String(c.id).startsWith(`tech${q.id}_`)), l = q ? (RAW.tech[q.id] || []).flatMap(r => r.if) : c.if; if (inFight(l, c.desc || c.cond) || POS(l)) for (const e of c.effects || []) (inFight(l, c.desc || c.cond) ? war : spot).push([String(c.src || c.name || "士兵特性").replace(/^[^:]*:/, ""), Math.abs(e.val), c.desc || c.cond || ""]); }
    for (const c of [...sh.sliders, ...own.sliders]) if (/移動/.test((c.descs || [c.desc]).join(" "))) war.push([c.name, null, ""]);
    const r = T.btAs(me.role, T.btTarget({ armyTag: S[1 - s].solTag }), () => T.calcSoldierDamage(b, T.btTarget({ armyTag: S[1 - s].solTag }), "normal"));
    const src = (r.bn.sources.buffPct || []).map(q => typeof q === "string" ? q : `${q.label || q.name || q.src || ""}${q.val ?? ""}`).map(t => { const m = t.match(/^(.*?)\s*[+＋]?(-?[\d.]+)%?$/); return m ? [m[1], Number(m[2])] : [t, 0]; });
    const inList = (l, [n, v]) => l.some(w => (w[0] === n || n.includes(w[0]) || w[0].includes(n)) && (w[1] == null || near(w[1], v)));
    const stay = src.filter(q => !inList(war, q)).map(q => [...q, inList(spot, q)]);
    // 防禦、魔防：直接看拆包條件
    const def = k => { const l = []; for (const [n, , fx] of T.btFxSources(me)) for (const e of fx) if (((e.w === "s" && e.k === k) || e.k === (k === "df" ? "adf" : "amd")) && !e.if.some(c => FIGHT.has(c[0])) && T.btFxOk(e, me, S[1 - s])) l.push([n, e.v, POS(e.if)]);
      for (const q of tech) for (const e of RAW.tech[q.id] || []) if (e.k === k && e.w !== "f" && !e.if.some(c => FIGHT.has(c[0])) && T.btFxOk(e, me, S[1 - s])) l.push([q.name, e.v, POS(e.if)]);
      if (b.commonBuffs.fb) l.push(["超絕", k === "df" ? 20 : 30]); return l; };
    [["攻擊", "sat", stay], ["防禦", "sdf", def("df")], ["魔防", "smd", def("mdf")]].forEach(([zh, k, l], i) => {
      const seen = x.field[i], body = T.cfg.side[s].v[k]; if (!seen || !body) return;
      const real = (seen / body - 1) * 100, got = l.reduce((a, q) => a + q[1], 0), list = l.map(q => `${q[0]}${q[1] >= 0 ? "+" : ""}${q[1]}`).join("、") || "無";
      const move = l.filter(q => q[2]).reduce((a, q) => a.flatMap(z => [z, [...z, q]]), [[]]).find(z => z.length && Math.abs(real - got + z.reduce((a, q) => a + q[1], 0)) <= 1);
      if (Math.abs(real - got) > 1 && move) say(`對帳｜${"攻守"[s]} 士兵${zh} 面板 +${real.toFixed(1)}%＝${list}，扣掉看位置的 ${move.map(q => `${q[0]}+${q[1]}`).join("、")}（移動前後旁邊友軍不同）`);
      else if (Math.abs(real - got) > 1) bad("戰場士兵面板", `${zh} ${seen}／準備畫面 ${body}＝${real >= 0 ? "+" : ""}${real.toFixed(1)}%`, `工具算常駐 ${got >= 0 ? "+" : ""}${got}%（${list}），差 ${(real - got).toFixed(1)}%。查天賦層數、旁邊友軍的指揮、圖示`);
      else say(`對帳｜${"攻守"[s]} 士兵${zh} 面板 +${real.toFixed(1)}%＝${list}`);
    });
  });

  // ---------- 先攻、固傷 ----------
  S.forEach((m, s) => {
    const x = sc.side[s], auto = firsts[s].some(f => f.ok && !f.late), late = firsts[s].some(f => f.ok && f.late), maybe = firsts[s].some(f => f.ok === null);
    if (x.first == null && maybe && !auto) need(s, "先攻無法自動判斷，請寫「先攻=是」或「先攻=否」；目前當作否");
    m.unit.first = (x.first ?? ("firstBy" in m ? !!m.unit.first : auto)) ? 1 : 0; if (late) m.unit.late = 1;
    if (m.cut0 && !Array.isArray(m.cut0)) m.cut0 = [m.cut0.sol, m.cut0.hero];
    else if (fixed[s] && !("firstBy" in m)) { const p = fixed[s] / 100 * 0.92, u = m.unit; m.cut0 = [Math.round(m.total[0] * p), Math.round(u.hhp * p)]; u.hhp -= m.cut0[1]; m.total = [m.total[0] - m.cut0[0], u.hhp];
      if (m.sol) { const l = u.alive || [...Array(10).keys()]; u.hps = Object.fromEntries(l.map(i => [i, ((u.hps || {})[i] ?? u.hp) * (1 - p)])); u.alive = l; } }
  });
  const R = T.btRun(S, sc.runs || 300);

  // ---------- 輸出 ----------
  const nm = m => `${m.hero.name}${m.sol ? "＋" + m.sol.name : m.solRef ? "（士兵全滅）" : ""}`;
  say(`${nm(S[0])} 主動打 ${nm(S[1])}，${sc.dist > 1 ? "隔 2 格" : "貼身"}`);
  const tops = rows.map(l => l.filter(r => r.lv >= 3));
  say(`\n【一定要看】${tops.flat().length} 條`);
  tops.forEach((l, s) => l.sort((a, b) => b.lv - a.lv).forEach(r => say(`  ${"攻守"[s]}｜${r.st}｜${r.name}：${r.cl}\n        → ${r.why}`)));
  say(`\n【待補／待確認】${ask.filter(a => !/^ /.test(a)).length} 項`); ask.forEach(a => say("  " + a));
  if (all) { // 對帳用：士兵攻擊的每個來源、每條減傷
    say("\n【明細】");
    S.forEach((m, s) => {
      const r = m.sol && T.btAs(m.role, T.btTarget({ armyTag: S[1 - s].solTag }), () => T.calcSoldierDamage(m.b, T.btTarget({ armyTag: S[1 - s].solTag }), "normal"));
      if (r) say(`  ${"攻守"[s]} 士兵 本體 ${T.cfg.side[s].v.sat || Math.round(r.stat.body)} 指揮 ${(+(T.cfg.side[s].v.cat ?? r.stat.cmd.total)).toFixed(1)}%；` + ["buffPct", "dmgGen", "restrain"].filter(k => r.bn[k]).map(k => `${{ buffPct: "攻擊", dmgGen: "增傷", restrain: "克制" }[k]} ${+r.bn[k].toFixed(2)}%＝${(r.bn.sources[k] || []).map(q => typeof q === "string" ? q : `${q.src ?? q.name ?? q[0]} ${q.val ?? q[1]}`).join("、")}`).join("；"));
      say(`  ${"攻守"[s]} 減傷 ` + (m.cuts.filter(c => c.on).map(c => `${c.name} ${c.val}%${c.mul ? "（另乘）" : ""}${c.hero && c.sol ? "" : c.hero ? "・英雄" : "・士兵"}`).join("、") || "無") + "（科技減傷另計）");
    });
  }
  if (all && window.__dbg) [...new Set(window.__dbg.slice(-24))].forEach(x => say("  算式 " + x)); // 用 --核心 指到有加 __dbg 的核心才會印
  say("\n【每下傷害】        兵打兵  兵打本體  英打兵  英打本體");
  S.forEach((m, s) => say(`  ${"攻守"[s]} ${nm(m)}  ${m.auto.ss}  ${m.auto.sh}  ${m.auto.hs}  ${m.auto.hh}`));
  say(`\n【損血】${S.map((m, s) => m.unit.first ? `${m.hero.name}先攻，` : "").join("")}中位數（5～95%）`);
  R.loss.forEach((r, k) => { const m = S[k >> 1]; if (r.tot > 0) say(`  ${"攻守"[k >> 1]} ${k & 1 ? "本體" : "士兵"}  ${Math.round(r.mid)}（${Math.round(r.lo)}～${Math.round(r.hi)}）／${Math.round(r.tot)}${m.cut0 ? `，另有戰前固傷 ${m.cut0[k & 1]}` : ""}${m.heal0 && (k & 1 ? m.heal0.hero : m.heal0.sol) ? `，已含戰前回血 ${k & 1 ? m.heal0.hero : m.heal0.sol}` : ""}${r.dead > 0 ? `，死光 ${Math.round(r.dead * 100)}%` : ""}`); });
  S.forEach((m, s) => say(`  ${"攻守"[s]} 命中 兵打兵 ${R.hits[4 * s]}、兵打本體 ${R.hits[4 * s + 1]}、英打兵 ${R.hits[4 * s + 2]}、英打本體 ${R.hits[4 * s + 3]}`));
  say("\n【逐條文字】" + (all ? "" : "只列會影響這場的；加 --全部 看其餘"));
  rows.forEach((l, s) => { const use = l.filter(r => all || r.lv === 1 || r.lv === 2); say(`  ${"攻守"[s]} ${S[s].hero.name}（共 ${l.length} 句，略過 ${l.length - use.length - (all ? 0 : tops[s].length)} 句無關的）`); use.forEach(r => say(`    ${r.st}｜${r.name}：${r.cl.slice(0, all ? 200 : 80)}｜${r.why}`)); });
  return out.join("\n");
};
