#!/usr/bin/env python3
"""
Extract compact Langrisser PC game config data for the HTML Damage Efficiency Calculator.
Reads global-metadata.dat (protobuf FileDescriptorProto) and configdata_configdata_abs.b (UnityFS).
Zero external dependencies beyond Python stdlib (optional google.protobuf not even required).
"""
import base64
import json
import os
import re
import struct
import sys
from pathlib import Path

DEFAULT_GAME_DIR = str(Path.home() / "Desktop" / "LangrisserPc")


# ---------------- Pure-Python LZ4 Block Decompressor ----------------
def lz4_decompress(src: bytes, dst_size: int) -> bytes:
    out = bytearray(dst_size)
    s = 0
    d = 0
    n = len(src)
    while s < n:
        token = src[s]
        s += 1
        lit_len = token >> 4
        if lit_len == 15:
            while s < n:
                b = src[s]
                s += 1
                lit_len += b
                if b != 255:
                    break
        if lit_len:
            out[d : d + lit_len] = src[s : s + lit_len]
            s += lit_len
            d += lit_len
        if s >= n:
            break
        offset = src[s] | (src[s + 1] << 8)
        s += 2
        if offset == 0:
            raise ValueError("Invalid LZ4 offset 0")
        match_len = (token & 0x0F) + 4
        if (token & 0x0F) == 15:
            while s < n:
                b = src[s]
                s += 1
                match_len += b
                if b != 255:
                    break
        m = d - offset
        if offset >= match_len:
            out[d : d + match_len] = out[m : m + match_len]
            d += match_len
        else:
            for _ in range(match_len):
                out[d] = out[m]
                d += 1
                m += 1
    return bytes(out[:d])


# ---------------- Binary Reader ----------------
class Reader:
    def __init__(self, data: bytes, big_endian: bool = True):
        self.data = data
        self.p = 0
        self.be = big_endian

    def align(self, n: int):
        r = self.p % n
        if r:
            self.p += n - r

    def byte(self) -> int:
        v = self.data[self.p]
        self.p += 1
        return v

    def i16(self) -> int:
        fmt = ">h" if self.be else "<h"
        v = struct.unpack_from(fmt, self.data, self.p)[0]
        self.p += 2
        return v

    def i32(self) -> int:
        fmt = ">i" if self.be else "<i"
        v = struct.unpack_from(fmt, self.data, self.p)[0]
        self.p += 4
        return v

    def u32(self) -> int:
        fmt = ">I" if self.be else "<I"
        v = struct.unpack_from(fmt, self.data, self.p)[0]
        self.p += 4
        return v

    def i64(self) -> int:
        fmt = ">q" if self.be else "<q"
        v = struct.unpack_from(fmt, self.data, self.p)[0]
        self.p += 8
        return v

    def cstr(self) -> str:
        end = self.data.index(0, self.p)
        s = self.data[self.p : end].decode("utf-8", errors="replace")
        self.p = end + 1
        return s


# ---------------- UnityFS & SerializedFile ----------------
def read_bundle(buf: bytes):
    r = Reader(buf, big_endian=True)
    sig = r.cstr()
    if sig != "UnityFS":
        raise ValueError(f"Not UnityFS: {sig}")
    version = r.u32()
    _unity_ver = r.cstr()
    _unity_rev = r.cstr()
    _size = r.i64()
    cbi = r.u32()
    ubi = r.u32()
    flags = r.u32()
    if version >= 7:
        r.align(16)

    at_end = (flags & 0x80) != 0
    if at_end:
        bi = buf[len(buf) - cbi :]
    else:
        bi = buf[r.p : r.p + cbi]
    bi_comp = flags & 0x3F
    if bi_comp in (2, 3):
        bi = lz4_decompress(bi, ubi)
    elif bi_comp != 0:
        raise ValueError(f"Unsupported blocksInfo compression: {bi_comp}")

    b = Reader(bi, big_endian=True)
    b.p += 16  # hash
    block_count = b.i32()
    blocks = []
    for _ in range(block_count):
        blocks.append((b.u32(), b.u32(), b.i16()))
    node_count = b.i32()
    nodes = []
    for _ in range(node_count):
        off = b.i64()
        sz = b.i64()
        _nf = b.u32()
        name = b.cstr()
        nodes.append((off, sz, name))

    p = r.p if at_end else r.p + cbi
    if flags & 0x200:
        p = (p + 15) & ~15

    chunks = []
    for u_sz, c_sz, b_flags in blocks:
        chunk = buf[p : p + c_sz]
        p += c_sz
        comp = b_flags & 0x3F
        if comp == 0:
            chunks.append(chunk)
        elif comp in (2, 3):
            chunks.append(lz4_decompress(chunk, u_sz))
        else:
            raise ValueError(f"Unsupported block compression: {comp}")
    data = b"".join(chunks)

    out = []
    for off, sz, name in nodes:
        out.append((name, data[off : off + sz]))
    return out


def read_serialized_file_objects(sf: bytes):
    if len(sf) < 20:
        return []
    r = Reader(sf, big_endian=True)
    _meta_size = r.u32()
    _file_size = r.u32()
    version = r.u32()
    data_offset = r.u32()
    if version < 6 or version > 40:
        return []
    if version >= 9:
        big_endian = r.byte() != 0
        r.p += 3
    else:
        big_endian = True
    if version >= 22:
        _meta_size = r.u32()
        _file_size = r.i64()
        data_offset = r.i64()
        r.i64()  # unknown

    s = Reader(sf, big_endian=big_endian)
    s.p = r.p
    if version >= 7:
        _unity_ver = s.cstr()
    if version >= 8:
        _target = s.i32()
    has_type_tree = (s.byte() != 0) if version >= 13 else True

    def skip_type_tree():
        node_count = s.i32()
        str_buf_size = s.i32()
        node_size = 32 if version >= 19 else 24
        s.p += node_count * node_size + str_buf_size

    def read_type(is_ref: bool):
        class_id = s.i32()
        if version >= 16:
            s.byte()
        script_idx = s.i16() if version >= 17 else -1
        if version >= 13:
            if is_ref and script_idx >= 0:
                s.p += 16
            elif (version < 16 and class_id < 0) or (version >= 16 and class_id == 114):
                s.p += 16
            s.p += 16
        if has_type_tree:
            skip_type_tree()
            if version >= 21:
                if is_ref:
                    s.cstr()
                    s.cstr()
                    s.cstr()
                else:
                    dep_count = s.i32()
                    s.p += 4 * dep_count
        return class_id

    type_count = s.i32()
    types = [read_type(False) for _ in range(type_count)]

    obj_count = s.i32()
    objects = []
    for _ in range(obj_count):
        s.align(4)
        _path_id = s.i64()
        byte_start = (s.i64() if version >= 22 else s.u32()) + data_offset
        byte_size = s.u32()
        type_id = s.i32()
        cid = types[type_id] if 0 <= type_id < len(types) else -1
        if cid == 114:  # MonoBehaviour
            objects.append(sf[byte_start : byte_start + byte_size])
    return objects


def read_table_monobehaviour(data: bytes):
    p = 28
    if p + 4 > len(data):
        return None, []
    n = struct.unpack_from("<i", data, p)[0]
    p += 4
    if n < 0 or p + n > len(data):
        return None, []
    name = data[p : p + n].decode("utf-8", errors="replace")
    p += n
    p = (p + 3) & ~3
    if p + 8 > len(data):
        return name, []
    p += 4  # size
    arr_len = struct.unpack_from("<i", data, p)[0]
    p += 4
    if arr_len < 0 or p + arr_len > len(data):
        return name, []
    body = data[p : p + arr_len]
    recs = []
    q = 0
    blen = len(body)
    while q + 4 <= blen:
        L = struct.unpack_from(">I", body, q)[0]
        q += 4
        if q + L > blen:
            break
        recs.append(body[q : q + L])
        q += L
    return name, recs


# ---------------- Protobuf Wire & Descriptor Parser ----------------
def pb_varint(b: bytes, p: int):
    v = 0
    sh = 0
    n = len(b)
    while p < n:
        c = b[p]
        p += 1
        v |= (c & 0x7F) << sh
        if (c & 0x80) == 0:
            return v, p
        sh += 7
    return v, p


def pb_wire_fields(b: bytes):
    out = []
    p = 0
    n = len(b)
    while p < n:
        tag, p = pb_varint(b, p)
        fn = tag >> 3
        wt = tag & 7
        if fn == 0:
            break
        if wt == 0:
            v, p = pb_varint(b, p)
            out.append((fn, 0, v))
        elif wt == 1:
            v = b[p : p + 8]
            p += 8
            out.append((fn, 1, v))
        elif wt == 2:
            L, p = pb_varint(b, p)
            v = b[p : p + L]
            p += L
            out.append((fn, 2, v))
        elif wt == 5:
            v = b[p : p + 4]
            p += 4
            out.append((fn, 5, v))
        else:
            break
    return out


def pb_signed32(v: int) -> int:
    v &= 0xFFFFFFFFFFFFFFFF
    if v >= (1 << 63):
        v -= 1 << 64
    return v


def pb_zigzag(v: int) -> int:
    return (v >> 1) ^ -(v & 1)


def pb_packed_varints(b: bytes):
    out = []
    p = 0
    n = len(b)
    while p < n:
        v, p = pb_varint(b, p)
        out.append(v)
    return out


def parse_enum_descriptor(b: bytes):
    name = ""
    vals = {}
    for fn, wt, v in pb_wire_fields(b):
        if fn == 1 and wt == 2:
            name = v.decode("utf-8", errors="replace")
        elif fn == 2 and wt == 2:
            vn, vv = "", 0
            for f2, w2, v2 in pb_wire_fields(v):
                if f2 == 1 and w2 == 2:
                    vn = v2.decode("utf-8", errors="replace")
                elif f2 == 2 and w2 == 0:
                    vv = pb_signed32(v2)
            vals[vv] = vn
    return name, vals


def parse_msg_descriptor(b: bytes):
    name = ""
    fields = []
    nested = []
    enums = []
    for fn, wt, v in pb_wire_fields(b):
        if fn == 1 and wt == 2:
            name = v.decode("utf-8", errors="replace")
        elif fn == 2 and wt == 2:
            f = {"name": "", "num": 0, "label": 1, "type": 0, "type_name": ""}
            for f2, w2, v2 in pb_wire_fields(v):
                if f2 == 1 and w2 == 2:
                    f["name"] = v2.decode("utf-8", errors="replace")
                elif f2 == 3 and w2 == 0:
                    f["num"] = v2
                elif f2 == 4 and w2 == 0:
                    f["label"] = v2
                elif f2 == 5 and w2 == 0:
                    f["type"] = v2
                elif f2 == 6 and w2 == 2:
                    f["type_name"] = v2.decode("utf-8", errors="replace").split(".")[-1]
            fields.append(f)
        elif fn == 3 and wt == 2:
            nested.append(parse_msg_descriptor(v))
        elif fn == 4 and wt == 2:
            enums.append(parse_enum_descriptor(v))
    return name, fields, nested, enums


def parse_file_descriptor(b: bytes):
    name = ""
    msgs = []
    enums = []
    for fn, wt, v in pb_wire_fields(b):
        if fn == 1 and wt == 2:
            name = v.decode("utf-8", errors="replace")
        elif fn == 4 and wt == 2:
            msgs.append(parse_msg_descriptor(v))
        elif fn == 5 and wt == 2:
            enums.append(parse_enum_descriptor(v))
    return name, msgs, enums


def pb_b64_decode_stream(raw: bytes) -> bytes:
    """Decode concatenated base64 chunks (flushing on '=' padding, ignoring whitespace)."""
    out = bytearray()
    for part in re.split(rb"=+", raw):
        clean = re.sub(rb"[\r\n\t ]+", b"", part)
        if len(clean) < 2:
            continue
        rem = len(clean) % 4
        if rem == 1:
            clean = clean[:-1]
        elif rem:
            clean += b"=" * (4 - rem)
        try:
            out.extend(base64.b64decode(clean))
        except Exception:
            pass
    return bytes(out)


def pb_split_files(b: bytes):
    out = []
    p = 0
    start = 0
    seen = False
    n = len(b)
    try:
        while p < n:
            at = p
            tag, p = pb_varint(b, p)
            fn = tag >> 3
            wt = tag & 7
            if fn == 0:
                break
            if fn == 1 and wt == 2 and seen:
                out.append(b[start:at])
                start = at
            seen = True
            if wt == 0:
                _, p = pb_varint(b, p)
            elif wt == 2:
                L, p = pb_varint(b, p)
                p += L
            elif wt == 1:
                p += 8
            elif wt == 5:
                p += 4
            else:
                break
    except Exception:
        pass
    out.append(b[start : min(p, n)])
    return out


def build_descriptor_schema(meta_bytes: bytes):
    # Find base64-encoded FileDescriptorProto strings starting with 'C' (0x0A tag)
    pattern = re.compile(rb"(?<![A-Za-z0-9+/=])C[A-Za-z0-9+/=\r\n\t ]{39,}")
    files = {}
    for m in pattern.finditer(meta_bytes):
        raw = pb_b64_decode_stream(m.group(0))
        for piece in pb_split_files(raw):
            try:
                fname, msgs, enums = parse_file_descriptor(piece)
            except Exception:
                continue
            if not fname.endswith(".proto"):
                continue
            prev = files.get(fname)
            if not prev or len(piece) > prev[0]:
                files[fname] = (len(piece), msgs, enums)

    schema = {}
    enums = {}

    def add_enum(ename, evals):
        if ename not in enums or len(evals) > len(enums[ename]):
            enums[ename] = evals

    def add_msg(msg):
        mname, fields, nested, menums = msg
        fmap = {}
        for f in fields:
            fmap[f["num"]] = f
        if mname not in schema or len(fmap) > len(schema[mname]):
            schema[mname] = fmap
        for n in nested:
            add_msg(n)
        for e in menums:
            add_enum(*e)

    for _sz, msgs, fenums in files.values():
        for msg in msgs:
            add_msg(msg)
        for e in fenums:
            add_enum(*e)

    return schema, enums


def decode_message(b: bytes, msg_name: str, schema: dict):
    fmap = schema.get(msg_name)
    if not fmap:
        return {}
    obj = {}
    for fn, wt, v in pb_wire_fields(b):
        f = fmap.get(fn)
        if not f:
            continue
        name = f["name"]
        ftype = f["type"]
        repeated = f["label"] == 3

        val = None
        is_packed_list = False
        if wt == 0:
            if ftype == 8:  # bool
                val = v != 0
            elif ftype in (17, 18):  # sint32/64
                val = pb_zigzag(v)
            elif ftype in (3, 5, 14):  # int64, int32, enum
                val = pb_signed32(v)
            else:
                val = v
        elif wt == 5:
            val = struct.unpack("<f", v)[0] if ftype == 2 else struct.unpack("<i", v)[0]
        elif wt == 1:
            val = struct.unpack("<d", v)[0] if ftype == 1 else struct.unpack("<q", v)[0]
        elif wt == 2:
            if ftype == 9:  # string
                val = v.decode("utf-8", errors="replace")
            elif ftype == 11:  # message
                val = decode_message(v, f["type_name"], schema)
            elif ftype == 12:  # bytes
                val = v.hex()
            elif repeated:
                is_packed_list = True
                if ftype == 2:  # float
                    val = list(struct.unpack(f"<{len(v)//4}f", v))
                elif ftype == 1:  # double
                    val = list(struct.unpack(f"<{len(v)//8}d", v))
                elif ftype in (17, 18):
                    val = [pb_zigzag(x) for x in pb_packed_varints(v)]
                elif ftype == 8:
                    val = [x != 0 for x in pb_packed_varints(v)]
                else:
                    val = [pb_signed32(x) for x in pb_packed_varints(v)]
            else:
                val = v.decode("utf-8", errors="replace")

        if repeated:
            if is_packed_list:
                obj.setdefault(name, []).extend(val)
            else:
                obj.setdefault(name, []).append(val)
        else:
            obj[name] = val
    return obj


# ---------------- Game Data Extraction ----------------
NEEDED_TABLES = {
    "ConfigDataHeroInfo",
    "ConfigDataHeroTagInfo",
    "ConfigDataJobConnectionInfo",
    "ConfigDataJobInfo",
    "ConfigDataJobLevelInfo",
    "ConfigDataArmyInfo",
    "ConfigDataArmyRelation",
    "ConfigDataSkillInfo",
    "ConfigDataBuffInfo",
    "ConfigDataEquipmentInfo",
    "ConfigDataPropertyModifyInfo",
    "ConfigDataAwakenInfo",
    "ConfigDataSPHeroInfo",
    "ConfigDataSSRProHeroInfo",
    "ConfigDataHeroFetterInfo",
    "ConfigDataHeroHeartFetterInfo",
    "ConfigDataCastingLawTemplateInfo",
    "ConfigDataCastingLawLevelUpInfo",
    "ConfigDataResonanceInfo",
    "ConfigDataEnchantTemplateInfo",
    "ConfigDataEnchantStoneInfo",
    "ConfigDataGodCovenantInfo",
    "ConfigDataLicenceBoardGridInfo",
    "ConfigDataGodCovenantDevelopEffectInfo",
    "ConfigDataGodCovenantSubGridInfo",
    "ConfigDataGCSubGridPropTmpInfo",
    "ConfigDataGCSubGridBuffTmpInfo",
    "ConfigDataSoldierInfo",
    "ConfigDataFlyObjectInfo",
    "ConfigDataSPSoldierInfo",
    "ConfigDataTrainingTechInfo",
    "ConfigDataTrainingTechLevelInfo",
    "ConfigDataCharImageInfo",
}


def icon_stem(p):
    if not p or not isinstance(p, str):
        return ""
    return Path(p).stem


def as_list(v):
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def strip_tags(s: str) -> str:
    if not s:
        return ""
    return re.sub(r"<[^>]+>", "", s)


def parse_skill_multiplier(desc: str, power: int, skill_type: int, type_text: str = ""):
    """Extract primary damage multiplier from skill description (e.g. 0.36倍, 1.5倍).
    Never matches heal / shield / fixed-damage / stat-conversion multipliers."""
    clean = strip_tags(desc)
    if clean:
        # Remove fixed-damage / heal / shield / stat-replacement clauses before matching
        for cl in re.split(r"[。；;\n]+", clean):
            cl = cl.strip()
            if not cl:
                continue
            if any(k in cl for k in ("固定傷害", "恢復", "治療", "護盾", "代替")):
                if not re.search(r"造成(?:一次)?\s*[0-9.]+\s*倍(?:的)?(?:範圍|戰鬥|物理|魔法|攻擊)?(?:物理|魔法|攻擊)?傷害", cl):
                    continue
            m = re.search(r"造成(?:一次)?\s*([0-9]+(?:\.[0-9]+)?)\s*倍(?:的)?(?:範圍|戰鬥|物理|魔法|攻擊)?(?:物理|魔法|攻擊)?傷害", cl)
            if not m:
                m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*倍(?:的)?(?:範圍|戰鬥|魔法|物理|攻擊)傷害", cl)
            if not m:
                m = re.search(r"最低為\s*([0-9]+(?:\.[0-9]+)?)\s*倍", cl)
            if m:
                try:
                    return float(m.group(1))
                except ValueError:
                    pass
    # Only fall back to Power for actual damage skills (物理傷害 / 魔法傷害)
    if "傷害" in (type_text or "") and power is not None and power > -100:
        return round((100 + power) / 100.0, 2)
    return None


def is_aoe_skill(s: dict) -> bool:
    rng = (s.get("RangeText") or "").strip()
    desc = strip_tags(s.get("Desc") or "")
    ttext = s.get("TypeText") or ""
    # RangeText is the most reliable indicator for the primary skill cast!
    if rng == "單體":
        return False
    if rng and rng not in ("自身", "-", "單體"):
        # e.g. "3格", "4格", "5格", "直線", "全場", "1圈"
        if any(k in rng for k in ("格", "線", "圈", "全", "範圍")):
            return True
    if "攻擊單個敵軍" in desc or "攻擊直線上單個敵軍" in desc:
        return False
    if "對範圍內" in desc or "範圍傷害" in desc or "範圍" in ttext:
        return True
    return False


def parse_skill_segments(s: dict):
    """
    Parse one or more damage segments from a skill description.
    Handles compound skills like 青龍破陣 (1.7x single-target + 0.3x AOE).
    Filters out heal / fixed-damage multipliers.
    """
    desc = strip_tags(s.get("Desc") or "")
    quoted = re.search(r'\[[^\]]+\][:：]\s*["“]\[(?:物理|魔法)傷害\]', desc)
    if quoted and re.search(r"造成[0-9.]+倍", desc[:quoted.start()]):
        desc = desc[:quoted.start()]  # 說明尾端引述的替換技能，不是這一招的倍率（月相墜引）
    primary_aoe = is_aoe_skill(s)
    segments = []

    if desc:
        # Split into clauses by sentence punctuation to avoid mixing heal/fixed-dmg with skill dmg
        clauses = re.split(r"[。；;\n]+", desc)
        for cl in clauses:
            cl = cl.strip()
            if not cl:
                continue
            # Skip non-combat-damage multipliers (healing, fixed damage, shields)
            if any(k in cl for k in ("固定傷害", "恢復", "治療", "護盾", "生命值")):
                # Only skip if this clause doesn't ALSO contain a regular damage phrase
                if not re.search(r"造成(?:一次)?\s*[0-9.]+\s*倍(?:的)?(?:戰鬥|範圍|物理|魔法|攻擊)?(?:物理|魔法|攻擊)?傷害", cl):
                    continue
            for m in re.finditer(r"造成(?:一次)?\s*([0-9]+(?:\.[0-9]+)?)\s*倍(?:的)?(範圍|戰鬥|物理|魔法|攻擊)?(?:物理|魔法|攻擊)?傷害", cl):
                try:
                    mult = float(m.group(1))
                except ValueError:
                    continue
                kind_word = m.group(2) or ""
                # Determine if this specific clause is AOE or single-target
                seg_aoe = (
                    kind_word == "範圍"
                    or "範圍傷害" in cl
                    or "周圍" in cl and "所有敵軍" in cl
                    or "範圍內" in cl and "所有敵軍" in cl
                )
                if ("攻擊單個敵軍" in cl or "攻擊直線上單個敵軍" in cl) and kind_word != "範圍" and not segments:
                    seg_aoe = False
                if not segments and not seg_aoe and primary_aoe:
                    seg_aoe = True
                label = ("戰後範圍" if segments and seg_aoe else ("範圍傷害" if seg_aoe else ("追擊單體" if segments else "單體傷害")))
                st_hits = int(s.get("HitCountMax") or 20) if (s.get("HitCountMax") and int(s.get("HitCountMax") or 0) > 20) else 20
                segments.append({
                    "label": label,
                    "mult": mult,
                    "hits": 10 if seg_aoe else st_hits,
                    "is_aoe": seg_aoe,
                })

    # 沒有前提就打 2 次的招式（破壞連擊）多加一段；有前提的由 mechanics_overrides.json 的條件開關處理
    twice = next((cl for cl in re.split(r"[。；;\n]+", desc) if re.search(r"此技能會攻擊\s*2\s*次", cl)), "")
    if len(segments) == 1 and twice and not re.search(r"若|如果", twice):
        segments.append(dict(segments[0], label="第二次攻擊"))

    if not segments:
        fallback = parse_skill_multiplier(desc, s.get("Power"), s.get("SkillType", 0), s.get("TypeText") or "")
        if fallback:
            segments.append({
                "label": "範圍傷害" if primary_aoe else "單體傷害",
                "mult": fallback,
                "hits": 10 if primary_aoe else 20,
                "is_aoe": primary_aoe,
            })

    return segments


def as_magic(s: dict, mag: bool) -> dict:
    """「此次／本次傷害視為魔法傷害」；閃煌要對手防禦大於魔防才算"""
    m = re.search(r"([^。；\n]*)(?:此次|本次|本次則|則本次)傷害視為\[?魔法傷害|([^。；\n]*)則本次視為\[?魔法傷害", strip_tags(s.get("Desc") or ""))
    if mag or not m or "物理" not in (s.get("TypeText") or ""):
        return {}
    return {"as_magic": "higher" if "防禦大於魔防" in m.group(0) else True}


def is_magic_skill(s: dict) -> bool:
    desc = s.get("Desc") or ""
    ttext = s.get("TypeText") or ""
    if "物理" in ttext:
        return False
    if "魔法" in ttext:
        return True
    if "[魔法傷害]" in desc:
        return True
    return False


def find_latest_config_bundles(data_dir: Path):
    """
    Prefer newer Unity AssetBundle cache in AppData/LocalLow/Unity/BlackJack_夢幻模擬戰
    (where live in-game patches are downloaded), falling back to StreamingAssets.
    """
    base_dir = data_dir / "StreamingAssets" / "ExportAssetBundle"
    cache_root = Path.home() / "AppData" / "LocalLow" / "Unity" / "BlackJack_夢幻模擬戰"
    targets = [
        ("configdata_configdata_abs", base_dir / "configdata_configdata_abs.b"),
        ("begin_configdata_configdata_abs", base_dir / "begin_configdata_configdata_abs.b"),
    ]
    chosen = []
    for cache_name, fallback_path in targets:
        best = fallback_path if fallback_path.exists() else None
        best_mtime = best.stat().st_mtime if best else 0
        cdir = cache_root / cache_name
        if cdir.is_dir():
            for sub in cdir.iterdir():
                data_file = sub / "__data"
                if data_file.is_file():
                    mt = data_file.stat().st_mtime
                    if mt > best_mtime:
                        best = data_file
                        best_mtime = mt
        if best:
            chosen.append(best)
    return chosen


def _default_app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _resolve_resource(filename: str, out_dir: Path | None = None) -> Path:
    candidates = []
    if out_dir is not None:
        candidates.append(Path(out_dir) / filename)
    app_dir = _default_app_dir()
    candidates.append(app_dir / filename)
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        candidates.append(Path(sys._MEIPASS) / filename)
    candidates.append(Path(__file__).resolve().parent / filename)
    for p in candidates:
        if p.exists():
            return p
    return candidates[0]


def extract_game_data(game_dir: str, out_dir: Path | None = None):
    data_dir = Path(game_dir) / "client" / "Langrisser_Data"
    meta_path = data_dir / "il2cpp_data" / "Metadata" / "global-metadata.dat"
    bundle_paths = find_latest_config_bundles(data_dir)
    if not meta_path.exists():
        raise FileNotFoundError(f"Missing metadata: {meta_path}")

    print(f"[1/4] Parsing protobuf descriptors from {meta_path} ...")
    schema, enums = build_descriptor_schema(meta_path.read_bytes())
    # Inject hotfix SP Equipment protobuf fields added after PC client metadata build
    if "ConfigDataEquipmentInfo" in schema:
        eq_fmap = schema["ConfigDataEquipmentInfo"]
        eq_fmap.setdefault(39, {"name": "IsSPEquip", "type": 8, "label": 1, "type_name": ""})
        eq_fmap.setdefault(40, {"name": "SPSkillId", "type": 5, "label": 1, "type_name": ""})
        eq_fmap.setdefault(42, {"name": "SPExtSkillIds", "type": 5, "label": 3, "type_name": ""})
        eq_fmap.setdefault(45, {"name": "SPIcon", "type": 9, "label": 1, "type_name": ""})
    print(f"      Found {len(schema)} message types, {len(enums)} enums.")

    print("[2/4] Reading UnityFS configdata bundles ...")
    for bp in bundle_paths:
        print(f"      Using: {bp} ({bp.stat().st_size / 1024:.1f} KB)")
    raw_tables = {}
    for bp in bundle_paths:
        if not bp.exists():
            continue
        nodes = read_bundle(bp.read_bytes())
        for _nname, ndata in nodes:
            if len(ndata) < 20:
                continue
            for obj_data in read_serialized_file_objects(ndata):
                tname, recs = read_table_monobehaviour(obj_data)
                if tname in NEEDED_TABLES and recs:
                    raw_tables[tname] = recs

    print(f"      Loaded {len(raw_tables)}/{len(NEEDED_TABLES)} needed config tables.")

    print("[3/4] Decoding protobuf records ...")
    T = {}
    for tname, recs in raw_tables.items():
        T[tname] = [decode_message(r, tname, schema) for r in recs]

    # Index helpers
    def idx(name):
        return {r["ID"]: r for r in T.get(name, []) if "ID" in r}

    skills_by_id = idx("ConfigDataSkillInfo")
    buffs_by_id = idx("ConfigDataBuffInfo")
    jobs_by_id = idx("ConfigDataJobInfo")
    jobconn_by_id = idx("ConfigDataJobConnectionInfo")
    joblv_by_id = idx("ConfigDataJobLevelInfo")
    armies_by_id = idx("ConfigDataArmyInfo")
    awaken_by_id = idx("ConfigDataAwakenInfo")
    prop_names = {r["ID"]: r.get("Name", "") for r in T.get("ConfigDataPropertyModifyInfo", []) if "ID" in r}
    pmt_enum = enums.get("PropertyModifyType", {})
    equip_type_enum = enums.get("EquipmentType", {})

    def is_mul_prop(pid):
        return str(pmt_enum.get(pid, "")).endswith("Mul")

    def extract_buff_props(skill_obj):
        out = []
        if not skill_obj:
            return out
        for bid in as_list(skill_obj.get("PassiveBuffs_ID")):
            b = buffs_by_id.get(bid)
            if not b:
                continue
            for i in range(1, 6):
                pid = b.get(f"Property{i}_ID")
                if not pid:
                    continue
                val = b.get(f"Property{i}_Value", 0)
                out.append({
                    "prop": prop_names.get(pid, str(pid)),
                    "prop_code": pmt_enum.get(pid, str(pid)),
                    "value": val,
                    "is_mul": is_mul_prop(pid),
                })
        return out

    # Keep ONLY the 11 standard playable army tags (exclude PVE/boss/puppet/event tags)
    army_tag_enum = enums.get("ArmyTag", {})
    STANDARD_ARMY_TAGS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 17, 28]
    army_tag_cn = {}
    for a in armies_by_id.values():
        atag = a.get("ArmyTag")
        aname = a.get("Name")
        if atag in STANDARD_ARMY_TAGS and aname and atag not in army_tag_cn:
            army_tag_cn[atag] = aname
    army_tag_cn = {k: army_tag_cn[k] for k in STANDARD_ARMY_TAGS if k in army_tag_cn}

    # Restraint Matrix
    restraint = []
    for r in T.get("ConfigDataArmyRelation", []):
        a = r.get("ArmyTagA")
        b = r.get("ArmyTagB")
        atk = r.get("Attack", 0)
        mag = r.get("Magic", 0)
        if a and b and (atk or mag):
            restraint.append({
                "atk_tag": a,
                "atk_name": army_tag_cn.get(a, army_tag_enum.get(a, str(a))),
                "def_tag": b,
                "def_name": army_tag_cn.get(b, army_tag_enum.get(b, str(b))),
                "atk_pct": atk,
                "mag_pct": mag,
            })

    # Restrain buffs on skills & talents (with ArmyInfo.ID -> ArmyTag mapping & recursive unpacking)
    DRAGON_ARMY_IDS = {12, 23, 24, 25, 26, 27, 44}

    # 完整部隊交戰模擬用的普攻時間軸（毫秒）。type：1 近戰、2 投射、3 衝鋒、4 定點；fly 212 是魔法彈
    attack_moves = {}
    fly_by_id = idx("ConfigDataFlyObjectInfo")

    def use_attack(melee_id, range_id):
        ids = [melee_id or range_id, range_id or melee_id]
        for i in ids:
            sk = skills_by_id.get(i)
            if not sk or str(i) in attack_moves:
                continue
            g = lambda k: sk.get(k) or 0
            shoot = sk.get("SkillType") == 2
            attack_moves[str(i)] = {
                "name": sk.get("Name", ""), "type": sk.get("SkillType"),
                "mv": g("HeroMoveDelay"), "sing": g("Time_Sing"), "cast": g("Time_EffCast1"), "hit": g("Time_Hit"), "end": g("Time_End"),
                "n": g("HitCountMax"), "ac": g("AttackCount"), "gap": (as_list(sk.get("Time_MultiHit")) or [0])[0],
                "v": (fly_by_id.get(g("SkillTypeParam1")) or {}).get("Speed") if shoot else None,
                "fly": sk.get("SkillTypeParam1") if shoot else None,
            }
        return ids

    def army_id_to_tag(aid):
        if aid is None:
            return None
        if aid in DRAGON_ARMY_IDS:
            return 28  # 龍
        aobj = armies_by_id.get(aid)
        if aobj and aobj.get("ArmyTag"):
            return aobj["ArmyTag"]
        return aid

    restrain_buffs = {}
    for bid, b in buffs_by_id.items():
        bt = b.get("BuffType")
        if bt == 21:  # Restrain
            p1 = b.get("BuffTypeParam1")
            if p1 is None:
                # Soldier-only bonus (e.g. 念能爆破 / 反物質炮), not army restraint
                continue
            tag = army_id_to_tag(p1)
            p4 = as_list(b.get("BuffTypeParam4"))
            excl = bool(b.get("BuffTypeParam3") == 1)
            restrain_buffs[bid] = {
                "kind": "army",
                "tag": tag,
                "tag_name": army_tag_cn.get(tag, ""),
                "exclude": excl,
                "atk_pct": (p4[0] / 100.0) if len(p4) > 0 else 0,
                "mag_pct": (p4[2] / 100.0) if len(p4) > 2 else 0,
                "dmg_pct": (p4[4] / 100.0) if len(p4) > 4 else 0,
            }
            if b.get("ConditionType") == 4 and len(as_list(b.get("ConditionParam"))) == 1:  # 自身英雄要是某兵種才成立（阿魯哈薩特之影的魔物 60%）
                restrain_buffs[bid]["self_tag"] = army_id_to_tag(as_list(b.get("ConditionParam"))[0])
        elif bt == 36:  # BuffType_RelationModify (counter effectiveness boost)
            p4 = as_list(b.get("BuffTypeParam4"))
            atk_p = (p4[0] / 100.0) if len(p4) > 0 else ((b.get("BuffTypeParam1") or 0) / 100.0)
            mag_p = (p4[2] / 100.0) if len(p4) > 2 else atk_p
            if atk_p or mag_p:
                restrain_buffs[bid] = {
                    "kind": "relation_mod",
                    "atk_pct": atk_p,
                    "mag_pct": mag_p,
                }
        elif bt == 47:
            restrain_buffs[bid] = {"kind": "ignore"}
        elif bt == 253:
            restrain_buffs[bid] = {"kind": "reverse"}

    def collect_restrain_from_buff_ids(bids, is_passive=False, depth=0, visited=None):
        if visited is None:
            visited = set()
        if depth > 4:
            return []
        out = []
        for bid in bids:
            if not bid or bid in visited:
                continue
            visited.add(bid)
            if bid in restrain_buffs:
                entry = dict(restrain_buffs[bid])
                entry["is_passive"] = is_passive
                out.append(entry)
            bobj = buffs_by_id.get(bid)
            if not bobj:
                continue
            bt = bobj.get("BuffType")
            # Recurse into BuffPack(40), HeroAura(34), DieAttachBuff(73), CombatAttachBuff(7)
            if bt in (40, 34, 73, 7):
                nested = []
                for fk in ("BuffTypeParam2", "BuffTypeParam4", "BuffTypeParam5", "BuffTypeParam6"):
                    for nv in as_list(bobj.get(fk)):
                        if isinstance(nv, int) and nv in buffs_by_id:
                            nested.append(nv)
                if nested:
                    out.extend(collect_restrain_from_buff_ids(nested, is_passive, depth + 1, visited))
        return out

    def dedup_restrain_list(r_list):
        seen = set()
        out = []
        for r in r_list:
            k = (r.get("kind"), r.get("tag"), r.get("exclude", False), r.get("atk_pct", 0), r.get("mag_pct", 0), r.get("dmg_pct", 0), r.get("is_passive", False), r.get("self_tag"))
            if k not in seen:
                seen.add(k)
                out.append(r)
        return out

    EXCHANGE_PROP_MAP = {1: "AT", 2: "Magic", 3: "DF", 4: "MagicDF", 5: "DEX", 7: "HP"}
    NESTED_BUFF_TYPES = (40, 34, 73, 7, 52, 27, 125, 145, 23, 38)
    GENERIC_EXCL_SUBTYPES = {0, None, 1100, 1200, 1300, 1400, 1500, 2890, 5019, 10503, 11800}

    def collect_excl_subtypes_from_buff_ids(buff_ids, depth=0, visited=None, pack_subtype=None):
        if visited is None:
            visited = set()
        if depth > 4:
            return set()
        out = set()
        for bid in buff_ids:
            if not bid or bid in visited:
                continue
            visited.add(bid)
            bobj = buffs_by_id.get(bid)
            if not bobj:
                continue
            bt = bobj.get("BuffType")
            st = bobj.get("SubType")
            if bt in (32, 70, 71, 196):
                eff_st = pack_subtype if (pack_subtype and pack_subtype not in GENERIC_EXCL_SUBTYPES) else st
                if eff_st and eff_st not in GENERIC_EXCL_SUBTYPES:
                    out.add(f"st_{eff_st}")
            if bt in NESTED_BUFF_TYPES:
                next_pack_st = st if (bt == 40 and st and st not in GENERIC_EXCL_SUBTYPES) else pack_subtype
                nested = []
                for fk in ("BuffTypeParam2", "BuffTypeParam4", "BuffTypeParam5", "BuffTypeParam6"):
                    for nv in as_list(bobj.get(fk)):
                        if isinstance(nv, int) and nv in buffs_by_id:
                            nested.append(nv)
                if nested:
                    out.update(collect_excl_subtypes_from_buff_ids(nested, depth + 1, visited, next_pack_st))
        return out

    def collect_stat_conversions_from_buff_ids(buff_ids, depth=0, visited=None, pack_subtype=None):
        if visited is None:
            visited = set()
        if depth > 4:
            return []
        out = []
        for bid in buff_ids:
            if not bid or bid in visited:
                continue
            visited.add(bid)
            bobj = buffs_by_id.get(bid)
            if not bobj:
                continue
            bt = bobj.get("BuffType")
            st = bobj.get("SubType")
            if bt == 32:  # BuffType_PropertiesExchange
                src = EXCHANGE_PROP_MAP.get(bobj.get("BuffTypeParam1"))
                dst = EXCHANGE_PROP_MAP.get(bobj.get("BuffTypeParam2"))
                ratio = round((bobj.get("BuffTypeParam3") or 0) / 10000.0, 4)
                if src and dst and src != dst and dst in ("AT", "Magic") and ratio > 0:
                    is_rep = False
                    for k in (1, 2, 3, 4):
                        pid = bobj.get(f"Property{k}_ID")
                        pval = bobj.get(f"Property{k}_Value", 0) or 0
                        pcode = pmt_enum.get(pid, "") if pid else ""
                        if (dst == "AT" and pcode == "PropertyModifyType_Hero2_ATMul" and pval <= -20000) or (
                            dst == "Magic" and pcode == "PropertyModifyType_Hero2_MagicMul" and pval <= -20000
                        ):
                            is_rep = True
                    eff_st = pack_subtype if (pack_subtype and pack_subtype not in GENERIC_EXCL_SUBTYPES) else st
                    out.append({
                        "src": src,
                        "dst": dst,
                        "ratio": ratio,
                        "replace": is_rep,
                        "buff_name": bobj.get("Name", ""),
                        "subtype": eff_st or 0,
                    })
            if bt in NESTED_BUFF_TYPES:
                next_pack_st = st if (bt == 40 and st and st not in GENERIC_EXCL_SUBTYPES) else pack_subtype
                nested = []
                for fk in ("BuffTypeParam2", "BuffTypeParam4", "BuffTypeParam5", "BuffTypeParam6"):
                    for nv in as_list(bobj.get(fk)):
                        if isinstance(nv, int) and nv in buffs_by_id:
                            nested.append(nv)
                if nested:
                    out.extend(collect_stat_conversions_from_buff_ids(nested, depth + 1, visited, next_pack_st))
        return out

    def normalize_stat_conversions(convs):
        if not convs:
            return []
        # If any conversion for a given dst has replace=True (e.g. 神衛 DF->AT has ATMul=-50000, MagicDF->AT doesn't),
        # mark all conversions targeting that dst in the same skill/talent as replace=True.
        rep_dsts = {c["dst"] for c in convs if c.get("replace")}
        seen = set()
        out = []
        for c in convs:
            rep = bool(c.get("replace") or (c["dst"] in rep_dsts))
            k = (c["src"], c["dst"], c["ratio"], rep)
            if k not in seen:
                seen.add(k)
                out.append({**c, "replace": rep})
        return out

    def fallback_parse_stat_conversions(desc, label=""):
        """Fallback text parser only when buff walking didn't find BuffType_PropertiesExchange."""
        if not desc:
            return []
        out = []
        stat_zh = {"防禦": "DF", "魔防": "MagicDF", "生命": "HP", "攻擊": "AT", "智力": "Magic"}
        # Pattern 1: 用"魔防"+"防禦"的1倍來代替"攻擊"
        m_dual = re.search(r'[「"\'“‘]?(魔防|防禦)[」"\'”’]?\s*\+\s*[「"\'“‘]?(魔防|防禦)[」"\'”’]?的\s*([0-9.]+)\s*(倍|%)?(?:來)?(?:代替|替換)[「"\'“‘]?(攻擊|智力)[」"\'”’]?', desc)
        if m_dual:
            r = float(m_dual.group(3))
            if m_dual.group(4) == "%":
                r = round(r / 100.0, 4)
            dst = stat_zh[m_dual.group(5)]
            for s_zh in (m_dual.group(1), m_dual.group(2)):
                out.append({"src": stat_zh[s_zh], "dst": dst, "ratio": r, "replace": True, "buff_name": label})
            return normalize_stat_conversions(out)
        # Pattern 2: 將自身(的)"魔防/防禦"的1.5倍(或150%)代替"攻擊/智力"
        for m in re.finditer(r'[「"\'“‘]?(防禦|魔防|生命)[」"\'”’]?的\s*([0-9.]+)\s*(倍|%)(?:來)?(?:代替|替換)[「"\'“‘]?(攻擊|智力)[」"\'”’]?', desc):
            r = float(m.group(2))
            if m.group(3) == "%":
                r = round(r / 100.0, 4)
            out.append({"src": stat_zh[m.group(1)], "dst": stat_zh[m.group(4)], "ratio": r, "replace": True, "buff_name": label})
        return normalize_stat_conversions(out)

    def collect_skill_changes_from_buff_ids(buff_ids, depth=0, visited=None):
        if visited is None:
            visited = set()
        if depth > 4:
            return []
        sc_nested_types = NESTED_BUFF_TYPES + (116,)  # include BuffType_NewTurnAttachBuff (e.g. Ryza 鑰力轉換)
        out = []
        for bid in buff_ids:
            if not bid or bid in visited:
                continue
            visited.add(bid)
            bobj = buffs_by_id.get(bid)
            if not bobj:
                continue
            bt = bobj.get("BuffType")
            if bt == 71:  # BuffType_SkillChange
                old_sid = bobj.get("BuffTypeParam1")
                new_sid = bobj.get("BuffTypeParam2")
                if isinstance(new_sid, int) and new_sid in skills_by_id:
                    out.append({
                        "old_sid": old_sid,
                        "new_sid": new_sid,
                        "buff_name": bobj.get("Name", ""),
                    })
            if bt in sc_nested_types:
                nested = []
                for fk in ("BuffTypeParam2", "BuffTypeParam4", "BuffTypeParam5", "BuffTypeParam6"):
                    for nv in as_list(bobj.get(fk)):
                        if isinstance(nv, int) and nv in buffs_by_id:
                            nested.append(nv)
                if nested:
                    out.extend(collect_skill_changes_from_buff_ids(nested, depth + 1, visited))
        return out

    # Heart Fetter milestones (Lv4 / Lv7 battle triggers from UnlockSkills_ID)
    heart_by_hero = {}
    heart_unlock_skill = {}  # (英雄, 等級, 說明) -> 技能 ID
    for r in T.get("ConfigDataHeroHeartFetterInfo", []):
        hid = r.get("ID")
        if not hid:
            continue
        milestones = []
        for u in as_list(r.get("UnlockSkills_ID")):
            if isinstance(u, dict):
                sid = u.get("SkillId") or u.get("TypeUrl")
                lv = u.get("HeartFetterLevel") or u.get("Value")
            else:
                sid, lv = u, None
            s = skills_by_id.get(sid, {})
            if s.get("Desc"):
                heart_unlock_skill[(hid, lv, strip_tags(s.get("Desc", "")))] = sid
                milestones.append({
                    "lv": lv,
                    "name": s.get("Name", ""),
                    "desc": strip_tags(s.get("Desc", "")),
                })
        # Also include Lv10 stat description if available
        lv_sids = as_list(r.get("HeroHeartFetterSkills"))
        lv10_desc = ""
        if lv_sids:
            s10 = skills_by_id.get(lv_sids[-1], {})
            lv10_desc = strip_tags(s10.get("Desc", ""))
        if milestones or lv10_desc:
            heart_by_hero[hid] = {"milestones": milestones, "lv10_desc": lv10_desc}

    # Casting Law (鑄紋): 5 templates per hero, each Lv10 max flat stats + skill
    cl_lv = idx("ConfigDataCastingLawLevelUpInfo")
    cl_tp = idx("ConfigDataCastingLawTemplateInfo")

    def build_casting_for_hero(h_raw):
        flat = {}
        for tid in as_list(h_raw.get("CastingLawTemplates_ID")):
            t = cl_tp.get(tid)
            if not t:
                continue
            lst = as_list(t.get("CastingLawLevelUpInfoList"))
            top = cl_lv.get(lst[-1]) if lst else None
            if not top:
                continue
            for k in range(1, 7):
                pid = top.get(f"Property{k}_ID")
                if not pid:
                    continue
                pname = prop_names.get(pid, str(pid))
                flat[pname] = flat.get(pname, 0) + top.get(f"Property{k}_Value", 0)
        sk = skills_by_id.get(h_raw.get("CastingLawSkill_ID"), {})
        if not flat and not sk.get("Desc"):
            return None
        return {
            "flat": flat,
            "skill_name": sk.get("Name", ""),
            "skill_desc": strip_tags(sk.get("Desc", "")),
            "_skill": h_raw.get("CastingLawSkill_ID"),
        }

    # God Covenants (神契): stone board + 晨曦之祝 (SubGridList GridType=1 outer stats + GridType=2 center affixes)
    lb_grids = idx("ConfigDataLicenceBoardGridInfo")
    gc_effs = idx("ConfigDataGodCovenantDevelopEffectInfo")
    gc_subgrids = idx("ConfigDataGodCovenantSubGridInfo")
    gc_subtmps = idx("ConfigDataGCSubGridPropTmpInfo")
    gc_bufftmps = idx("ConfigDataGCSubGridBuffTmpInfo")
    rx_cov_hero = re.compile(r"全體英雄的(生命|攻擊|智力|防禦|魔防|技巧)<color=#DC143C>\+?(-?\d+)(%?)")

    def classify_dawn_center_buff(bid):
        """Inspect ConfigDataBuffInfo (and nested sub-buffs) to determine exact damage/DR category."""
        codes = set()
        btypes = set()
        bt_enum = enums.get("BuffType", {})
        visited = set()

        def walk(cur_id):
            if not cur_id or cur_id in visited:
                return
            visited.add(cur_id)
            b = buffs_by_id.get(cur_id)
            if not b:
                return
            bt = bt_enum.get(b.get("BuffType"), str(b.get("BuffType")))
            btypes.add(bt)
            for k in range(1, 6):
                pid = b.get(f"Property{k}_ID")
                if pid:
                    codes.add(pmt_enum.get(pid, str(pid)))
            p5 = b.get("BuffTypeParam5")
            if p5 and p5 in pmt_enum:
                codes.add(pmt_enum[p5])
            for sub in as_list(b.get("SubBuffs_ID")) + [x for x in as_list(b.get("BuffTypeParam4")) if isinstance(x, int) and x > 1000] + [x for x in as_list(b.get("BuffTypeParam6")) if isinstance(x, int) and x > 1000]:
                walk(sub)

        walk(bid)
        if "PropertyModifyType_Hero2_BFSkillDmgMul" in codes:
            return {"cat": "dmgSkillAoe", "cat_label": "技能增傷區(AOE)", "side": "atk", "dmg_type": "all", "codes": sorted(codes)}
        if "PropertyModifyType_Hero2_RecvBFSkillDmgMul" in codes:
            return {"cat": "drSkillAoe", "cat_label": "範圍減傷區(抵消技能增傷)", "side": "def", "dmg_type": "all", "codes": sorted(codes)}
        if "PropertyModifyType_Hero2_PsyDmgMul" in codes and "PropertyModifyType_Hero2_MagicDmgMul" in codes:
            return {"cat": "dmgGen", "cat_label": "一般增傷區(通用)", "side": "atk", "dmg_type": "all", "codes": sorted(codes)}
        if "PropertyModifyType_Hero2_PsyDmgMul" in codes:
            return {"cat": "dmgGen", "cat_label": "一般增傷區(物理)", "side": "atk", "dmg_type": "phys", "codes": sorted(codes)}
        if "PropertyModifyType_Hero2_MagicDmgMul" in codes:
            return {"cat": "dmgGen", "cat_label": "一般增傷區(魔法)", "side": "atk", "dmg_type": "magic", "codes": sorted(codes)}
        if "BuffType_RelationModify" in btypes:
            b_sub = None
            for vid in visited:
                bb = buffs_by_id.get(vid, {})
                if bt_enum.get(bb.get("BuffType")) == "BuffType_RelationModify":
                    b_sub = bb
                    break
            p4 = as_list(b_sub.get("BuffTypeParam4")) if b_sub else []
            is_mag_rel = len(p4) >= 6 and p4[5] > 0
            return {
                "cat": "dmgGen",
                "cat_label": f"剋制增傷({'魔法' if is_mag_rel else '物理'}·RelationModify)",
                "side": "atk",
                "dmg_type": "magic" if is_mag_rel else "phys",
                "codes": ["BuffType_RelationModify"],
            }
        if "PropertyModifyType_Hero2_PsyDmgRecvMul" in codes and "PropertyModifyType_Hero2_MagicDmgRecvMul" in codes:
            return {"cat": "drGen", "cat_label": "一般減傷區(通用)", "side": "def", "dmg_type": "all", "codes": sorted(codes)}
        if "PropertyModifyType_Hero2_PsyDmgRecvMul" in codes:
            return {"cat": "drGen", "cat_label": "一般減傷區(物理)", "side": "def", "dmg_type": "phys", "codes": sorted(codes)}
        if "PropertyModifyType_Hero2_MagicDmgRecvMul" in codes:
            return {"cat": "drGen", "cat_label": "一般減傷區(魔法)", "side": "def", "dmg_type": "magic", "codes": sorted(codes)}
        if "PropertyModifyType_Hero2_CriticalRateAdd" in codes:
            return {"cat": "critRate", "cat_label": "暴擊率", "side": "atk", "dmg_type": "all", "codes": sorted(codes)}
        if "PropertyModifyType_Hero2_CriticalDamageAdd" in codes:
            return {"cat": "critDmg", "cat_label": "暴擊傷害", "side": "atk", "dmg_type": "all", "codes": sorted(codes)}
        if "PropertyModifyType_Hero2_RecvCriticalRateAdd" in codes:
            return {"cat": "recvCritRate", "cat_label": "遭受暴擊率降低", "side": "def", "dmg_type": "all", "codes": sorted(codes)}
        if "PropertyModifyType_Hero2_RecvCriticalDmgAdd" in codes:
            return {"cat": "recvCritDmg", "cat_label": "遭受暴擊傷害降低", "side": "def", "dmg_type": "all", "codes": sorted(codes)}
        if "PropertyModifyType_Hero2_TrueDmgMul" in codes:
            return {"cat": "trueDmg", "cat_label": "固傷增傷", "side": "atk", "dmg_type": "all", "codes": sorted(codes)}
        if "PropertyModifyType_Hero2_RecvTrueDmgMul" in codes:
            return {"cat": "recvTrueDmg", "cat_label": "固傷減傷", "side": "def", "dmg_type": "all", "codes": sorted(codes)}
        if "PropertyModifyType_Hero2_DFMul" in codes or "PropertyModifyType_Hero2_MagicDFMul" in codes:
            return {"cat": "defBuff", "cat_label": "戰中雙防%", "side": "def", "dmg_type": "all", "codes": sorted(codes)}
        return {"cat": "other", "cat_label": "其他", "side": "other", "dmg_type": "all", "codes": sorted(codes)}

    covenants = []
    dawn_shared = {}
    # 神契對士兵的百分比：石板（隨所選神契）與晨曦（全帳號合計上限）
    zh_sol = {"生命": "HP", "攻擊": "AT", "防禦": "DF", "魔防": "MagicDF"}
    rx_cov_sol = re.compile(r"全體士兵的(生命|攻擊|防禦|魔防)提升(?:<color=#DC143C>)?(\d+)%")
    soldier_dawn_max = dict.fromkeys(zh_sol.values(), 0)
    for cov in T.get("ConfigDataGodCovenantInfo", []):
        cid = cov.get("ID")
        cname = cov.get("Name")
        if not cid or not cname:
            continue
        flat = {}
        soldier_pct = dict.fromkeys(zh_sol.values(), 0)
        for gid in as_list(cov.get("LicenceBoardGridIDList")):
            g = lb_grids.get(gid)
            if not g:
                continue
            e = gc_effs.get(g.get("EffectId"))
            if not e:
                continue
            m = rx_cov_hero.search(e.get("Des") or "")
            if m and not m.group(3):
                k = m.group(1)
                flat[k] = flat.get(k, 0) + int(m.group(2))
            m = rx_cov_sol.search(e.get("Des") or "")
            if m:
                soldier_pct[zh_sol[m.group(1)]] += int(m.group(2))
        dawn = {}
        center_buffs = []
        for sgid in as_list(cov.get("SubGridList")):
            sg = gc_subgrids.get(sgid)
            if not sg:
                continue
            if sg.get("GridType") == 1:
                t = gc_subtmps.get(sg.get("BigRewardPrayTmplID")) or gc_subtmps.get(sg.get("RewardPrayTmplID")) or gc_subtmps.get(sg.get("GeneralPrayID"))
                if not t:
                    continue
                for pk, wk in (("MainPropertyID", "MainPropertyWeightList"), ("SubProperty1ID", "SubProperty1WeightList"), ("SubProperty2ID", "SubProperty2WeightList")):
                    pid = t.get(pk)
                    wlist = as_list(t.get(wk))
                    if pid and wlist:
                        code = pmt_enum.get(pid, "")
                        if "Hero" in code:
                            pn = prop_names.get(pid, code)
                            mx = max((x.get("Max", 0) for x in wlist if isinstance(x, dict)), default=0)
                            dawn[pn] = dawn.get(pn, 0) + mx
                        for st in soldier_dawn_max:
                            if code == f"PropertyModifyType_Soldier1_{st}Mul":
                                soldier_dawn_max[st] += max((x.get("Max", 0) for x in wlist if isinstance(x, dict)), default=0) / 100
            elif sg.get("GridType") == 2:
                t_gen = gc_bufftmps.get(sg.get("GeneralPrayID")) or {}
                t_rew = gc_bufftmps.get(sg.get("RewardPrayTmplID")) or {}
                for bidx in (1, 2, 3):
                    bname = t_rew.get(f"Buff{bidx}Name") or t_gen.get(f"Buff{bidx}Name")
                    w_all = as_list(t_gen.get(f"Buff{bidx}SWeightList")) + as_list(t_rew.get(f"Buff{bidx}SWeightList"))
                    if not bname or not w_all:
                        continue
                    vals = sorted(set(int(round(float((x.get("Param") or "0").rstrip("%")))) for x in w_all if isinstance(x, dict)))
                    max_entry = max(w_all, key=lambda x: float((x.get("Param") or "0").rstrip("%")))
                    cls = classify_dawn_center_buff(max_entry.get("BuffId"))
                    center_buffs.append({
                        "slot": bidx,
                        "id": f"dc_{cid}_{bidx}",
                        "name": bname,
                        "min": vals[0] if vals else 0,
                        "max": vals[-1] if vals else 0,
                        "_buff": max_entry.get("BuffId"),
                        **cls,
                    })
        for k, v in dawn.items():
            dawn_shared[k] = dawn_shared.get(k, 0) + v
        total = dict(flat)
        for k, v in dawn.items():
            total[k] = total.get(k, 0) + v
        covenants.append({
            "id": cid,
            "name": cname,
            "flat": flat,
            "dawn": dawn,
            "total": total,
            "center_buffs": center_buffs,
            "soldier_pct": soldier_pct,
        })

    # Build Equipment list
    slot_cn = {
        0: "武器", 1: "防具", 2: "頭飾", 3: "飾品",
    }
    # Special whitelisted SR equips kept for specific heroes (e.g. 169 橡樹外衣: +15% MagicDF for Luna [26])
    WHITELIST_SR_EQUIPS = {
        169: [26],  # 橡樹外衣 -> 露娜
    }
    equips = []
    equip_by_hero = {}
    for r in T.get("ConfigDataEquipmentInfo", []):
        eid = r.get("ID")
        name = r.get("Name")
        rank = r.get("Rank", 0)
        # Protobuf omits default enum value 0 (EquipmentType_Weapon)!
        etype = r.get("EquipmentType", 0)
        is_wl_sr = eid in WHITELIST_SR_EQUIPS
        if not eid or not name or etype not in (0, 1, 2, 3) or (rank < 4 and not is_wl_sr):
            continue
        # Max level = 50 -> base + up * 49 / 10
        stats = {}
        for k in (1, 2):
            pid = r.get(f"Property{k}_ID")
            if not pid:
                continue
            base = r.get(f"Property{k}_Value", 0)
            up = r.get(f"Property{k}_LevelUpValue", 0)
            max_v = round(base + up * 49 / 10.0)
            pcode = pmt_enum.get(pid, str(pid))
            stats[pcode] = {"name": prop_names.get(pid, pcode), "max": max_v, "base": base, "up": up}

        skill_ids = as_list(r.get("SkillIds"))
        max_sk = skills_by_id.get(skill_ids[-1]) if skill_ids else None
        sk_props = extract_buff_props(max_sk) if max_sk else []

        hero_ids = list(WHITELIST_SR_EQUIPS[eid]) if is_wl_sr else as_list(r.get("SkillHero"))
        if not is_wl_sr:
            for hid in hero_ids:
                equip_by_hero.setdefault(hid, []).append(eid)

        equips.append({
            "id": eid,
            "name": f"[SR] {name}" if is_wl_sr else name,
            "rank": rank,  # 4=SSR, 3=SR
            "whitelisted_sr": is_wl_sr,
            "slot": etype,
            "slot_name": slot_cn.get(etype, equip_type_enum.get(etype, str(etype))),
            "icon": icon_stem(r.get("Icon")),
            "stats": stats,
            "skill_name": max_sk.get("Name", "") if max_sk else "",
            "skill_desc": strip_tags(max_sk.get("Desc", "")) if max_sk else "",
            "skill_props": sk_props,
            "_scope_skills": skill_ids[-1:],
            "hero_ids": hero_ids,
            "army_ids": as_list(r.get("ArmyIds")),
            "job_ids": as_list(r.get("JobIds")),
        })

        # Emit SP Equipment variant when hotfix SP fields (39/40/42/45) are present
        sp_sk_id = r.get("SPSkillId")
        if r.get("IsSPEquip") or sp_sk_id:
            sp_sk = skills_by_id.get(sp_sk_id) if sp_sk_id else max_sk
            sp_props = extract_buff_props(sp_sk) if sp_sk else list(sk_props)
            desc_parts = [strip_tags(sp_sk.get("Desc", ""))] if sp_sk else []
            for ext_sid in as_list(r.get("SPExtSkillIds")):
                ext_sk = skills_by_id.get(ext_sid)
                if ext_sk and ext_sk.get("Desc"):
                    desc_parts.append(f"[{ext_sk.get('Name') or '擴展詞條'}] {strip_tags(ext_sk.get('Desc', ''))}")
            sp_eid = 10000 + eid
            for hid in hero_ids:
                equip_by_hero.setdefault(hid, []).append(sp_eid)
            equips.append({
                "id": sp_eid,
                "name": f"[SP] {name}",
                "rank": rank,
                "slot": etype,
                "slot_name": slot_cn.get(etype, equip_type_enum.get(etype, str(etype))),
                "icon": icon_stem(r.get("SPIcon") or r.get("Icon")),
                "stats": stats,
                "skill_name": sp_sk.get("Name", "") if sp_sk else "",
                "skill_desc": "\n".join(p for p in desc_parts if p),
                "skill_props": sp_props,
                "_scope_skills": [sp_sk_id or (skill_ids or [None])[-1]] + as_list(r.get("SPExtSkillIds")),
                "hero_ids": hero_ids,
                "army_ids": as_list(r.get("ArmyIds")),
                "job_ids": as_list(r.get("JobIds")),
            })

    # Build Heroes & Skills
    char_img_by_id = idx("ConfigDataCharImageInfo")
    rank_map = {1: "N", 2: "R", 3: "SR", 4: "SSR", 5: "LLR"}
    active_skills_map = {}

    def register_skill(sid):
        s = skills_by_id.get(sid)
        if not s:
            return None
        if sid not in active_skills_map:
            # Find any restrain buffs (recursing into BuffPack / Aura / AttachBuff)
            r_list = []
            r_list.extend(collect_restrain_from_buff_ids(as_list(s.get("PassiveBuffs_ID")), is_passive=True))
            r_list.extend(collect_restrain_from_buff_ids(as_list(s.get("SelfBuffs_ID")) + as_list(s.get("TargetBuffs_ID")), is_passive=False))
            r_list = dedup_restrain_list(r_list)
            all_b_ids = as_list(s.get("PassiveBuffs_ID")) + as_list(s.get("SelfBuffs_ID")) + as_list(s.get("Buffs_ID")) + as_list(s.get("TargetBuffs_ID"))
            clean_desc = strip_tags(s.get("Desc", ""))
            stat_convs = normalize_stat_conversions(collect_stat_conversions_from_buff_ids(all_b_ids))
            if not stat_convs and sid not in (12224, 12179, 12219):
                stat_convs = fallback_parse_stat_conversions(clean_desc, s.get("Name", ""))
            aoe = is_aoe_skill(s)
            mag = is_magic_skill(s)
            type_text = s.get("TypeText", "") or ""
            segments = parse_skill_segments(s)
            # 13125 影舞千瘡 (穆寧 3C): 0.6x extra attack is conditional 0..2x via multAdd slider, not a fixed 2nd segment
            if sid == 13125 and len(segments) >= 2:
                segments = [segments[0]]
            mult = segments[0]["mult"] if segments else parse_skill_multiplier(s.get("Desc", ""), s.get("Power"), s.get("SkillType", 0), type_text)
            is_act = bool(s.get("IsActiveSkill"))
            is_hyb = is_act and ("[被動]" in clean_desc or "[指揮]" in clean_desc)
            is_attack = ("傷害" in type_text) and (mult is not None and mult > 0)
            if not is_attack and type_text in ("支援", "治療", "超絕強化", "被動", "變身", "召喚"):
                # Prevent non-damage support/passive/transform skills from leaking secondary multipliers
                mult = None
                segments = []
            is_status_skill = (not is_attack) and (
                bool(stat_convs)
                or type_text in ("支援", "超絕強化", "變身", "主動")
            )
            excl_groups = set()
            if not is_attack:
                excl_groups.update(collect_excl_subtypes_from_buff_ids(all_b_ids))
                for c in stat_convs:
                    if not c.get("replace") and c.get("buff_name"):
                        excl_groups.add(f"conv_{c['buff_name']}_{c['src']}_{c['dst']}")
                if type_text == "超絕強化":
                    excl_groups.add("faction_buff")
            active_skills_map[sid] = {
                "id": sid,
                "name": s.get("Name", ""),
                "icon": icon_stem(s.get("Icon")),
                "desc": clean_desc,
                "is_active": is_act,
                "is_attack": is_attack,
                "is_status_skill": is_status_skill,
                "is_hybrid": is_hyb,
                "type_text": type_text,
                "cd": s.get("CDText", ""),
                "distance": s.get("DistanceText", ""),
                "range": s.get("RangeText", ""),
                "power": s.get("Power"),
                "mult": mult,
                "is_aoe": aoe,
                "is_magic": mag,
                "segments": segments,
                **as_magic(s, mag),
                "restrain": r_list,
                "stat_conversions": stat_convs,
                "excl_groups": sorted(excl_groups),
            }
        return sid

    # Index SP Soldiers' 2nd-stage expanded usable heroes
    sp_soldier_expand_by_hero = {}
    for sps in T.get("ConfigDataSPSoldierInfo", []):
        sp_sid = sps.get("ID")
        if not sp_sid or not sps.get("Useable"):
            continue
        for ehid in as_list(sps.get("SecondStageExpandHeroList")):
            sp_soldier_expand_by_hero.setdefault(ehid, set()).add(sp_sid)

    # Index SP Heroes & 5 Fetter Tracks (5 per hero in same order as HeartFetterInfo)
    sp_by_hero = idx("ConfigDataSPHeroInfo")
    pro_by_hero = idx("ConfigDataSSRProHeroInfo")  # R、SR 英雄升階（利亞特）：成長、天賦換掉，另給技能、士兵與常駐加成
    heart_rows_all = T.get("ConfigDataHeroHeartFetterInfo", [])
    fetter_rows_all = T.get("ConfigDataHeroFetterInfo", [])
    fetter_mul_by_hero = {}
    heart_add_by_hero = {}  # 心之羈絆 Lv10 固定值（生命／雙防）
    legion_cmd_by_hero = {}  # 軍團羈絆 Lv10 指揮加成
    for i, hr in enumerate(heart_rows_all):
        hid_f = hr.get("ID")
        if not hid_f:
            continue
        muls = {"HP": 0, "AT": 0, "Magic": 0, "DF": 0, "MagicDF": 0, "DEX": 0}
        legion = {"HP": 0, "AT": 0, "DF": 0, "MagicDF": 0}
        code_to_stat = {
            "PropertyModifyType_Hero3_HPMul": "HP",
            "PropertyModifyType_Hero3_ATMul": "AT",
            "PropertyModifyType_Hero3_MagicMul": "Magic",
            "PropertyModifyType_Hero3_DFMul": "DF",
            "PropertyModifyType_Hero3_MagicDFMul": "MagicDF",
            "PropertyModifyType_Hero3_DEXMul": "DEX",
        }
        # 5 Fetter tracks Lv10
        for tr in fetter_rows_all[i * 5 : (i + 1) * 5]:
            gids = as_list(tr.get("GotSkills_ID"))
            if not gids:
                continue
            for p in extract_buff_props(skills_by_id.get(gids[-1])):
                sk_k = code_to_stat.get(p["prop_code"])
                if sk_k:
                    muls[sk_k] += p["value"]
                for cmd_k in legion:
                    if p["prop_code"] == f"PropertyModifyType_Hero3_{cmd_k}CmdAdd":
                        legion[cmd_k] += p["value"] / 100
        # Heart Fetter Lv10 (+5% all stats)
        for u in as_list(hr.get("UnlockSkills_ID")):
            if isinstance(u, dict) and (u.get("HeartFetterLevel") or u.get("Value")) == 10:
                sid10 = u.get("SkillId") or u.get("TypeUrl")
                for p in extract_buff_props(skills_by_id.get(sid10)):
                    sk_k = code_to_stat.get(p["prop_code"])
                    if sk_k:
                        muls[sk_k] += p["value"]
        hearts = as_list(hr.get("HeroHeartFetterSkills"))
        heart_add = dict.fromkeys(muls, 0)
        for p in extract_buff_props(skills_by_id.get(hearts[-1])) if hearts else []:
            m_h = re.fullmatch(r"PropertyModifyType_Hero3_(HP|AT|Magic|DF|MagicDF|DEX)Add", p["prop_code"])
            if m_h:
                heart_add[m_h.group(1)] += p["value"]
        heart_add_by_hero[hid_f] = heart_add
        fetter_mul_by_hero[hid_f] = muls
        legion_cmd_by_hero[hid_f] = legion

    # Factions (陣營) from ConfigDataHeroTagInfo
    factions = []
    hero_factions_map = {}
    for ft in sorted(T.get("ConfigDataHeroTagInfo", []), key=lambda x: x.get("ID", 0)):
        fid = ft.get("ID")
        fname = (ft.get("Name") or "").strip()
        if not fid or not fname:
            continue
        factions.append({
            "id": fid,
            "name": fname,
            "icon": icon_stem(ft.get("Icon")),
        })
        for rhid in as_list(ft.get("RelatedHeros_ID")):
            hero_factions_map.setdefault(rhid, set()).add(fid)

    heroes = []
    hero_talent_skill_ids = {}
    hero_talent_stars = {}  # 同上，但保留 1～6 星各階段的技能編號
    for h in T.get("ConfigDataHeroInfo", []):
        if not h.get("Useable"):
            continue
        hid = h.get("ID")
        name = h.get("Name")
        if not hid or not name:
            continue

        pro = pro_by_hero.get(hid) or {}
        h = {**h, **{k: v for k, v in pro.items() if v and (k.endswith("Star") or k.endswith("Cmd_INI"))}}
        star_mul = {
            "HP": as_list(h.get("HPStar")),
            "AT": as_list(h.get("ATStar")),
            "Magic": as_list(h.get("MagicStar")),
            "DF": as_list(h.get("DFStar")),
            "MagicDF": as_list(h.get("MagicDFStar")),
            "DEX": as_list(h.get("DEXStar")),
        }

        conn_ids = []
        if h.get("JobConnection_ID"):
            conn_ids.append(h["JobConnection_ID"])
        for cid in as_list(h.get("UseableJobConnections_ID")):
            if cid not in conn_ids:
                conn_ids.append(cid)

        # Sum Job Mastery Add bonuses (Hero3_*Add) across ALL job connections
        add_code_to_stat = {
            "PropertyModifyType_Hero3_HPAdd": "HP",
            "PropertyModifyType_Hero3_ATAdd": "AT",
            "PropertyModifyType_Hero3_MagicAdd": "Magic",
            "PropertyModifyType_Hero3_DFAdd": "DF",
            "PropertyModifyType_Hero3_MagicDFAdd": "MagicDF",
            "PropertyModifyType_Hero3_DEXAdd": "DEX",
        }
        mastery_add = {"HP": 0, "AT": 0, "Magic": 0, "DF": 0, "MagicDF": 0, "DEX": 0}
        for cid in conn_ids:
            jc = jobconn_by_id.get(cid)
            if not jc:
                continue
            j = jobs_by_id.get(jc.get("Job_ID"), {})
            for k in (1, 2, 3):
                pid = j.get(f"Property{k}_ID")
                if not pid:
                    continue
                sk_k = add_code_to_stat.get(pmt_enum.get(pid, ""))
                if sk_k:
                    mastery_add[sk_k] += j.get(f"Property{k}_Value", 0)

        # Check SP form
        sp = sp_by_hero.get(hid)
        sp_star_mul = None
        sp_conn_id = sp.get("JobConnection_ID") if sp else None
        sp_mastery_extra = {"HP": 0, "AT": 0, "Magic": 0, "DF": 0, "MagicDF": 0, "DEX": 0}
        if sp and sp_conn_id:
            sp_star_mul = {
                "HP": as_list(sp.get("HPStar")) or star_mul["HP"],
                "AT": as_list(sp.get("ATStar")) or star_mul["AT"],
                "Magic": as_list(sp.get("MagicStar")) or star_mul["Magic"],
                "DF": as_list(sp.get("DFStar")) or star_mul["DF"],
                "MagicDF": as_list(sp.get("MagicDFStar")) or star_mul["MagicDF"],
                "DEX": as_list(sp.get("DEXStar")) or star_mul["DEX"],
            }
            sp_jc = jobconn_by_id.get(sp_conn_id)
            if sp_jc:
                sp_j = jobs_by_id.get(sp_jc.get("Job_ID"), {})
                for k in (1, 2, 3):
                    pid = sp_j.get(f"Property{k}_ID")
                    if not pid:
                        continue
                    sk_k = add_code_to_stat.get(pmt_enum.get(pid, ""))
                    if sk_k:
                        sp_mastery_extra[sk_k] += sp_j.get(f"Property{k}_Value", 0)

        # SP 第二階段獎勵（固定兩項屬性 +5%，與羈絆同區相加）
        sp_stage_mul = {k: 0 for k in sp_mastery_extra}
        if sp and sp_conn_id:
            rb = buffs_by_id.get(sp.get("SecondStageRewardBuffId")) or {}
            for n in range(1, 7):
                m_sp = re.fullmatch(r"PropertyModifyType_Hero3_(HP|AT|Magic|DF|MagicDF|DEX)Mul", pmt_enum.get(rb.get(f"Property{n}_ID"), "") or "")
                if m_sp:
                    sp_stage_mul[m_sp.group(1)] += rb.get(f"Property{n}_Value", 0)

        fetter_mul = fetter_mul_by_hero.get(hid, {"HP": 3000, "AT": 3000, "Magic": 3000, "DF": 3000, "MagicDF": 3000, "DEX": 3000})

        fetter_mul = dict(fetter_mul)
        for bid in as_list(pro.get("Buffer_IDs")):  # 升階的常駐加成（生命、防禦 +5%），和羈絆同一區相加
            rb = buffs_by_id.get(bid, {})
            for n in range(1, 6):
                m_pro = re.search(r"Hero\d_(HP|AT|Magic|DF|MagicDF|DEX)Mul$", pmt_enum.get(rb.get(f"Property{n}_ID"), "") or "")
                if m_pro:
                    fetter_mul[m_pro.group(1)] += rb.get(f"Property{n}_Value", 0)

        heart_add = heart_add_by_hero.get(hid) or dict.fromkeys(sp_stage_mul, 0)

        hero_jobs = []
        hero_skill_ids = []
        talent_desc = ""
        talent_name = ""
        talent_icon = ""
        talent_restrain = []
        talent_conversions = []

        for sid in as_list(h.get("Skills_ID")):
            if register_skill(sid) and sid not in hero_skill_ids:
                hero_skill_ids.append(sid)

        aw = awaken_by_id.get(hid, {})
        aw_sid = aw.get("Level2SkillID")
        if aw_sid and register_skill(aw_sid) and aw_sid not in hero_skill_ids:
            hero_skill_ids.append(aw_sid)

        for sid in as_list(pro.get("StageRewardSkills")):
            if register_skill(sid) and sid not in hero_skill_ids:
                hero_skill_ids.append(sid)

        if sp:
            for sid in as_list(sp.get("SecondStageRewardSkills")):
                if register_skill(sid) and sid not in hero_skill_ids:
                    hero_skill_ids.append(sid)

        def build_job_entry(cid, is_sp=False):
            nonlocal talent_name, talent_desc, talent_icon, talent_restrain, talent_conversions
            jc = jobconn_by_id.get(cid)
            if not jc:
                return None
            j = jobs_by_id.get(jc.get("Job_ID"), {})
            jrank = j.get("Rank", 0)
            tids = (not is_sp and as_list(pro.get("TalentSkill_IDs"))) or as_list(jc.get("TalentSkill_IDs"))
            j_tname, j_tdesc, j_ticon, j_trestrain, j_tconvs = "", "", "", [], []
            if tids:
                ts = skills_by_id.get(tids[-1], {})
                j_tname = ts.get("Name", "")
                j_tdesc = strip_tags(ts.get("Desc", ""))
                j_ticon = icon_stem(ts.get("Icon"))
                t_bids = as_list(ts.get("PassiveBuffs_ID")) + as_list(ts.get("SelfBuffs_ID")) + as_list(ts.get("Buffs_ID"))
                j_trestrain = dedup_restrain_list(
                    collect_restrain_from_buff_ids(
                        as_list(ts.get("PassiveBuffs_ID")) + as_list(ts.get("SelfBuffs_ID")),
                        is_passive=True,
                    )
                )
                j_tconvs = normalize_stat_conversions(collect_stat_conversions_from_buff_ids(t_bids))
                if not j_tconvs:
                    j_tconvs = fallback_parse_stat_conversions(j_tdesc, j_tname)
                if not is_sp and not talent_desc:
                    talent_name, talent_desc, talent_icon, talent_restrain, talent_conversions = j_tname, j_tdesc, j_ticon, j_trestrain, j_tconvs
                hero_talent_stars.setdefault(f"{hid}_sp" if is_sp else str(hid), tids)
                if is_sp:
                    hero_talent_skill_ids[f"{hid}_sp"] = tids[-1]
                elif str(hid) not in hero_talent_skill_ids:
                    hero_talent_skill_ids[str(hid)] = tids[-1]

            jlv_ids = as_list(jc.get("JobLevels_ID"))
            for jlid in jlv_ids:
                jl = joblv_by_id.get(jlid, {})
                gs = jl.get("GotSkill_ID")
                if gs and register_skill(gs) and gs not in hero_skill_ids:
                    hero_skill_ids.append(gs)

            if not jlv_ids or (not is_sp and jrank < 4):
                return None
            top_jl = joblv_by_id.get(jlv_ids[-1], {})
            army = armies_by_id.get(j.get("Army_ID"), {})
            use_stars = sp_star_mul if is_sp and sp_star_mul else star_mul
            ini, up, lv70_6star, max_white_6star = {}, {}, {}, {}
            for stat_k in ("HP", "AT", "Magic", "DF", "MagicDF", "DEX"):
                iv = top_jl.get(f"{stat_k}_INI", 0)
                uv = top_jl.get(f"{stat_k}_UP", 0)
                ini[stat_k] = iv
                up[stat_k] = uv
                s_arr = use_stars[stat_k]
                sm = s_arr[-1] if s_arr else 0
                bare = (iv + uv * 69 / 10.0) * (1.0 + sm / 10000.0)
                lv70_6star[stat_k] = round(bare)
                fm = fetter_mul.get(stat_k, 3000) + (sp_stage_mul.get(stat_k, 0) if is_sp else 0)
                ma = mastery_add.get(stat_k, 0) + heart_add.get(stat_k, 0) + (sp_mastery_extra.get(stat_k, 0) if is_sp else 0)
                max_white_6star[stat_k] = round(bare * (1.0 + fm / 10000.0) + ma)

            return {
                "conn_id": cid,
                "job_id": jc.get("Job_ID"),
                "name": f"[SP] {j.get('Name', '')}" if is_sp else j.get("Name", ""),
                "raw_name": j.get("Name", ""),
                "is_sp": is_sp,
                "rank": jrank,
                "army_id": j.get("Army_ID"),
                "army_name": army.get("Name", ""),
                "army_tag": army.get("ArmyTag", 0),
                "is_melee": bool(j.get("IsMelee")),
                # 完整部隊交戰用：[一般普攻, 對空或隔 2 格的普攻]、會不會飛（MoveType 4）
                "atk": use_attack(j.get("MeleeATK_ID"), j.get("RangeATK_ID")),
                "fly": j.get("MoveType") == 4,
                "move": j.get("BF_MovePoint") or 0,
                # 普攻的物魔類型以普攻技能的 IsMagic 為準（白字高低無法判斷索妮婭等混合職業）
                "atk_magic": bool((skills_by_id.get(j.get("RangeATK_ID") or j.get("MeleeATK_ID")) or {}).get("IsMagic")),
                "ini": ini,
                "up": up,
                "lv70_6star": lv70_6star,
                "max_white_6star": max_white_6star,
                "talent_name": j_tname if is_sp else "",
                "talent_desc": j_tdesc if is_sp else "",
                "talent_icon": j_ticon if is_sp else "",
                "talent_restrain": j_trestrain if is_sp else [],
                "talent_conversions": j_tconvs if is_sp else [],
            }

        for cid in conn_ids:
            entry = build_job_entry(cid, is_sp=False)
            if entry:
                hero_jobs.append(entry)

        # Put SP job LAST (so hero.jobs[hero.jobs.length - 1] OR explicit default_job_conn_id picks SP first!)
        default_conn_id = hero_jobs[-1]["conn_id"] if hero_jobs else 0
        if sp_conn_id:
            sp_entry = build_job_entry(sp_conn_id, is_sp=True)
            if sp_entry:
                hero_jobs.insert(0, sp_entry)
                default_conn_id = sp_entry["conn_id"]

        if not hero_jobs:
            continue

        # Collect usable Rank>=3 + SP soldiers for this hero
        h_sids = set(as_list(h.get("TechCanLearnSoldiers_ID")))
        if h.get("Soldier_ID"):
            h_sids.add(h["Soldier_ID"])
        for jcid in as_list(h.get("UseableJobConnections_ID")):
            jc_s = jobconn_by_id.get(jcid)
            if not jc_s:
                continue
            for jlvid in as_list(jc_s.get("JobLevels_ID")):
                jl_s = joblv_by_id.get(jlvid)
                if jl_s and jl_s.get("GotSoldier_ID"):
                    h_sids.add(jl_s["GotSoldier_ID"])
        if sp_conn_id:
            jc_sp = jobconn_by_id.get(sp_conn_id)
            if jc_sp:
                for jlvid in as_list(jc_sp.get("JobLevels_ID")):
                    jl_s = joblv_by_id.get(jlvid)
                    if jl_s and jl_s.get("GotSoldier_ID"):
                        h_sids.add(jl_s["GotSoldier_ID"])
        # SP 英雄解鎖後額外獲得的士兵
        h_sids.update(as_list((sp_by_hero.get(hid) or {}).get("SecondStageRewardSoldiers")))
        h_sids.update(as_list(pro.get("StageRewardSoldiers")))
        soldiers_by_id_map = idx("ConfigDataSoldierInfo")
        usable_soldiers = set()
        for sid in h_sids:
            sobj = soldiers_by_id_map.get(sid)
            if not sobj or sobj.get("Rank", 0) < 3:
                continue
            usable_soldiers.add(sid)
            if (sid + 5000) in soldiers_by_id_map:
                usable_soldiers.add(sid + 5000)
        for sp_sid in sp_soldier_expand_by_hero.get(hid, ()):
            if sp_sid in soldiers_by_id_map:
                usable_soldiers.add(sp_sid)

        # Expand SkillType_SkillSelect (34) child attack skills & BuffType_SkillChange (71) state-gated skills
        expanded_skill_ids = []
        for sid in hero_skill_ids:
            if sid not in expanded_skill_ids:
                expanded_skill_ids.append(sid)
            raw_sk = skills_by_id.get(sid)
            if not raw_sk:
                continue
            parent_name = raw_sk.get("Name", "")
            # 1) Multi-choice SkillType_SkillSelect (34)
            if raw_sk.get("SkillType") == 34:
                for csid in as_list(raw_sk.get("SkillTypeParam4")):
                    if not isinstance(csid, int) or csid == sid:
                        continue
                    if register_skill(csid):
                        cobj = active_skills_map[csid]
                        if cobj.get("is_attack"):
                            cobj["parent_skill_id"] = sid
                            cobj["parent_skill_name"] = parent_name
                            if csid not in expanded_skill_ids:
                                expanded_skill_ids.append(csid)
            # 2) Transform / Stance BuffType_SkillChange (71)
            sc_bids = as_list(raw_sk.get("Buffs_ID")) + as_list(raw_sk.get("SelfBuffs_ID")) + as_list(raw_sk.get("PassiveBuffs_ID"))
            sc_list = collect_skill_changes_from_buff_ids(sc_bids)
            if sc_list:
                unlocked = []
                for sc in sc_list:
                    nsid = sc["new_sid"]
                    if nsid == sid:
                        continue
                    raw_nsk = skills_by_id.get(nsid)
                    if not raw_nsk:
                        continue
                    # 2a) SkillChange -> SkillType_SkillSelect (34) (e.g. Ryza 鑰力轉換 -> 核心道具 -> 爆裂海膽 / 銀蓮花炎燒)
                    if raw_nsk.get("SkillType") == 34:
                        sel_name = raw_nsk.get("Name", "") or parent_name
                        for csid in as_list(raw_nsk.get("SkillTypeParam4")):
                            if not isinstance(csid, int) or csid == sid or csid == nsid:
                                continue
                            if register_skill(csid):
                                cobj = active_skills_map[csid]
                                if cobj.get("is_attack"):
                                    cobj.setdefault("parent_skill_id", sid)
                                    cobj.setdefault("parent_skill_name", sel_name)
                                    cobj.setdefault("requires_state", {
                                        "skill_id": sid,
                                        "skill_name": parent_name,
                                        "state_name": sc.get("buff_name") or sel_name,
                                    })
                                    unlocked.append(csid)
                                    if csid not in expanded_skill_ids:
                                        expanded_skill_ids.append(csid)
                    elif register_skill(nsid):
                        nobj = active_skills_map[nsid]
                        if nobj.get("is_attack"):
                            nobj.setdefault("requires_state", {
                                "skill_id": sid,
                                "skill_name": parent_name,
                                "state_name": sc.get("buff_name") or parent_name,
                            })
                            unlocked.append(nsid)
                            if nsid not in expanded_skill_ids:
                                expanded_skill_ids.append(nsid)
                if unlocked and sid in active_skills_map:
                    active_skills_map[sid]["unlocks_skills"] = sorted(set(active_skills_map[sid].get("unlocks_skills", []) + unlocked))
                    active_skills_map[sid]["is_status_skill"] = True
        hero_skill_ids = expanded_skill_ids

        cimg = char_img_by_id.get(h.get("CharImage_ID"), {})
        hero_icon = icon_stem(cimg.get("RoundHeadImage") or cimg.get("SmallHeadImage") or cimg.get("CardHeadImage"))
        heroes.append({
            "id": hid,
            "name": name,
            "name_eng": (h.get("Name_Eng") or "").strip(),
            "factions": sorted(hero_factions_map.get(hid, set())),
            "rank": rank_map.get(h.get("Rank", 0), "SSR"),
            "icon": hero_icon,
            "has_sp": bool(sp_conn_id),
            "default_job_conn_id": default_conn_id,
            "star_mul": star_mul,
            "sp_star_mul": sp_star_mul,
            "fetter_mul": fetter_mul,
            "mastery_add": mastery_add,
            "sp_mastery_extra": sp_mastery_extra if sp_conn_id else None,
            "sp_stage_mul": sp_stage_mul if sp_conn_id else None,
            "heart_add": heart_add,
            "talent_name": talent_name,
            "talent_desc": strip_tags(talent_desc),
            "talent_icon": talent_icon,
            "talent_restrain": talent_restrain,
            "stat_conversions": talent_conversions,
            "jobs": hero_jobs,
            "skills": hero_skill_ids,
            "awaken_skill": aw_sid,
            "heart_fetter": heart_by_hero.get(hid),
            "casting": build_casting_for_hero(h),
            "exclusive_equips": equip_by_hero.get(hid, []),
            "soldier_ids": sorted(usable_soldiers),
            "soldier_cmd": {k: (h.get(f"{k}Cmd_INI") or 0) / 100 for k in ("HP", "AT", "DF", "MagicDF")},
            "sp_soldier_cmd": {k: (sp_by_hero[hid].get(f"{k}Cmd_INI") or 0) / 100 for k in ("HP", "AT", "DF", "MagicDF")} if sp_conn_id and hid in sp_by_hero else None,
            "legion_cmd": legion_cmd_by_hero.get(hid),
        })

    # Enchants (Resonance sets): Effect1 = 2件, Effect2 = 4件
    resonances = []
    for r in T.get("ConfigDataResonanceInfo", []):
        rid = r.get("ID")
        name = r.get("Name")
        if not rid or not name:
            continue
        s2 = skills_by_id.get(r.get("Effect1"), {})
        s4 = skills_by_id.get(r.get("Effect2"), {})
        resonances.append({
            "id": rid,
            "name": name,
            "icon": icon_stem(r.get("SmallIcon") or r.get("ActiveIcon")),
            "desc2": strip_tags(s2.get("Desc", "")),
            "desc4": strip_tags(s4.get("Desc", "")),
            "props2": extract_buff_props(s2),
            "props4": extract_buff_props(s4),
        })

    # Enchant max ranges by template
    enchant_templates = []
    for r in T.get("ConfigDataEnchantTemplateInfo", []):
        tid = r.get("ID")
        if not tid:
            continue
        props = []
        for i in range(1, 17):
            pid = r.get(f"Property{i}_ID")
            if not pid:
                continue
            vals = as_list(r.get(f"ValueRange{i}"))
            max_v = max((x.get("Max", 0) for x in vals if isinstance(x, dict)), default=0)
            props.append({
                "prop": prop_names.get(pid, str(pid)),
                "code": pmt_enum.get(pid, ""),
                "max": max_v,
                "is_mul": is_mul_prop(pid),
            })
        if props:
            enchant_templates.append({"id": tid, "name": r.get("Name", ""), "props": props})

    # Build Playable Soldiers list (Rank >= 3 + SP referenced by playable heroes)
    all_hero_sids = set()
    for h_entry in heroes:
        all_hero_sids.update(h_entry.get("soldier_ids", []))
    soldiers_by_id = idx("ConfigDataSoldierInfo")

    # 練兵場滿級科技：TechType 1/3 = 兵種科技（常駐加成或條件加成），TechType 2 = 單一士兵專屬
    tech_lv = idx("ConfigDataTrainingTechLevelInfo")
    SOL_STATS = ("HP", "AT", "DF", "MagicDF")
    soldier_tech = {}
    unit_tech_pct = {}
    for t in T.get("ConfigDataTrainingTechInfo", []):
        lv_ids = as_list(t.get("TechLevelupInfoList"))
        top = tech_lv.get(lv_ids[-1], {}) if lv_ids else {}
        props = extract_buff_props(skills_by_id.get(top.get("SoldierSkillID"), {}))
        always = [(p["prop_code"].replace("PropertyModifyType_Soldier1_", ""), p["value"]) for p in props if "_Soldier1_" in p["prop_code"]]
        if t.get("TechType") == 2:
            pct = {st: sum(v for k, v in always if k == f"{st}Mul") / 100 for st in SOL_STATS}
            for sid_t in as_list(t.get("SoldierIDRelated")):
                unit_tech_pct[sid_t] = pct
            continue
        for aid in as_list(t.get("ArmyIDRelated")):
            e = soldier_tech.setdefault(str(aid), {"flat": dict.fromkeys(SOL_STATS, 0), "pct": dict.fromkeys(SOL_STATS, 0), "ultimate": 0, "conditions": []})
            for st in SOL_STATS:
                e["flat"][st] += sum(v for k, v in always if k == f"{st}Add")
                e["pct"][st] += sum(v for k, v in always if k == f"{st}Mul") / 100
            if "終極特訓" in (t.get("Name") or ""):
                # 每級 +1%，獨立記錄讓使用者可直接選等級
                e["ultimate"] = max((v for k, v in always if k == "ATMul"), default=0) / 100
            if not always:
                e["conditions"].append({"id": t["ID"], "name": t.get("Name", ""), "desc": strip_tags(top.get("Description", ""))})

    soldiers = []
    for sid in sorted(all_hero_sids):
        s = soldiers_by_id.get(sid)
        if not s:
            continue
        sk_ids = as_list(s.get("Skills_ID"))
        sk = skills_by_id.get(sk_ids[-1], {}) if sk_ids else {}
        is_sp = sid >= 5000
        army_obj = armies_by_id.get(s.get("Army_ID"), {})
        soldiers.append({
            "id": sid,
            "name": ("[SP] " if is_sp else "") + (s.get("Name") or ""),
            "is_sp": is_sp,
            "army": army_obj.get("Name", ""),
            "skill_desc": strip_tags(sk.get("Desc", "")),
            "army_id": s.get("Army_ID"),
            "is_melee": bool(s.get("IsMelee")),
            "atk": use_attack(s.get("MeleeATK_ID"), s.get("RangeATK_ID")),
            "spd": s.get("MoveSPD_INI") or 400,
            "fly": s.get("MoveType") == 4,
            "ini": {k: s.get(f"{k}_INI") or 0 for k in SOL_STATS},
            "up": {k: s.get(f"{k}_UP") or 0 for k in SOL_STATS},
            "tech_pct": unit_tech_pct.get(sid),
        })

    army_icons = {}
    for a in T.get("ConfigDataArmyInfo", []):
        atag = a.get("ArmyTag")
        aicon = icon_stem(a.get("Icon_NoBack") or a.get("Icon"))
        if atag and aicon and str(atag) not in army_icons:
            army_icons[str(atag)] = aicon

    # Special Hero-Specific Offensive Summons (excludes generic 骷髏/狼/天使/爆彈 etc.)
    HERO_SUMMONS = {
        "99287": [
            {"id": "sum_99287_sword", "name": "魔劍", "inheritPct": 90, "inheritEquip": True, "armyTag": 9, "armyName": "魔物", "dmgType": "magic", "skillIds": [13176], "note": "繼承魔骸劍使裝備特性及90%基礎屬性（汲魂魔刃為0.8x×40段）"},
        ],
        "99232": [
            {"id": "sum_99232_light", "name": "光輝獨角獸", "inheritPct": 90, "inheritEquip": True, "armyTag": 8, "armyName": "僧侶", "dmgType": "magic", "skillIds": [12668], "note": "繼承輝耀聖召使裝備特性及90%基礎屬性"},
            {"id": "sum_99232_thunder", "name": "聖雷獨角獸", "inheritPct": 90, "inheritEquip": True, "armyTag": 7, "armyName": "法師", "dmgType": "magic", "skillIds": [12666, 10704], "note": "繼承輝耀聖召使裝備特性及90%基礎屬性"},
        ],
        "99257": [
            {"id": "sum_99257_aquarius", "name": "水瓶座·阿葵亞", "inheritPct": 100, "inheritEquip": False, "armyTag": 5, "armyName": "水兵", "dmgType": "magic", "skillIds": [13051], "note": "星靈召喚（繼承召喚時屬性）"},
            {"id": "sum_99257_leo", "name": "獅子座·洛基", "inheritPct": 100, "inheritEquip": False, "armyTag": 8, "armyName": "僧侶", "dmgType": "magic", "skillIds": [13052], "note": "星靈召喚（繼承召喚時屬性）"},
            {"id": "sum_99257_aries", "name": "白羊座·阿莉耶絲", "inheritPct": 100, "inheritEquip": False, "armyTag": 7, "armyName": "法師", "dmgType": "magic", "skillIds": [13053], "note": "星靈召喚（繼承召喚時屬性）"},
        ],
        "99263": [
            {"id": "sum_99263_drake", "name": "戰爪亞龍", "inheritPct": 120, "inheritEquip": False, "armyTag": 28, "armyName": "龍", "dmgType": "phys", "skillIds": [10324], "note": "繼承西布莉120%基礎屬性"},
        ],
        "99272": [
            {"id": "sum_99272_shadow", "name": "幻身綽影", "inheritPct": 100, "inheritEquip": True, "armyTag": None, "armyName": "同本體", "dmgType": "phys", "inheritHeroSkills": True, "note": "繼承本體屬性與攻擊技能（不可釋放纏影）"},
        ],
        "99193": [
            {"id": "sum_99193_qiong", "name": "映射之影·瓊", "inheritPct": 110, "inheritEquip": False, "armyTag": 6, "armyName": "弓兵", "dmgType": "phys", "inheritHeroSkills": True, "note": "繼承康娜對應屬性的110%"},
        ],
        "72": [
            {"id": "sum_72_asura", "name": "修羅分身", "inheritPct": 100, "inheritEquip": False, "armyTag": 2, "armyName": "步兵", "dmgType": "phys", "skillIds": [11775, 11771], "note": "繼承萊恩哈特當前屬性100%"},
        ],
        "1": [
            {"id": "sum_1_clone", "name": "劍士分身", "inheritPct": 100, "inheritEquip": False, "armyTag": 2, "armyName": "步兵", "dmgType": "phys", "skillIds": [10202, 10212], "note": "繼承馬修當前屬性100%"},
        ],
        "17": [
            {"id": "sum_17_illusion", "name": "法師幻像", "inheritPct": 100, "inheritEquip": False, "armyTag": 7, "armyName": "法師", "dmgType": "magic", "skillIds": [10707], "note": "除生命外繼承埃格貝爾特當前屬性100%"},
        ],
        "119": [
            {"id": "sum_119_golem", "name": "魔能傀儡", "inheritPct": 100, "inheritEquip": False, "armyTag": 7, "armyName": "法師", "dmgType": "magic", "skillIds": [10701, 10705, 10703], "note": "繼承盧克蕾蒂婭召喚時屬性"},
        ],
        "59": [
            {"id": "sum_59_construct", "name": "構造體／終極構造體", "inheritPct": 100, "inheritEquip": False, "armyTag": 7, "armyName": "法師", "dmgType": "magic", "skillIds": [10701, 10705, 10703], "note": "繼承基扎洛夫召喚時屬性100%"},
        ],
        "99197": [
            {"id": "sum_99197_clone", "name": "分身", "inheritPct": 70, "inheritEquip": False, "armyTag": 7, "armyName": "法師", "dmgType": "magic", "inheritHeroSkills": True, "note": "除生命外全屬性降低30%（70%）"},
        ],
        "99217": [
            {"id": "sum_99217_shield", "name": "王國之盾", "inheritPct": 90, "inheritEquip": False, "armyTag": None, "armyName": "同本體", "dmgType": "phys", "inheritHeroSkills": True, "note": "繼承霍夫曼召喚時的兵種和對應屬性的90%"},
        ],
    }
    for sum_list in HERO_SUMMONS.values():
        for sm in sum_list:
            for sid in sm.get("skillIds", []):
                register_skill(sid)

    payload = {
        "meta": {
            "source": "LangrisserPc",
            "hero_count": len(heroes),
            "equip_count": len(equips),
            "skill_count": len(active_skills_map),
            "soldier_count": len(soldiers),
        },
        "heroes": sorted(heroes, key=lambda x: x["id"]),
        "equips": sorted(equips, key=lambda x: (-x["rank"], x["slot"], x["id"])),
        "skills": active_skills_map,
        "summons": HERO_SUMMONS,
        "soldiers": soldiers,
        "soldier_tech": soldier_tech,
        "soldier_dawn_max": soldier_dawn_max,
        "resonances": resonances,
        "covenants": covenants,
        "dawn_shared": dawn_shared,
        "restraint": restraint,
        "army_tags": army_tag_cn,
        "army_icons": army_icons,
        "factions": factions,
        "attack_moves": attack_moves,
    }
    try:
        import build_mechanics as bm
        ov_path = _resolve_resource("mechanics_overrides.json", out_dir)
        ov = json.loads(ov_path.read_text(encoding="utf-8")) if ov_path.exists() else {}
        payload["mechanics"] = bm.build_all_mechanics(payload, ov)
    except Exception as ex:
        print(f"      [warn] build_mechanics skipped: {ex}")
    eq_sol_path = _resolve_resource("equip_soldier_overrides.json", out_dir)
    if eq_sol_path.exists():
        es_ov = json.loads(eq_sol_path.read_text(encoding="utf-8"))
        payload.setdefault("mechanics", {})["equips"] = es_ov.get("equips", {})
        payload["mechanics"]["soldiers"] = es_ov.get("soldiers", {})

    # Annotate all mechanics effects with unpacked ConfigDataBuffInfo.SubType for universal mutual exclusivity
    SHARED_BUFF_SUBTYPES = {
        1100: "攻智強化",
        10001: "攻智指揮",
        1400: "技巧強化",
        10004: "技巧指揮",
        2844: "通用增傷",
        10832: "進擊增傷",
        11800: "超絕特效",
        2888: "通用暴率",
        11705: "冷血暴擊",
        9511731: "魔劍增傷",
        8812505: "聚元強化",
        12284: "形態強化",
    }
    payload["buff_subtype_names"] = {str(k): v for k, v in SHARED_BUFF_SUBTYPES.items()}

    BUFF_PROP_TO_STATS = {
        "PropertyModifyType_Hero2_ATMul": ("buffPct", "buffPctPhys", "atkPct"),
        "PropertyModifyType_Hero2_MagicMul": ("buffPct", "buffPctMag", "magPct"),
        "PropertyModifyType_Hero2_AllMul": ("buffPct", "buffPctPhys", "buffPctMag", "dexPct"),
        "PropertyModifyType_Hero2_DEXMul": ("dexPct",),
        "PropertyModifyType_Hero2_PsyDmgMul": ("dmgGen",),
        "PropertyModifyType_Hero2_MagicDmgMul": ("dmgGen",),
        "PropertyModifyType_Hero2_BFSkillDmgMul": ("dmgSkill", "dmgSkillAoe"),
        "PropertyModifyType_Hero2_SkillDmgMul": ("dmgSkill",),
        "PropertyModifyType_Hero2_CriticalRateAdd": ("critRate",),
        "PropertyModifyType_Hero2_CriticalDamageAdd": ("critDmg",),
    }
    SUBTYPE_NESTED_BTS = {40, 34, 73, 7, 52, 27, 125, 145, 23, 38, 8, 94}

    def collect_stat_buff_subtypes(bids, depth=0, visited=None, pack_st=None):
        """Returns (shared_list, innate_set):
        - shared_list: [(stat, val_pct, subtype, from_aura)] for buffs in SHARED_BUFF_SUBTYPES
        - innate_set: {(stat, val_pct)} for direct (non-shared) BuffType_PropertiesModify/CombatPropertiesModify
        """
        if visited is None:
            visited = set()
        if depth > 4:
            return [], set()
        shared = []
        innate = set()
        for bid in bids:
            if not bid or bid in visited:
                continue
            visited.add(bid)
            bobj = buffs_by_id.get(bid)
            if not bobj:
                continue
            bt = bobj.get("BuffType")
            if bt == 4 or bobj.get("IsDebuff"):  # Skip Immune & Debuffs
                continue
            st = bobj.get("SubType") or pack_st
            for i in range(1, 6):
                pid = bobj.get(f"Property{i}_ID")
                pval = bobj.get(f"Property{i}_Value") or 0
                if not pid or pval <= 0:
                    continue
                pname = pmt_enum.get(pid, "")
                if pname in BUFF_PROP_TO_STATS:
                    val_pct = round(pval / 100.0, 2)
                    if st in SHARED_BUFF_SUBTYPES:
                        for sname in BUFF_PROP_TO_STATS[pname]:
                            shared.append((sname, val_pct, st, depth > 0))
                    elif depth == 0 and bt in (1, 6):
                        for sname in BUFF_PROP_TO_STATS[pname]:
                            innate.add((sname, val_pct))
            if bt in SUBTYPE_NESTED_BTS:
                next_pack = st if (bt == 40 and st) else pack_st
                nested = []
                for fk in ("BuffTypeParam4", "BuffTypeParam5", "BuffTypeParam6"):
                    for nv in as_list(bobj.get(fk)):
                        if isinstance(nv, int) and nv in buffs_by_id:
                            nested.append(nv)
                if nested:
                    sub_s, sub_i = collect_stat_buff_subtypes(nested, depth + 1, visited, next_pack)
                    shared.extend(sub_s)
                    innate.update(sub_i)
        return shared, innate

    def annotate_entry_subtypes(entry, found_subtypes, innate_set):
        if not entry:
            return
        # Match passives (skip if an innate non-shared direct buff already provides this exact stat+val)
        for p in entry.get("passives", []):
            pstat = p.get("stat")
            pval = round(float(p.get("val", 0) or 0), 2)
            if (pstat, pval) in innate_set:
                continue
            st_hits = [st for (sn, vp, st, _fa) in found_subtypes if sn == pstat and st != 11800 and abs(vp - pval) < 0.5]
            if st_hits:
                p["buffSubType"] = st_hits[0]
        # Match conditions
        for c in entry.get("conditions", []):
            c_sts = set()
            is_fb = bool(c.get("fbGroup"))
            for e in c.get("effects", []):
                if is_fb:
                    e["buffSubType"] = 11800
                    c_sts.add(11800)
                    continue
                estat = e.get("stat")
                eval_ = round(float(e.get("val", 0) or 0), 2)
                st_hits = [st for (sn, vp, st, _fa) in found_subtypes if sn == estat and st != 11800 and abs(vp - eval_) < 0.5]
                if st_hits:
                    e["buffSubType"] = st_hits[0]
                    c_sts.add(st_hits[0])
            if c_sts:
                c["buffSubTypes"] = sorted(c_sts)
        # Match sliders (FB sliders -> 11800; command aura sliders -> 10001)
        for sl in entry.get("sliders", []):
            sl_sts = set()
            if sl.get("fbGroup"):
                for e in sl.get("effects", []):
                    e["buffSubType"] = 11800
                sl_sts.add(11800)
            else:
                sl_max = float(sl.get("max", 0) or 0)
                for e in sl.get("effects", []):
                    estat = e.get("stat")
                    eper = float(e.get("per", 0) or 0)
                    emax = round(eper * sl_max, 2)
                    st_hits = [st for (sn, vp, st, _fa) in found_subtypes if sn == estat and st in (10001, 10004) and (abs(vp - eper) < 0.5 or abs(vp - emax) < 0.5)]
                    if st_hits:
                        e["buffSubType"] = st_hits[0]
                        sl_sts.add(st_hits[0])
            if sl_sts:
                sl["buffSubTypes"] = sorted(sl_sts)
        # Also annotate nested passive_only if present
        if isinstance(entry.get("passive_only"), dict):
            annotate_entry_subtypes(entry["passive_only"], found_subtypes, innate_set)

    mech_data = payload.get("mechanics", {})
    equips_by_id = idx("ConfigDataEquipmentInfo")
    for sid_str, entry in mech_data.get("skills", {}).items():
        sk = skills_by_id.get(int(sid_str)) if sid_str.isdigit() else None
        if not sk:
            continue
        bids = as_list(sk.get("Buffs_ID")) + as_list(sk.get("PassiveBuffs_ID")) + as_list(sk.get("SelfBuffs_ID"))
        found_s, innate_s = collect_stat_buff_subtypes(bids)
        annotate_entry_subtypes(entry, found_s, innate_s)

    for eid_str, entry in mech_data.get("equips", {}).items():
        eq = equips_by_id.get(int(eid_str)) if eid_str.isdigit() else None
        if not eq:
            continue
        sids = as_list(eq.get("SkillIds"))
        if not sids:
            continue
        sk = skills_by_id.get(sids[-1])
        if not sk:
            continue
        bids = as_list(sk.get("Buffs_ID")) + as_list(sk.get("PassiveBuffs_ID")) + as_list(sk.get("SelfBuffs_ID"))
        found_s, innate_s = collect_stat_buff_subtypes(bids)
        annotate_entry_subtypes(entry, found_s, innate_s)

    for hkey, entry in mech_data.get("heroes", {}).items():
        tsid = hero_talent_skill_ids.get(hkey)
        sk = skills_by_id.get(tsid) if tsid else None
        if sk:
            bids = as_list(sk.get("Buffs_ID")) + as_list(sk.get("PassiveBuffs_ID")) + as_list(sk.get("SelfBuffs_ID"))
            found_s, innate_s = collect_stat_buff_subtypes(bids)
            annotate_entry_subtypes(entry, found_s, innate_s)
        if isinstance(entry.get("sp"), dict):
            sp_tsid = hero_talent_skill_ids.get(f"{hkey}_sp")
            sp_sk = skills_by_id.get(sp_tsid) if sp_tsid else None
            if sp_sk:
                sp_bids = as_list(sp_sk.get("Buffs_ID")) + as_list(sp_sk.get("PassiveBuffs_ID")) + as_list(sp_sk.get("SelfBuffs_ID"))
                sp_found, sp_innate = collect_stat_buff_subtypes(sp_bids)
                annotate_entry_subtypes(entry["sp"], sp_found, sp_innate)

    # 標示每項效果給英雄、士兵或兩者（士兵輸出計算用）
    bm.annotate_soldier_scope(
        payload, skills_by_id, buffs_by_id, pmt_enum,
        {eid: (as_list(eq.get("SkillIds")) or [None])[-1] for eid, eq in equips_by_id.items()},
        hero_talent_skill_ids,
        {sid: (as_list(s.get("Skills_ID")) or [None])[-1] for sid, s in soldiers_by_id.items()},
        heart_unlock_skill,
        {r.get("ID"): r.get("Effect2") for r in T.get("ConfigDataResonanceInfo", [])},
    )

    bm.move_to_restrain(payload, buffs_by_id)

    # 拆包欄位為準：修正對象、條件、常駐與否，補上文字解析漏收的效果
    import decode_fx
    fix_log = decode_fx.apply(
        payload, skills_by_id, buffs_by_id, pmt_enum, hero_talent_skill_ids,
        {eid: (as_list(eq.get("SkillIds")) or [None])[-1] for eid, eq in equips_by_id.items()},
        {sid: (as_list(s.get("Skills_ID")) or [None])[-1] for sid, s in soldiers_by_id.items()},
    )
    print("      拆包校正：" + "、".join(f"{k} {len(v)}" for k, v in fix_log.items()))
    (out_dir / "experiments" / "dmgcheck" / "decode_log.json").write_text(json.dumps(fix_log, ensure_ascii=False, indent=0), encoding="utf-8")

    # 完整部隊交戰的防禦、減傷、戰前降防，以及天賦各星級的數值
    import battle_fx
    battle_fx.annotate(
        payload, skills_by_id, buffs_by_id, pmt_enum, hero_talent_stars,
        {sid: (as_list(s.get("Skills_ID")) or [None])[-1] for sid, s in soldiers_by_id.items()},
        {eid: (as_list(eq.get("SkillIds")) or [None])[-1] for eid, eq in equips_by_id.items()},
        {r.get("ID"): r.get("Effect2") for r in T.get("ConfigDataResonanceInfo", [])},
        strip_tags, bm.parse_text_mechanics,
    )

    return payload


# 單檔輕便版不附 icons/，連同圖示外框一起隱藏，避免出現破圖。
LITE_CSS = """
/* 輕便版：無圖示 */
img[src^="icons/"], .ico-slot, .saved-tile-img, .sp-ico:has(> img), .sp-ico:empty { display: none !important; }
.lite-tag { font-size: 12px; font-weight: 600; padding: 2px 8px; margin-left: 8px; border: 1px solid var(--line); border-radius: 999px; color: var(--ink-3); vertical-align: middle; white-space: nowrap; }
"""


def build_standalone(html_src: str, js_text: str) -> str | None:
    """由主 HTML 產生單檔輕便版：內嵌資料、隱藏圖示並標註版本。"""
    tag = '<script src="langrisser_calc_data.js"></script>'
    if tag not in html_src:
        return None
    html = html_src.replace("</title>", "［輕便版・無圖示］</title>", 1)
    html = html.replace("</style>", LITE_CSS + "</style>", 1)
    html = html.replace("</h1>", ' <span class="lite-tag">輕便版・無圖示</span></h1>', 1)
    safe_js = js_text.replace("</script>", "<\\/script>")
    return html.replace(tag, f"<script>\n{safe_js}</script>", 1)


def run_extract(game_dir: str | Path | None = None, out_dir: str | Path | None = None) -> dict:
    game_dir_str = str(game_dir) if game_dir else DEFAULT_GAME_DIR
    out_path = Path(out_dir).resolve() if out_dir else _default_app_dir()
    out_path.mkdir(parents=True, exist_ok=True)
    payload = extract_game_data(game_dir_str, out_dir=out_path)

    json_path = out_path / "langrisser_calc_data.json"
    js_path = out_path / "langrisser_calc_data.js"

    print(f"[4/4] Writing {json_path.name} and {js_path.name} ...")
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    json_path.write_text(text, encoding="utf-8")
    js_text = f"window.LANGRISSER_CALC_DATA = {text};\n"
    js_path.write_text(js_text, encoding="utf-8")

    # Also rebuild single-file standalone HTML if base HTML exists
    base_html = out_path / "langrisser_damage_calc.html"
    if not base_html.exists():
        base_html = out_path / "index.html"
    standalone_html = out_path / "langrisser_damage_calc_standalone.html"
    if base_html.exists():
        standalone = build_standalone(base_html.read_text(encoding="utf-8"), js_text)
        if standalone:
            standalone_html.write_text(standalone, encoding="utf-8")
            print(f"      Updated {standalone_html.name} ({standalone_html.stat().st_size / 1024:.1f} KB)")
    # PVP 戰場速判也是內嵌資料的單檔，資料更新後要一起重建
    if (out_path / "pvp_template.html").exists() and base_html.exists():
        try:
            import build_pvp
            (out_path / "pvp.html").write_text(build_pvp.build(out_path), encoding="utf-8")
            print("      Updated pvp.html")
        except (ImportError, SystemExit, OSError) as err:
            print(f"      pvp.html 未更新：{err}")
    print(
        f"Done! Heroes: {payload['meta']['hero_count']}, "
        f"Equips: {payload['meta']['equip_count']}, "
        f"Skills: {payload['meta']['skill_count']}, "
        f"Size: {len(text.encode('utf-8')) / 1024:.1f} KB"
    )
    return payload


def main():
    game_dir = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_GAME_DIR
    out_dir = sys.argv[2] if len(sys.argv) > 2 else None
    run_extract(game_dir, out_dir)


if __name__ == "__main__":
    main()
