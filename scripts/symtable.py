#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""symtable.py — S7-200 SMART 符号表：从程序反推骨架 + 合法性校验。

为什么要它：Micro/WIN SMART **没有符号表导入/导出**（帮助库「导入」「导出」
都只支持 POU 与 DB，全库无「导入符号表」条目），所以符号表只能人工录。
人工录就会漏、会写错名，所以把「不漏」和「合法」做成机器判据。

用法：
    python symtable.py --gen 程序.awl [--points 点表.csv] -o 符号表.csv
    python symtable.py --check 符号表.csv [--awl 程序.awl]
    python symtable.py --self-test

判据出处（软件帮助原文）：
    - 符号名 ≤ 23 个单字节字符；中文一个字 2 字节 → 中文名 ≤ 11 字
    - 只允许 字母 / 数字 / 下划线 / ASCII 128~255 扩展字符
    - 不能数字开头，不能用关键字；全局符号不得重名
    - 注释栏 ≤ 79 字符
"""

import argparse
import csv
import io
import os
import re
import sys

ANSI = "gbk"

COLUMNS = ["符号表", "符号名", "地址", "数据类型", "注释"]
COLUMNS_SHORT = ["符号名", "地址", "注释"]

# 长的放前面，避免 "VD200" 被 V 抢走
_OPERAND = re.compile(
    r"\b(AIW|AQW|SM|VW|VD|VB|MW|MD|MB|AI|AQ|HC|AC|V|M|I|Q|T|C|S|L)"
    r"(\d+)(?:\.(\d+))?\b")

_SKIP_LINE = re.compile(
    r"^(ORGANIZATION_BLOCK|SUBROUTINE_BLOCK|INTERRUPT_BLOCK|TITLE|BEGIN|END_|Network)",
    re.I)

_ADDR_OK = re.compile(
    r"^(AIW|AQW|AI|AQ|IB|QB|VB|VW|VD|MB|MW|MD|I|Q|M|V|T|C|S|SM|HC)\d+(\.\d+)?$")

# 不做符号的区：SM 是系统符号表，AC 是累加器，L 是局部变量
_NO_SYMBOL = ("SM", "AC", "L")

_IO_PREFIX = ("I", "Q", "IB", "QB", "AI", "AQ", "AIW", "AQW")


def _type_of(pre, bit):
    if pre in ("I", "Q", "M", "S"):
        return "BOOL" if bit else "INT"
    if pre in ("T",):
        return "TIMER"
    if pre in ("C",):
        return "COUNTER"
    if pre in ("AIW", "AQW", "AI", "AQ", "VW", "MW", "IB", "QB"):
        return "INT"
    if pre in ("VD", "MD"):
        return "DINT"
    if pre in ("VB", "MB"):
        return "BYTE"
    if pre == "HC":
        return "DINT"
    return ""


def _group_of(pre):
    return "I/O 符号" if pre in _IO_PREFIX else "变量表"


def scan_awl(text):
    """返回 (地址 -> (表, 类型, 出现次数), 跳过统计)。"""
    found, stripped, skipped = {}, 0, 0
    for raw in text.split("\n"):
        line = raw.split("//")[0] if "//" in raw else raw
        s = line.strip()
        if not s:
            continue
        if _SKIP_LINE.match(s):
            skipped += 1
            continue
        stripped += 1
        for m in _OPERAND.finditer(s):
            pre, num, bit = m.group(1), m.group(2), m.group(3)
            if pre in _NO_SYMBOL:
                continue
            addr = "%s%s%s" % (pre, num, "." + bit if bit else "")
            g, t = _group_of(pre), _type_of(pre, bool(bit))
            if addr in found:
                g0, t0, n = found[addr]
                found[addr] = (g0, t0, n + 1)
            else:
                found[addr] = (g, t, 1)
    return found, stripped, skipped


def read_awl(path):
    body = open(path, "rb").read()
    for enc in (ANSI, "utf-8-sig", "utf-8"):
        try:
            return body.decode(enc)
        except UnicodeDecodeError:
            continue
    return body.decode(ANSI, "replace")


def load_points(path):
    """点表 CSV（地址,类型,符号名,说明,是否必接）→ 地址 -> 说明。"""
    if not path:
        return {}
    out = {}
    for enc in (ANSI, "utf-8-sig", "utf-8"):
        try:
            f = io.open(path, encoding=enc, newline="")
            rows = list(csv.reader(f))
            f.close()
            break
        except UnicodeDecodeError:
            continue
    else:
        raise SystemExit("读不了点表：%s" % path)
    if not rows:
        return out
    head = [c.strip() for c in rows[0]]
    ia = head.index("地址") if "地址" in head else 0
    idesc = head.index("说明") if "说明" in head else (3 if len(head) > 3 else None)
    for r in rows[1:]:
        if len(r) <= ia or not r[ia].strip():
            continue
        desc = r[idesc].strip() if idesc is not None and len(r) > idesc else ""
        out[r[ia].strip().upper()] = desc
    return out


def load_table(path):
    last = None
    for enc in (ANSI, "utf-8-sig", "utf-8"):
        try:
            f = io.open(path, encoding=enc, newline="")
            rows = list(csv.reader(f))
            f.close()
            break
        except UnicodeDecodeError as e:
            last = e
            continue
    else:
        raise SystemExit("读不了符号表：%s（%s）" % (path, last))
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        return [], COLUMNS
    head = [c.strip() for c in rows[0]]
    if head[:3] == COLUMNS_SHORT:
        cols = COLUMNS_SHORT
    elif head[:5] == COLUMNS:
        cols = COLUMNS
    else:
        raise SystemExit("表头不认识：%s\n应为 %s 或 %s" % (head, COLUMNS, COLUMNS_SHORT))
    out = []
    for r in rows[1:]:
        r = (r + [""] * len(cols))[:len(cols)]
        out.append(dict(zip(cols, [c.strip() for c in r])))
    return out, cols


def _nbytes(name):
    try:
        return len(name.encode(ANSI))
    except UnicodeEncodeError:
        return len(name.encode("utf-8"))


def check_rows(rows, awl_addrs=None):
    """返回 (fails, warns, info)。fails 空即通过。"""
    fails, warns = [], []
    names, addrs = {}, {}
    for i, r in enumerate(rows, start=2):
        name = r.get("符号名", "")
        addr = r.get("地址", "")
        desc = r.get("注释", "")
        if not name:
            fails.append("第 %d 行 符号名为空（%s）——骨架没补名等于没交付" % (i, addr or "?"))
        else:
            nb = _nbytes(name)
            if nb > 23:
                fails.append("第 %d 行 符号名超长：%s = %d 字节（上限 23）" % (i, name, nb))
            if name[:1].isdigit():
                fails.append("第 %d 行 符号名以数字开头：%s" % (i, name))
            # 规则是按**字节**定的：字母数字下划线 + ASCII 128~255（GBK 中文占 2 字节，
            # 每个字节都落在 128~255）。对 str 用 [\x80-\xff] 判会把中文全部误杀，
            # 必须 encode 之后逐字节判。
            try:
                raw = name.encode(ANSI)
            except UnicodeEncodeError:
                raw = b""
                fails.append("第 %d 行 符号名含 GBK 编不出的字符：%s" % (i, name))
            bad = [b for b in raw
                   if not (0x30 <= b <= 0x39 or 0x41 <= b <= 0x5A
                           or 0x61 <= b <= 0x7A or b == 0x5F or b >= 0x80)]
            if bad:
                shown = "".join(bytes([b]).decode(ANSI, "replace") for b in bad)
                fails.append("第 %d 行 符号名含非法字符 [%s]：%s" % (i, shown, name))
            key = name.lower()
            if key in names:
                fails.append("第 %d 行 符号名重复：%s（已在第 %d 行）" % (i, name, names[key]))
            else:
                names[key] = i
        if not addr:
            fails.append("第 %d 行 地址为空（%s）" % (i, name or "?"))
        else:
            if not _ADDR_OK.match(addr.upper()):
                fails.append("第 %d 行 地址格式不认识：%s" % (i, addr))
            up = addr.upper()
            if up in addrs:
                fails.append("第 %d 行 地址重复：%s（已在第 %d 行）" % (i, addr, addrs[up]))
            else:
                addrs[up] = i
            m = re.match(r"^(AIW|AQW)(\d+)$", up)
            if m and int(m.group(2)) % 2:
                warns.append("第 %d 行 %s 是奇数字节偏移，模拟量只能偶地址" % (i, addr))
        if len(desc) > 79:
            warns.append("第 %d 行 注释超 79 字符（%d）：%s" % (i, len(desc), name))
        t = r.get("数据类型", "")
        if t and t.upper() not in ("BOOL", "INT", "DINT", "REAL", "BYTE", "WORD",
                                   "DWORD", "TIMER", "COUNTER", "STRING"):
            warns.append("第 %d 行 数据类型不常见：%s" % (i, t))

    info = []
    if awl_addrs is not None:
        missing = sorted(set(awl_addrs) - set(addrs))
        for a in missing:
            fails.append("程序用了 %s，符号表里没有——现场找不到这个点叫什么" % a)
        extra = sorted(set(addrs) - set(awl_addrs))
        if extra:
            info.append("表里有、程序未用 %d 个（备用点或 HMI 中间量，需能逐条解释）：%s"
                        % (len(extra), " ".join(extra)))
        info.append("覆盖率 %d/%d" % (len(set(awl_addrs) & set(addrs)), len(awl_addrs)))
    return fails, warns, info


def cmd_check(args):
    rows, _ = load_table(args.check)
    awl = None
    if args.awl:
        found, _, _ = scan_awl(read_awl(args.awl))
        awl = sorted(found)
    fails, warns, info = check_rows(rows, awl)
    for m in fails:
        print("[FAIL] " + m)
    for m in warns:
        print("[WARN] " + m)
    for m in info:
        print("[INFO] " + m)
    print("结论：%d 条符号，FAIL %d，WARN %d" % (len(rows), len(fails), len(warns)))
    return 0 if not fails else 1


def cmd_gen(args):
    found, stripped, skipped = scan_awl(read_awl(args.gen))
    points = load_points(args.points)
    cnt = {"I/O 符号": 0, "变量表": 0}
    with io.open(args.out, "w", encoding=ANSI, newline="") as f:
        w = csv.writer(f, lineterminator="\r\n")
        w.writerow(COLUMNS)
        for addr in sorted(found, key=_sort_key):
            g, t, _ = found[addr]
            cnt[g] += 1
            desc = points.get(addr.upper(), "")
            w.writerow([g, "", addr, t, desc])
    print("从 %s 抽出 %d 个地址（解析 %d 行有效代码，跳过 %d 行块头/网络）"
          % (os.path.basename(args.gen), len(found), stripped, skipped))
    print("  I/O 符号 %d 条，变量表 %d 条" % (cnt["I/O 符号"], cnt["变量表"]))
    print("  点表命中注释 %d 条" % sum(1 for a in found if points.get(a.upper())))
    print("→ %s（符号名留空，补名后再跑 --check）" % args.out)
    return 0


def _sort_key(addr):
    m = re.match(r"^([A-Z]+)(\d+)(?:\.(\d+))?$", addr)
    order = {"I": 1, "Q": 2, "AIW": 3, "AQW": 4, "AI": 5, "AQ": 6,
             "M": 7, "MB": 8, "MW": 9, "MD": 10, "VB": 11, "VW": 12, "VD": 13,
             "T": 14, "C": 15, "S": 16, "HC": 17}
    return (order.get(m.group(1), 99), int(m.group(2)), int(m.group(3) or 0))


# ---------------------------------------------------------------- self-test

_GEN_AWL = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=自测用
BEGIN
Network 1 
//  注释里的 VW999 不算
LD     I0.0
=      Q0.0
Network 2 
LDW>=  AIW16, 5530
CALL   SBR0
END_ORGANIZATION_BLOCK
SUBROUTINE_BLOCK 子:SBR0
TITLE=子程序
BEGIN
Network 1 
LD     SM0.0
MOVW   100, VW100
PID    VB200, 0
END_SUBROUTINE_BLOCK
"""


def _rows(*triples):
    out = []
    for name, addr, desc in triples:
        out.append({"符号表": "变量表", "符号名": name, "地址": addr,
                    "数据类型": "INT", "注释": desc})
    return out


def cmd_self_test(args):
    ok = True
    results = []

    def case(name, rows, want_ok, awl=None):
        nonlocal ok
        fails, warns, _ = check_rows(rows, awl)
        got = not fails
        passed = got == want_ok
        ok &= passed
        why = "通过" if got else fails[0][:60]
        results.append((passed, name, why))

    case("合法表", _rows(("Motor_Run", "Q0.0", "运行")), True)
    case("符号名 23 字节边界", _rows(("A" * 23, "M0.0", "")), True)
    case("符号名 24 字节超长", _rows(("A" * 24, "M0.0", "")), False)
    # 中文边界：11 字 = 22 字节放行，12 字 = 24 字节超限。
    # 这里断言字节数，防止以后改字符串把用例改到别的边界还叫这个名字。
    cn11, cn12 = "泵一号运行反馈信号指示", "泵一号运行反馈信号指示灯"
    assert _nbytes(cn11) == 22 and _nbytes(cn12) == 24, "中文边界用例的字节数不对"
    case("中文 11 字 22 字节", _rows((cn11, "M0.1", "")), True)
    case("中文 12 字 24 字节", _rows((cn12, "M0.1", "")), False)
    case("符号名含空格", _rows(("Motor Run", "Q0.0", "")), False)
    case("符号名含连字符", _rows(("Motor-Run", "Q0.0", "")), False)
    case("符号名数字开头", _rows(("1Motor", "Q0.0", "")), False)
    case("符号名重复", _rows(("Motor", "Q0.0", ""), ("MOTOR", "Q0.1", "")), False)
    case("地址重复", _rows(("A1", "Q0.0", ""), ("A2", "Q0.0", "")), False)
    case("符号名为空", _rows(("", "Q0.0", "")), False)
    case("地址格式错", _rows(("A1", "X0.0", "")), False)

    found, _, _ = scan_awl(_GEN_AWL)
    addrs = sorted(found)
    expect = {"I0.0", "Q0.0", "AIW16", "VW100", "VB200"}
    gen_ok = set(addrs) == expect
    ok &= gen_ok
    results.append((gen_ok, "扫描器抽出地址集合",
                    "缺失 %s 多余 %s" % (sorted(expect - set(addrs)), sorted(set(addrs) - expect))))

    comment_ok = "VW999" not in addrs
    ok &= comment_ok
    results.append((comment_ok, "注释里的地址不算", "VW999 被误抓"))

    covered = _rows(("A1", "I0.0", ""), ("A2", "Q0.0", ""), ("A3", "AIW16", ""),
                    ("A4", "VW100", ""), ("A5", "VB200", ""))
    case("程序地址全覆盖", covered, True, awl=addrs)
    case("程序有地址表里没有", covered[:-1], False, awl=addrs)
    case("表里多一个地址只提示", covered + _rows(("A9", "VW999", "")), True, awl=addrs)

    for passed, name, why in results:
        print("[%s] %s：%s" % ("PASS" if passed else "FAIL", name, why))
    print("自测 %d 条，%s" % (len(results), "全过" if ok else "有 FAIL"))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser(description="S7-200 SMART 符号表生成与校验")
    ap.add_argument("--gen", metavar="AWL", help="从 .awl 反推符号表骨架")
    ap.add_argument("--points", metavar="CSV", help="点表，用它的说明填注释")
    ap.add_argument("-o", "--out", default="符号表.csv", help="骨架输出路径")
    ap.add_argument("--check", metavar="CSV", help="校验符号表 CSV")
    ap.add_argument("--awl", metavar="AWL", help="配合 --check 做地址覆盖率对账")
    ap.add_argument("--self-test", action="store_true", help="跑正反成对用例")
    args = ap.parse_args()
    if args.self_test:
        return cmd_self_test(args)
    if args.check:
        return cmd_check(args)
    if args.gen:
        return cmd_gen(args)
    ap.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
