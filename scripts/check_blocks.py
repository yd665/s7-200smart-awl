#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check_blocks.py —— S7-200 SMART AWL 块结构检查器（第 1.5 关）

判据来源：主人 2026-12-04 原话「不能全部都做到 OB1 里面。要用我给你的示例程序
里面的结构。块结构在 OB1 里面调用」。真值见 references/block-structure.md。

它只查"块怎么分"，不查指令对错（那是 check_awl.py 的活）。两者都要过。

用法：
    python check_blocks.py <文件.awl>                # 我们的交付必须全 PASS
    python check_blocks.py --allow-flat <旧程序.awl>  # 审别人的老工程，降级为提示
    python check_blocks.py --strict-call <文件.awl>   # CALL 目标缺失也算 FAIL
    python check_blocks.py --self-test               # 正反成对自检
"""

import re
import sys
import os

BLOCK_RE = re.compile(
    r"^(?P<kind>ORGANIZATION_BLOCK|SUBROUTINE_BLOCK|INTERRUPT_BLOCK)\s+"
    r"(?P<sym>[^:\r\n]+):(?P<num>OB\d+|SBR\d+|INT\d+)\s*$",
    re.M)

# OB1 里允许出现的助记符：只有调度与"把条件传下去"的东西
OB1_ALLOWED = {
    "LD", "LDN", "LDI", "LDNI", "A", "AN", "AI", "ANI",
    "O", "ON", "OI", "ONI", "=", "=I", "S", "R", "SI", "RI",
    "CALL", "LPS", "LRD", "LPP", "ALD", "OLD", "EU", "NOT", "AENO",
    "END", "MEND", "STOP", "RET", "ENI", "DISI", "NOP",
}
# 出现这些说明"处理逻辑"写进了主程序
OB1_FORBIDDEN_HINT = {
    "MOVB": "传送", "MOVW": "传送", "MOVD": "传送", "MOVR": "传送",
    "TON": "定时器", "TOF": "定时器", "TONR": "定时器", "TONR": "定时器",
    "CTU": "计数器", "CTD": "计数器", "CTUD": "计数器",
    "PID": "PID 运算",
    "ITD": "类型转换", "DTI": "类型转换", "DTR": "类型转换",
    "ROUND": "类型转换", "TRUNC": "类型转换", "BTI": "类型转换", "ITB": "类型转换",
    "BCD": "类型转换", "IBCD": "类型转换", "BCDI": "类型转换",
    "MUL": "数学", "DIV": "数学", "SQRT": "数学", "LN": "数学", "EXP": "数学",
}

CMP_RE = re.compile(r"^(LD|A|O)?(B|W|D|R|I)?(>=|<=|<>|=|>|<)$")


def read_text(path):
    raw = open(path, "rb").read()
    for enc in ("gbk", "utf-8"):
        try:
            return raw.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return raw.decode("gbk", errors="replace"), "gbk?"


def split_blocks(text):
    """返回 [{'kind','sym','num','body','start'}]，按出现顺序。"""
    hits = list(BLOCK_RE.finditer(text))
    out = []
    for i, m in enumerate(hits):
        end = hits[i + 1].start() if i + 1 < len(hits) else len(text)
        out.append({
            "kind": m.group("kind"),
            "sym": m.group("sym").strip(),
            "num": m.group("num"),
            "body": text[m.end():end],
            "start": m.start(),
        })
    return out


def block_lines(body):
    """只留指令行（去空行、去注释、去 Network 行、去 VAR 段与块尾）。"""
    rows = []
    in_var = False
    for ln in body.splitlines():
        t = ln.strip()
        if not t:
            continue
        if t.startswith("//"):
            continue
        if t.startswith("Network"):
            continue
        if t in ("VAR_INPUT", "VAR_OUTPUT", "VAR_IN_OUT", "VAR"):
            in_var = True
            continue
        if t == "END_VAR":
            in_var = False
            continue
        if in_var:
            continue
        if t.startswith("TITLE=") or t.startswith("BEGIN"):
            continue
        if t.startswith("END_") and t.endswith("_BLOCK"):
            continue
        code = t.split("//")[0].strip()
        if not code:
            continue
        parts = code.split(None, 1)
        rows.append((parts[0], parts[1] if len(parts) > 1 else ""))
    return rows


def count_networks(body):
    # 注意：真实导出件里 `Network 1 // 此 POU 针对编辑和查看设置了密码保护.` 这种
    # 行尾带注释的形态很常见，只认 "Network N 行尾无内容" 会少算网络（实测换热站
    # 少算 4 个网络），所以这里不锚行尾。
    return len(re.findall(r"^\s*Network\s+\d+", body, re.M))


def analyze(text, allow_flat=False, strict_call=False):
    """返回 (problems, warnings, info)。problems 非空即 FAIL。"""
    problems, warns, info = [], [], []
    blocks = split_blocks(text)
    if not blocks:
        return ["未解析到任何块头（ORGANIZATION_BLOCK / SUBROUTINE_BLOCK / INTERRUPT_BLOCK）"], [], []

    ob = [b for b in blocks if b["kind"] == "ORGANIZATION_BLOCK"]
    sbr = [b for b in blocks if b["kind"] == "SUBROUTINE_BLOCK"]
    intr = [b for b in blocks if b["kind"] == "INTERRUPT_BLOCK"]
    fragment = not ob

    for b in blocks:
        info.append(f"{b['num']} {b['sym']}：{count_networks(b['body'])} 网络")
    total = sum(count_networks(b["body"]) for b in blocks)
    info.append(f"合计 {len(blocks)} 块 / {total} 网络")

    if fragment:
        warns.append("文件里没有 ORGANIZATION_BLOCK：这是片段导出，块结构判据跳过"
                     "（片段无法判断 OB1 是否纯净），请对完整文件复跑")

    sev = warns if allow_flat else problems

    # 1. OB1 纯净性
    for b in ob:
        nets = count_networks(b["body"])
        calls = 0
        for op, rest in block_lines(b["body"]):
            if op == "CALL":
                calls += 1
                continue
            if op in OB1_ALLOWED:
                continue
            if CMP_RE.match(op):
                sev.append(f"OB1 里有比较指令 `{op} {rest}`：比较就是判断逻辑，"
                           f"应搬进子程序")
                continue
            if op in ("+I", "-I", "*I", "/I", "+D", "-D", "*D", "/D",
                      "+R", "-R", "*R", "/R", "INCB", "INCW", "INCD",
                      "DECB", "DECW", "DECD", "SWAP", "BIR", "BIW"):
                sev.append(f"OB1 里有数学/转换指令 `{op} {rest}`：处理逻辑写进了主程序")
                continue
            hint = OB1_FORBIDDEN_HINT.get(op, "非调度指令")
            sev.append(f"OB1 里有 `{op} {rest}`（{hint}）：处理逻辑写进了主程序。"
                       f"OB1 只允许 LD/A/O/=/S/R/CALL 这类调度与位逻辑")
        if nets == 0 and calls == 0:
            warns.append("OB1 是空的：检查是不是把块头写错了（主程序关键字必须是 ORGANIZATION_BLOCK）")
        elif calls == 0 and nets > 0:
            warns.append(f"OB1 有 {nets} 个网络但一条 CALL 都没有：功能没有拆成子程序")

    # 2. CALL 目标存在性
    defined = {b["num"] for b in sbr}
    called = []
    for b in blocks:
        for op, rest in block_lines(b["body"]):
            if op != "CALL":
                continue
            m = re.match(r"(SBR\d+)", rest.strip())
            if m:
                called.append((b["num"], m.group(1)))
    missing = sorted({t for _, t in called if t not in defined})
    if missing and not fragment:
        msg = (f"CALL 指向未定义的子程序：{', '.join(missing)}。"
               f"MicroWIN 编译会报错；若本文件是片段导出，请对完整工程核对")
        (problems if strict_call else warns).append(msg)

    # 3. PID 必须在中断里
    pid_blocks = []
    for b in blocks:
        ops = [op for op, _ in block_lines(b["body"])]
        if "PID" in ops:
            pid_blocks.append(b)
    if pid_blocks:
        pid_in_int = [b for b in pid_blocks if b["kind"] == "INTERRUPT_BLOCK"]
        pid_elsewhere = [b for b in pid_blocks if b["kind"] != "INTERRUPT_BLOCK"]
        if not intr and not fragment:
            sev.append("程序里有 PID 但一个中断块都没有：PID 必须放在定时中断里执行，"
                       "否则采样周期由扫描周期决定，Ts 全错")
        for b in pid_elsewhere:
            sev.append(f"PID 出现在 {b['num']} {b['sym']}（非中断块）：PID 应移到 "
                       f"INTERRUPT_BLOCK 里，由定时中断驱动")
        # 4. 定时中断配置配套
        if pid_in_int and not fragment:
            whole = text
            has_period = re.search(r"MOVB\s+[^,\r\n]+,\s*SMB3[45]", whole) is not None
            has_atch = re.search(r"^\s*ATCH\s+INT\d+", whole, re.M) is not None
            has_eni = re.search(r"^\s*ENI\s*$", whole, re.M) is not None
            if not has_period:
                sev.append("PID 在中断里，但找不到 `MOVB 周期, SMB34` 或 `SMB35`："
                           "定时中断没设周期，中断不会按预期节拍触发")
            if not has_atch:
                sev.append("PID 在中断里，但找不到 `ATCH INTn, 事件号`：中断没挂上，"
                           "中断例程永远不会执行（事件号 10=SMB34 / 11=SMB35）")
            if not has_eni:
                warns.append("文件里没有 ENI：全局中断没开，ATCH 挂了也不执行")
        # 5. 中断里不用累加器
        for b in pid_in_int:
            for op, rest in block_lines(b["body"]):
                if re.search(r"\bAC[0-3]\b", rest):
                    warns.append(f"{b['num']} 里用了累加器（`{op} {rest}`）：中断与主程序"
                                 f"共用 AC，会踩掉主程序的中间结果，改用专用 V 暂存区")
                    break

    # 6. 多路模拟量是否重复展开（每路抄一遍 = 该抽通用子程序）
    #    判据：同一块里 `-I 5530` / `-I 6400` 出现 2 次以上。正常写法只出现一次
    #    （在通用转换子程序内部），通道差异靠 CALL 传参。
    conv_pat = re.compile(r"^\s*-I\s+\+?(?:5530|6400)\s*,", re.M)
    for b in blocks:
        if b["kind"] == "INTERRUPT_BLOCK":
            continue
        hits = conv_pat.findall(b["body"])
        if len(hits) >= 2:
            warns.append(
                f"{b['num']} {b['sym']} 里量程转换展开 {len(hits)} 处（`-I 5530` 出现 "
                f"{len(hits)} 次）：典型是每个 AI 通道各抄一遍。应抽成一个通用转换"
                f"子程序，CALL 传 通道/量程上限/量程下限/缩放系数（见 "
                f"references/block-structure.md「多路模拟量必须共用转换子程序」）")

    # 7. HMI 命令位是否分散在各块（分散 = 保持型按钮会停不下来）
    hmi_hit = {}
    for b in blocks:
        for m in re.finditer(r"\bM0\.[0-7]\b", b["body"]):
            hmi_hit.setdefault(m.group(0), set()).add(b["num"])
    spread = {k: v for k, v in sorted(hmi_hit.items()) if len(v) >= 2}
    if spread:
        desc = "，".join(f"{k} 见于 {'/'.join(sorted(v))}" for k, v in spread.items())
        warns.append(
            f"HMI 命令位跨块直接使用（{desc}）：命令位被多个块直接读时，触摸屏若用"
            f"保持型按钮会出现「停不下来 / 急停解除自动重启」。应集中到一个 HMI 接口块，"
            f"取上升沿转单周期脉冲后再给逻辑块（见 references/block-structure.md 第七节）")

    # 8. IO 映射层：映射块之外不应直接寻址 I/Q/AI/AQ
    io_off = []
    for b in blocks:
        if "映射" in b["sym"]:
            continue
        body = "\n".join(l.split("//")[0] for l in b["body"].split("\n"))
        hits = re.findall(r"(?<![A-Za-z0-9_.])(?:AIW\d+|AQW\d+|[IQ]\d+\.\d)(?![\d.])", body)
        if hits:
            io_off.append((b["num"], b["sym"], len(hits)))
    if io_off:
        desc = "，".join("%s %s %d 处" % (n, s, c) for n, s, c in io_off[:6])
        more = "" if len(io_off) <= 6 else "等 %d 个块" % len(io_off)
        warns.append(
            "映射块之外直接寻址 I/Q/AI/AQ（%s%s）：缺 IO 映射层，逻辑块直连现场。"
            "应加「输入映射」（I/AIW -> M30.x/VW）+「输出映射」（M31.x/VW -> Q/AQW），"
            "OB1 首个 CALL 映射输入、末个 CALL 映射输出（见 references/block-structure.md 第七节）"
            % (desc, more))

    return problems, warns, info


def report(path, allow_flat=False, strict_call=False):
    text, enc = read_text(path)
    problems, warns, info = analyze(text, allow_flat, strict_call)
    print(f"=== {path} ===")
    print(f"编码: {enc}")
    for s in info:
        print(f"  {s}")
    for w in warns:
        print(f"  [提示] {w}")
    for p in problems:
        print(f"  [FAIL] {p}")
    ok = not problems
    print(f"结论: {'PASS' if ok else 'FAIL'}（FAIL {len(problems)} 条 / 提示 {len(warns)} 条）")
    return ok


# ---------------------------------------------------------------- 自检
_GOOD_OB1 = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=主程序
BEGIN
Network 1 
LD     SM0.0
CALL   SBR0
Network 2 
LD     SM0.0
CALL   SBR1
END_ORGANIZATION_BLOCK
"""

_GOOD_SBR0 = """SUBROUTINE_BLOCK 初始化:SBR0
TITLE=初始化
BEGIN
Network 1 
LD     SM0.1
MOVB   100, SMB34
ATCH   INT0, 10
ENI
END_SUBROUTINE_BLOCK
"""

_GOOD_PID_SBR = """SUBROUTINE_BLOCK 回路表:SBR1
TITLE=回路表默认值
BEGIN
Network 1 
LD     SM0.1
MOVR   1.5, VD212
END_SUBROUTINE_BLOCK
"""

_GOOD_INT = """INTERRUPT_BLOCK PID_EXE:INT0
TITLE=定时中断
BEGIN
Network 1 
LD     M11.0
PID    VB200, 0
END_INTERRUPT_BLOCK
"""

_FLAT_OB1 = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=全部塞主程序
BEGIN
Network 1 
LD     SM0.1
MOVW   1600, VW136
Network 2 
LDW>   VW124, 1000
=      M10.0
END_ORGANIZATION_BLOCK
"""

_PID_IN_SBR = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=主程序
BEGIN
Network 1 
LD     SM0.0
CALL   SBR1
END_ORGANIZATION_BLOCK
SUBROUTINE_BLOCK 回路:SBR1
TITLE=PID 写在子程序里
BEGIN
Network 1 
LD     SM0.5
EU
PID    VB200, 0
END_SUBROUTINE_BLOCK
"""

_NO_PERIOD = _GOOD_OB1 + """SUBROUTINE_BLOCK 初始化:SBR0
TITLE=没有设中断周期
BEGIN
Network 1 
LD     SM0.1
ATCH   INT0, 10
ENI
END_SUBROUTINE_BLOCK
""" + _GOOD_PID_SBR + _GOOD_INT

_NO_ATCH = _GOOD_OB1 + """SUBROUTINE_BLOCK 初始化:SBR0
TITLE=设了周期没挂中断
BEGIN
Network 1 
LD     SM0.1
MOVB   100, SMB34
ENI
END_SUBROUTINE_BLOCK
""" + _GOOD_PID_SBR + _GOOD_INT

_INT_AC = _GOOD_OB1 + _GOOD_SBR0 + _GOOD_PID_SBR + """INTERRUPT_BLOCK PID_EXE:INT0
TITLE=中断里用累加器
BEGIN
Network 1 
LD     SM0.0
ITD    VW124, AC0
PID    VB200, 0
END_INTERRUPT_BLOCK
"""

_PID_OUT_OF_INT = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=主程序
BEGIN
Network 1 
LD     SM0.0
CALL   SBR0
Network 2 
LD     SM0.0
CALL   SBR1
END_ORGANIZATION_BLOCK
SUBROUTINE_BLOCK 初始化:SBR0
TITLE=
BEGIN
Network 1 
LD     SM0.1
MOVB   100, SMB34
ATCH   INT0, 10
ENI
END_SUBROUTINE_BLOCK
SUBROUTINE_BLOCK 回路:SBR1
TITLE=PID 留在子程序里，中断是空的
BEGIN
Network 1 
LD     SM0.5
EU
PID    VB200, 0
END_SUBROUTINE_BLOCK
INTERRUPT_BLOCK PID_EXE:INT0
TITLE=
BEGIN
Network 1 
LD     SM0.0
NOP    1
END_INTERRUPT_BLOCK
"""

_MISSING_CALL = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=调了不存在的块
BEGIN
Network 1 
LD     SM0.0
CALL   SBR9
END_ORGANIZATION_BLOCK
SUBROUTINE_BLOCK 初始化:SBR0
TITLE=
BEGIN
Network 1 
LD     SM0.0
=      M0.0
END_SUBROUTINE_BLOCK
"""

_FLAT_CMP = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=OB1 里做比较
BEGIN
Network 1 
LDW>   VW124, 1000
=      M10.0
END_ORGANIZATION_BLOCK
"""

_GOOD_NO_PID = _GOOD_OB1 + """SUBROUTINE_BLOCK 初始化:SBR0
TITLE=纯开关量程序，没有 PID
BEGIN
Network 1 
LD     SM0.0
=      Q0.0
END_SUBROUTINE_BLOCK
"""


_SRC_SBR7 = """SUBROUTINE_BLOCK AI转换:SBR7
TITLE=
VAR_INPUT
AI_In:INT;
AI_High:REAL;
AI_Low:REAL;
AI_Scale:REAL;
END_VAR
VAR_OUTPUT
AI_Out:INT;
END_VAR
BEGIN
Network 1 
LDW>=  LW0, 5530
MOVW   LW0, AC0
-I     5530, AC0
ITD    AC0, AC0
DTR    AC0, AC0
/R     22118.0, AC0
DTI    AC0, LW14
END_SUBROUTINE_BLOCK
"""

_SRC_DUP = """SUBROUTINE_BLOCK 采集:SBR1
TITLE=
BEGIN
Network 1 
LD     SM0.0
ITD    AIW16, AC0
-I     5530, AC0
DTR    AC0, AC0
/R     22118.0, AC0
MOVR   AC0, VD100
Network 2 
LD     SM0.0
ITD    AIW18, AC0
-I     5530, AC0
DTR    AC0, AC0
/R     22118.0, AC0
MOVR   AC0, VD104
END_SUBROUTINE_BLOCK
"""

_SRC_CALL = """SUBROUTINE_BLOCK 采集:SBR1
TITLE=
BEGIN
Network 1 
LD     SM0.0
CALL   SBR7, AIW16, 50.0, 0.0, 100.0, VW100
Network 2 
LD     SM0.0
CALL   SBR7, AIW18, 450.0, 0.0, 1.0, VW102
END_SUBROUTINE_BLOCK
"""


_SRC_HMI_BAD = """SUBROUTINE_BLOCK 泵控:SBR3
TITLE=
BEGIN
Network 1 
LD     M0.0
O      M10.0
AN     M0.1
=      M10.0
END_SUBROUTINE_BLOCK
"""

_SRC_HMI_GOOD = """SUBROUTINE_BLOCK HMI接口:SBR8
TITLE=
BEGIN
Network 1 
LD     M0.0
EU
=      M11.5
END_SUBROUTINE_BLOCK
"""


_MAP_OK = _GOOD_OB1 + _GOOD_SBR0 + """SUBROUTINE_BLOCK 输入映射:SBR9
TITLE=输入映射
BEGIN
Network 1 
LD     I0.0
=      M30.0
Network 2 
LD     SM0.0
MOVW   AIW16, VW168
END_SUBROUTINE_BLOCK
SUBROUTINE_BLOCK 输出映射:SBR10
TITLE=输出映射
BEGIN
Network 1 
LD     M31.0
=      Q0.0
Network 2 
LD     SM0.0
MOVW   VW182, AQW16
END_SUBROUTINE_BLOCK
"""

_MAP_BAD = _GOOD_OB1 + _GOOD_SBR0 + """SUBROUTINE_BLOCK 逻辑:SBR3
TITLE=逻辑块直连现场
BEGIN
Network 1 
LD     I0.0
=      Q0.0
Network 2 
LD     SM0.0
MOVW   AIW16, VW168
END_SUBROUTINE_BLOCK
"""

def self_test():
    cases = []
    ok = True

    def add(name, text, expect_pass, **kw):
        p, w, _ = analyze(text, **kw)
        got = not p
        cases.append((name, expect_pass, got, p))

    def add_has(name, text, needle, should_have=True, **kw):
        """断言提示里是否出现某类判据（用于只提示不判错的规则）。"""
        p, w, _ = analyze(text, **kw)
        got = any(needle in x for x in w) == should_have
        cases.append((name, True, got, w))

    add("合规分块（OB1 只 CALL + PID 在 INT）", _GOOD_OB1 + _GOOD_SBR0 + _GOOD_PID_SBR + _GOOD_INT, True)
    add("纯开关量、无 PID 也要能过", _GOOD_NO_PID, True)
    add("OB1 里写 MOVW 判失败", _FLAT_OB1, False)
    add("OB1 里写 MOVW 加 --allow-flat 放行", _FLAT_OB1, True, allow_flat=True)
    add("OB1 里写比较指令判失败", _FLAT_CMP, False)
    add("PID 写在子程序里判失败", _PID_IN_SBR, False)
    add("有中断块但 PID 仍留在子程序里判失败", _PID_OUT_OF_INT, False)
    add("INT 有 PID 但缺 MOVB SMB34 判失败", _NO_PERIOD, False)
    add("INT 有 PID 但缺 ATCH 判失败", _NO_ATCH, False)
    add("INT 里用累加器：提示不判错", _INT_AC, True)
    add("CALL 目标缺失：默认只提示", _MISSING_CALL, True)
    add("CALL 目标缺失加 --strict-call 判失败", _MISSING_CALL, False, strict_call=True)
    add("片段文件（只有 INT）不误杀", _GOOD_INT, True)
    add_has("两路 AI 各自展开量程转换：提示抽子程序",
            _GOOD_OB1 + _GOOD_SBR0 + _SRC_DUP, "量程转换展开", True)
    add_has("一处展开 + 多次 CALL：不提示量程重复",
            _GOOD_OB1 + _GOOD_SBR0 + _SRC_SBR7 + _SRC_CALL, "量程转换展开", False)
    add_has("HMI 命令位跨两个块：提示集中脉冲化",
            _GOOD_OB1 + _GOOD_SBR0 + _SRC_HMI_BAD + _SRC_HMI_GOOD, "HMI 命令位跨块", True)
    add_has("HMI 命令位只在一个块：不提示",
            _GOOD_OB1 + _GOOD_SBR0 + _SRC_HMI_BAD, "HMI 命令位跨块", False)
    add_has("映射块之外直连 I/Q：提示补映射层", _MAP_BAD, "映射块之外", True)
    add_has("IO 全部收在映射块：不提示", _MAP_OK, "映射块之外", False)

    for name, expect, got, probs in cases:
        mark = "PASS" if got == expect else "FAIL"
        if got != expect:
            ok = False
        tail = "" if got == expect else f"  <- 期望 {expect} 实得 {got}；{probs[:1]}"
        print(f"[{mark}] {name}{tail}")
    print(f"自检：{len(cases)} 条，{'全过' if ok else '有失败'}")
    return ok


def main(argv):
    args = [a for a in argv[1:] if not a.startswith("--")]
    flags = [a for a in argv[1:] if a.startswith("--")]
    if "--self-test" in flags:
        return 0 if self_test() else 1
    if not args:
        print(__doc__)
        return 2
    ok = True
    for p in args:
        if not os.path.exists(p):
            print(f"[FAIL] 文件不存在：{p}")
            ok = False
            continue
        ok &= report(p, "--allow-flat" in flags, "--strict-call" in flags)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
