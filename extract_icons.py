#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Extract crisp 64x64 WebP thumbnails for Heroes, Equips, Skills/Talents, Armies, and Enchants
directly from Langrisser PC UnityFS AssetBundles (preferring AppData hotfix cache over StreamingAssets).
"""

import json
import struct
from pathlib import Path
from PIL import Image
import extract_game_data as e

OUT_DIR = Path(__file__).resolve().parent / "icons"
DATA_JSON = Path(__file__).resolve().parent / "langrisser_calc_data.json"
ICON_SIZE = 64
WEBP_QUALITY = 82

EXTRA_UI_ICONS = [
    "Buff_AtkUp",
    "Passive_AuraAtkUp",
    "SuperBuff_Light1",
    "Skill_PalCrash",
    "Skill_Inspire",
    "Skill_ValBuff",
    "Buff_DefUp",
    "Buff_DefDown",
    "Buff_MDefDown",
    "Passive_BreakDef",
    "Buff_Dot",
    "Buff_Crit",
    "Buff_CritDamageUp",
    "Icon_Terrain_Grassland",
    "Icon_Terrain_Mountainous",
    "Icon_Terrain_Woods",
    "Icon_Terrain_Wall",
]

ICON_BUNDLES = [
    "ui_icon_equip_abs",
    "begin_ui_icon_equip_abs",
    "ui_icon_skill_abs",
    "begin_ui_icon_skill_abs",
    "ui_icon_skill2_abs",
    "begin_ui_icon_skill2_abs",
    "ui_icon_headbattle_abs",
    "begin_ui_icon_headbattle_abs",
    "ui_icon_head_abs",
    "begin_ui_icon_head_abs",
    "ui_icon_army_abs",
    "begin_ui_icon_army_abs",
    "ui_icon_rune_abs",
    "begin_ui_icon_rune_abs",
    "ui_icon_enchantment_abs",
    "begin_ui_icon_enchantment_abs",
    "ui_terrainimage_abs",
    "begin_ui_terrainimage_abs",
    "ui_icon_keyword_abs",
    "begin_ui_icon_keyword_abs",
]


def find_bundle_files(game_dir: Path, names):
    base_dir = game_dir / "client" / "Langrisser_Data" / "StreamingAssets" / "ExportAssetBundle"
    cache_root = Path.home() / "AppData" / "LocalLow" / "Unity" / "BlackJack_夢幻模擬戰"
    paths = []
    for name in names:
        candidates = []
        base_f = base_dir / f"{name}.b"
        if base_f.is_file():
            candidates.append((base_f.stat().st_mtime, base_f))
        cdir = cache_root / name
        if cdir.is_dir():
            for sub in cdir.iterdir():
                df = sub / "__data"
                if df.is_file():
                    candidates.append((df.stat().st_mtime, df))
        if candidates:
            # Sort oldest -> newest so newer hotfixes overwrite older ones
            candidates.sort(key=lambda x: x[0])
            # Take latest only (and base if different? Usually latest full bundle supersedes base,
            # but we can read base then latest if needed; actually in Langrisser each cache bundle is complete)
            paths.append((name, candidates[-1][1]))
    return paths


def read_all_serialized_objects(sf: bytes):
    if len(sf) < 20:
        return []
    r = e.Reader(sf, big_endian=True)
    _meta = r.u32()
    _fsz = r.u32()
    ver = r.u32()
    doff = r.u32()
    if ver < 6 or ver > 40:
        return []
    be = r.byte() != 0 if ver >= 9 else True
    if ver >= 9:
        r.p += 3
    if ver >= 22:
        _meta = r.u32()
        _fsz = r.i64()
        doff = r.i64()
        r.i64()
    s = e.Reader(sf, big_endian=be)
    s.p = r.p
    if ver >= 7:
        s.cstr()
    if ver >= 8:
        s.i32()
    has_tt = (s.byte() != 0) if ver >= 13 else True

    def skip_tt():
        nc = s.i32()
        sb = s.i32()
        nsz = 32 if ver >= 19 else 24
        s.p += nc * nsz + sb

    tc = s.i32()
    types = []
    for _ in range(tc):
        cid = s.i32()
        if ver >= 16:
            s.byte()
        sidx = s.i16() if ver >= 17 else -1
        if ver >= 13:
            if (ver < 16 and cid < 0) or (ver >= 16 and cid == 114):
                s.p += 16
            s.p += 16
        if has_tt:
            skip_tt()
            if ver >= 21:
                dc = s.i32()
                s.p += 4 * dc
        types.append(cid)

    oc = s.i32()
    objs = []
    for _ in range(oc):
        s.align(4)
        pid = s.i64()
        bstart = (s.i64() if ver >= 22 else s.u32()) + doff
        bsz = s.u32()
        tid = s.i32()
        cid = types[tid] if 0 <= tid < len(types) else -1
        if cid in (28, 213, 687078895):  # Texture2D, Sprite, SpriteAtlas
            objs.append((pid, cid, sf[bstart : bstart + bsz]))
    return objs


def parse_sprite_key(raw: bytes):
    if len(raw) < 92:
        return None, None
    nl = struct.unpack_from("<I", raw, 0)[0]
    if nl == 0 or nl > 256:
        return None, None
    name = raw[4 : 4 + nl].decode("utf-8", "replace")
    pos = (4 + nl + 3) & ~3
    # Sprite fields: m_Rect(16) + m_Offset(8) + m_Border(16) + m_PixelsToUnits(4) + m_Pivot(8) + m_Extrude(4) + m_IsPolygon(1+3pad) = 60 bytes
    kpos = pos + 60
    if kpos + 24 > len(raw):
        return name, None
    return name, raw[kpos : kpos + 24]


def parse_sprite_atlas(raw: bytes):
    a = e.Reader(raw, big_endian=False)
    nl = a.u32()
    a.p = (4 + nl + 3) & ~3
    ps_cnt = a.i32()
    a.p += ps_cnt * 12  # vector<PPtr>
    nm_cnt = a.i32()
    for _ in range(nm_cnt):
        l = a.u32()
        a.p = (a.p + l + 3) & ~3
    rd_cnt = a.i32()
    rd_map = {}
    for _ in range(rd_cnt):
        if a.p + 108 > len(raw):
            break
        key = raw[a.p : a.p + 24]
        a.p += 24
        _tfid, tex_pid = a.i32(), a.i64()
        _afid, _atex_pid = a.i32(), a.i64()
        rx, ry, rw, rh = struct.unpack_from("<4f", raw, a.p)
        a.p += 16  # textureRect
        a.p += 8   # textureRectOffset
        a.p += 8   # atlasRectOffset
        a.p += 16  # uvTransform
        a.p += 4   # downscaleMultiplier
        a.p += 4   # settingsRaw
        sec_cnt = a.i32()
        for _ in range(sec_cnt):
            a.p += 12  # PPtr
            sl = a.u32()
            a.p = (a.p + sl + 3) & ~3
        rd_map[key] = (tex_pid, rx, ry, rw, rh)
    return rd_map


def parse_and_decode_texture2d(raw: bytes, res_map: dict):
    if len(raw) < 64:
        return None, None
    nlen = struct.unpack_from("<I", raw, 0)[0]
    if nlen == 0 or nlen > 256 or 4 + nlen + 40 > len(raw):
        return None, None
    name = raw[4 : 4 + nlen].decode("utf-8", "replace")
    pos = (4 + nlen + 3) & ~3

    # Unity 2022 Texture2D header after name:
    # m_ForcedFallbackFormat(i32), m_DownscaleFallback(u8), m_IsAlphaChannelOptional(u8), pad(2)
    # m_Width(i32), m_Height(i32), m_CompleteImageSize(i32), m_MipsStripped(i32), m_TextureFormat(i32), m_MipCount(i32)
    _forced, _flags, w, h, img_size, _mips_stripped, tex_fmt, _mip_cnt = struct.unpack_from("<8i", raw, pos)
    if w <= 0 or h <= 0 or w > 4096 or h > 4096:
        return name, None

    # Find embedded image data OR StreamingInfo at the end
    # Locate image_data byte vector (or StreamingInfo path ending in .resS)
    tex_bytes = None
    # Check StreamingInfo at tail: path string ends with .resS (aligned to 4)
    res_idx = raw.rfind(b".resS")
    if res_idx > 0:
        # Walk back to find length-prefixed path string
        # StreamingInfo layout: offset(u64), size(u32), path_len(u32), path_bytes
        for back in range(res_idx - 120, res_idx):
            if back < 16:
                continue
            plen = struct.unpack_from("<I", raw, back)[0]
            if back + 4 + plen <= len(raw) and raw[back + 4 : back + 4 + plen].endswith(b".resS"):
                # Validate offset and size just before back
                off, sz = struct.unpack_from("<QI", raw, back - 12)
                if sz == img_size and sz > 0:
                    path_str = raw[back + 4 : back + 4 + plen].decode("utf-8", "replace")
                    res_name = path_str.split("/")[-1]
                    buf = res_map.get(res_name)
                    if buf and off + sz <= len(buf):
                        tex_bytes = buf[off : off + sz]
                    break

    if tex_bytes is None:
        # Check inline image_data (length == img_size)
        # Search for pack("<I", img_size) followed by img_size bytes
        marker = struct.pack("<I", img_size)
        idx = raw.find(marker, pos + 32)
        if idx > 0 and idx + 4 + img_size <= len(raw):
            tex_bytes = raw[idx + 4 : idx + 4 + img_size]

    if not tex_bytes:
        return name, None

    try:
        if tex_fmt == 25:  # BC7
            img = Image.frombytes("RGBA", (w, h), tex_bytes, "bcn", 7)
        elif tex_fmt == 12:  # DXT5 / BC3
            img = Image.frombytes("RGBA", (w, h), tex_bytes, "bcn", 3)
        elif tex_fmt == 10:  # DXT1 / BC1
            img = Image.frombytes("RGBA", (w, h), tex_bytes, "bcn", 1)
        elif tex_fmt == 4:  # RGBA32
            img = Image.frombytes("RGBA", (w, h), tex_bytes, "raw", "RGBA")
        elif tex_fmt == 3:  # RGB24
            img = Image.frombytes("RGB", (w, h), tex_bytes, "raw", "RGB").convert("RGBA")
        elif tex_fmt == 5:  # ARGB32
            img = Image.frombytes("RGBA", (w, h), tex_bytes, "raw", "ARGB")
        else:
            return name, None
        img = img.transpose(Image.FLIP_TOP_BOTTOM)
        return name, img
    except Exception:
        return name, None


def run_extract_icons(
    game_dir: str | Path | None = None,
    out_dir: str | Path | None = None,
    only_missing: bool = False,
) -> tuple[int, int]:
    base_dir = Path(out_dir).resolve() if out_dir else e._default_app_dir()
    icons_dir = base_dir / "icons"
    data_json = base_dir / "langrisser_calc_data.json"
    game_path = Path(game_dir) if game_dir else Path(e.DEFAULT_GAME_DIR)

    if not data_json.exists():
        raise FileNotFoundError(f"Missing {data_json}; run extract_game_data first.")
    data = json.loads(data_json.read_text(encoding="utf-8"))

    needed = set()
    for h in data.get("heroes", []):
        if h.get("icon"):
            needed.add(h["icon"])
        if h.get("talent_icon"):
            needed.add(h["talent_icon"])
        for j in h.get("jobs", []):
            if j.get("talent_icon"):
                needed.add(j["talent_icon"])
    for eq in data.get("equips", []):
        if eq.get("icon"):
            needed.add(eq["icon"])
    for sk in data.get("skills", {}).values():
        if sk.get("icon"):
            needed.add(sk["icon"])
    for r in data.get("resonances", []):
        if r.get("icon"):
            needed.add(r["icon"])
    for aicon in data.get("army_icons", {}).values():
        if aicon:
            needed.add(aicon)
    for fac in data.get("factions", []):
        if fac.get("icon"):
            needed.add(fac["icon"])
    for x in EXTRA_UI_ICONS:
        needed.add(x)

    print(f"Total unique icon stems needed: {len(needed)}")
    icons_dir.mkdir(parents=True, exist_ok=True)

    # Case-insensitive lookup -> canonical stem
    needed_lower = {s.lower(): s for s in needed}
    extracted = set()
    if only_missing:
        for stem in needed:
            if (icons_dir / f"{stem}.webp").exists():
                extracted.add(stem)
        if len(extracted) == len(needed):
            print(f"All {len(needed)} icons already exist in {icons_dir.name}/, skipped.")
            return len(extracted), len(needed)
        print(f"Existing icons: {len(extracted)}/{len(needed)}, extracting {len(needed) - len(extracted)} missing ...")
    total_bytes = 0

    bundles = find_bundle_files(game_path, ICON_BUNDLES)
    # Prefer newest / largest live bundles first so stale placeholder stubs never shadow real icons
    bundles.sort(key=lambda item: (item[1].stat().st_mtime, item[1].stat().st_size), reverse=True)
    print(f"Scanning {len(bundles)} icon AssetBundles (newest first) ...")
    for bname, bpath in bundles:
        remaining = len(needed) - len(extracted)
        if remaining == 0:
            break
        try:
            files = e.read_bundle(bpath.read_bytes())
        except Exception as ex:
            print(f"  [WARN] Failed to read {bname}: {ex}")
            continue
        res_map = {n: d for n, d in files if n.endswith(".resS") or n.endswith(".resource")}
        hit = 0
        for fname, fdata in files:
            if fname.endswith(".resS") or fname.endswith(".resource") or len(fdata) < 20:
                continue
            objs = read_all_serialized_objects(fdata)
            tex_raw_by_pid = {}
            sprites = []
            atlases = []
            for pid, cid, raw in objs:
                if cid == 28:
                    tex_raw_by_pid[pid] = raw
                elif cid == 213:
                    sprites.append((pid, raw))
                elif cid == 687078895:
                    atlases.append(raw)

            # 1) Direct Texture2D matches
            for pid, raw in tex_raw_by_pid.items():
                if len(raw) < 16:
                    continue
                nlen = struct.unpack_from("<I", raw, 0)[0]
                if nlen == 0 or nlen > 256 or 4 + nlen > len(raw):
                    continue
                tname = raw[4 : 4 + nlen].decode("utf-8", "replace")
                canon = needed_lower.get(tname.lower())
                if not canon or canon in extracted:
                    continue
                _, img = parse_and_decode_texture2d(raw, res_map)
                if img is None:
                    continue
                if img.width != ICON_SIZE or img.height != ICON_SIZE:
                    img = img.resize((ICON_SIZE, ICON_SIZE), Image.Resampling.LANCZOS)
                out_path = icons_dir / f"{canon}.webp"
                img.save(out_path, "WEBP", quality=WEBP_QUALITY, method=4)
                total_bytes += out_path.stat().st_size
                extracted.add(canon)
                hit += 1

            # 2) SpriteAtlas matches (crops individual Sprites from atlas Texture2D)
            if atlases and sprites:
                rd_map = {}
                for araw in atlases:
                    rd_map.update(parse_sprite_atlas(araw))
                decoded_atlas_cache = {}
                for _spid, sraw in sprites:
                    sname, skey = parse_sprite_key(sraw)
                    if not sname or not skey:
                        continue
                    canon = needed_lower.get(sname.lower())
                    if not canon or canon in extracted:
                        continue
                    entry = rd_map.get(skey)
                    if not entry:
                        continue
                    tex_pid, rx, ry, rw, rh = entry
                    if tex_pid not in decoded_atlas_cache:
                        traw = tex_raw_by_pid.get(tex_pid)
                        decoded_atlas_cache[tex_pid] = parse_and_decode_texture2d(traw, res_map)[1] if traw else None
                    atlas_img = decoded_atlas_cache[tex_pid]
                    if atlas_img is None:
                        continue
                    # Unity textureRect has origin at bottom-left; PIL image was flipped top-bottom so y is from top
                    ah = atlas_img.height
                    x0 = max(0, int(round(rx)))
                    y0 = max(0, int(round(ah - (ry + rh))))
                    x1 = min(atlas_img.width, int(round(rx + rw)))
                    y1 = min(ah, int(round(ah - ry)))
                    if x1 <= x0 or y1 <= y0:
                        continue
                    crop = atlas_img.crop((x0, y0, x1, y1))
                    # Fit into square canvas preserving aspect ratio
                    side = max(crop.width, crop.height)
                    sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
                    sq.paste(crop, ((side - crop.width) // 2, (side - crop.height) // 2))
                    if side != ICON_SIZE:
                        sq = sq.resize((ICON_SIZE, ICON_SIZE), Image.Resampling.LANCZOS)
                    out_path = icons_dir / f"{canon}.webp"
                    sq.save(out_path, "WEBP", quality=WEBP_QUALITY, method=4)
                    total_bytes += out_path.stat().st_size
                    extracted.add(canon)
                    hit += 1
        if hit:
            print(f"  {bname}: +{hit} icons (total {len(extracted)}/{len(needed)})")

    missing = sorted(needed - extracted)
    print(f"Done! Extracted {len(extracted)}/{len(needed)} icons ({total_bytes/1024:.1f} KB new).")
    if missing:
        print(f"Missing {len(missing)} icons (first 20): {missing[:20]}")
    return len(extracted), len(needed)


def main():
    import sys
    game_dir = sys.argv[1] if len(sys.argv) > 1 else None
    out_dir = sys.argv[2] if len(sys.argv) > 2 else None
    run_extract_icons(game_dir=game_dir, out_dir=out_dir, only_missing=False)


if __name__ == "__main__":
    main()
