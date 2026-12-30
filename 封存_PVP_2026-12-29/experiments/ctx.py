"""對話 context 用量統計：python experiments/ctx.py 對話.jsonl [起始時間 ISO，UTC]
每個請求的 context 大小取 usage；各工具的輸出以字元數計，圖片另計張數。"""
import json, sys, collections
since = sys.argv[2] if len(sys.argv) > 2 else ""
name, chars, imgs, calls = {}, collections.Counter(), collections.Counter(), collections.Counter()
ctx, out, big = {}, {}, []
for line in open(sys.argv[1], encoding="utf8"):
    try: o = json.loads(line)
    except ValueError: continue
    ts, m = o.get("timestamp") or "", o.get("message") or {}
    c = m.get("content")
    for b in c if isinstance(c, list) else []:
        if b.get("type") == "tool_use": name[b["id"]] = (b["name"].split("__")[-1], str((b.get("input") or {}).get("description") or "")[:40])
    if ts < since or o.get("isSidechain"): continue
    u = m.get("usage")
    if u and m.get("id"):
        ctx[m["id"]] = (ts, sum(u.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")))
        out[m["id"]] = u.get("output_tokens") or 0
    for b in c if isinstance(c, list) else []:
        if b.get("type") != "tool_result": continue
        n, d = name.get(b.get("tool_use_id"), ("?", "")); r = b.get("content"); r = r if isinstance(r, list) else [{"type": "text", "text": str(r or "")}]
        k = sum(len(x.get("text") or "") for x in r); calls[n] += 1; chars[n] += k; imgs[n] += sum(x.get("type") == "image" for x in r); big.append((k, n, d))
v = sorted(ctx.values())
if v: print(f"請求 {len(v)} 次；context {v[0][1]:,} → {v[-1][1]:,}，最高 {max(x[1] for x in v):,}；輸出合計 {sum(out.values()):,} token；{v[0][0]}～{v[-1][0]}")
for n, k in chars.most_common(): print(f"  {n}: {calls[n]} 次，{k:,} 字元，圖 {imgs[n]} 張")
print("最長：" + "；".join(f"{k:,} {n} {d}" for k, n, d in sorted(big, reverse=True)[:5]))
