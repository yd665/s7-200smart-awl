#!/usr/bin/env python3
"""S7-200 SMART AWL/STL 静态检查器。

规则来源：2026-12-01 用户真实导出（换热站单机组 24 块 / 138 网络、
恒压供水）逐条比对 + 2026-12-03 三轮审计补漏。

检查内容：
  1. 助记符白名单——拼错的助记符（CU、NETR、LDNW= 等）不报编译错，
     只会让整网变无效程序段，这里离线挡掉
  2. 操作数个数（arity）——助记符对但参数个数错，同样报错
  3. 地址范围——M 区超 MB31 始终查；I/Q 按 --cpu 型号查本体点数
  4. 一个 Network 只能一条独立逻辑行（rung）
  5. FOR/NEXT 必须分网络
  6. 缺少 LD 起始（独立指令段例外）
  7. 块头/块尾配对、PROGRAM_BLOCK 误用、块内 Network 号重复、
     块头到 BEGIN 之间只允许 TITLE= 与 // 注释
  8. 解析到 0 个 Network 直接判 FAIL（检查没生效，不能报绿）
  9. 文件编码 GBK、换行 CRLF（V2.8 原生格式）
 10. 风格项：S/R 位数带 +（语法合法，与导出件写法不一致）
 11. 存疑助记符（_DOUBTFUL）：证据不足的不判错，只出 [提示]——
     查不到只能标"待核"，不能当不存在删掉（2026-12-03 第三轮教训）

用法：
  python check_awl.py <file.awl> [<file2.awl> ...]   # 默认：按程序实际用量反推兼容型号
  python check_awl.py --cpu=sr20 <file.awl>     # 已知型号时按它查 I/Q 地址范围
  python check_awl.py --self-test               # 内置哨兵自检（正反成对；条数以实际输出为准，见文档口径哨兵）
  python check_awl.py --skip-encoding x.awl     # 跳过编码/换行检查
  python check_awl.py --skip-style x.awl        # 跳过风格项（S/R 带 +）
  python check_awl.py --io-usage x.awl          # 反查程序实际用到的 I/O（带网络号），供点表对账

注意：本检查器只做离线静态检查，不做编译、不写工程、不下载 PLC。
"PASS" 只代表第 1 关（静态核对）通过，LAD 视图无无效程序段才是权威判据。
"""
import os
import re
import subprocess
import sys

# Windows 的 mbcs 在非 Windows Python 上不存在，会抛 LookupError 而不是
# UnicodeDecodeError；gbk 是跨平台的稳定别名。
ANSI = "gbk"

# ---------------------------------------------------------------- 指令白名单

# 常用助记符全集（S7-200 SMART V2.x STL）。不在集合内且不匹配比较类正则的
# 助记符一律报错——拼错的助记符 MicroWIN 不报编译错，只是整网失效。
_SIMPLE = {
    # 位逻辑
    "LD", "LDN", "LDI", "LDNI", "A", "AN", "AI", "ANI",
    "O", "ON", "OI", "ONI", "NOT", "EU", "ED",
    "=", "=I", "S", "SI", "R", "RI", "AENO",
    # 逻辑堆栈
    "LPS", "LRD", "LPP", "LDS", "ALD", "OLD",
    # 定时器 / 计数器
    "TON", "TOF", "TONR", "BITIM", "CITIM", "CTU", "CTD", "CTUD",
    # 实时时钟
    "TODR", "TODW", "TODRX", "TODWX",
    # 程序控制
    # 出处：S7-200 SMART 系统手册 V2.8 §9.13.5「GET_ERROR（获取非致命错误代码）」
    # 表头 `LAD/FBD | STL` 的 STL 列写的是 `GERR ECODE`——**语句表助记符是 GERR，
    # 不是 GET_ERROR**（GET_ERROR 是 LAD/FBD 功能框名）。ECODE 为 WORD，
    # 操作数可取 IW/QW/VW/MW/SMW/SW/T/C/LW/AC/*VD/*LD/*AC。
    # 2026-12-03 第三轮审计补：SMART 用 GERR 取代了 S7-200 的 DLED（诊断 LED）。
    "END", "MEND", "STOP", "WDR", "JMP", "LBL", "CALL", "CRET", "RET", "GERR",
    "FOR", "NEXT", "LSCR", "SCRT", "SCRE", "CSCRE",
    # 传送 / 块操作
    "MOVB", "MOVW", "MOVD", "MOVR", "BIR", "BIW",
    "BMB", "BMW", "BMD", "SWAP", "SHRB",
    # 移位 / 循环 / 填充
    # 出处：S7-200 SMART 系统手册 7.14 Shift and rotate + E.4 指令表
    # "RLB OUT,N / RRB OUT,N / RLW / RRW / RLD / RRD"，SHRB 见 7.14.2
    # "SHRB DATA, S_bit, N"（移位寄存器位，长度 N 正负决定方向，溢出位 SM1.1）
    "SRB", "SRW", "SRD", "SLB", "SLW", "SLD",
    "RRB", "RRW", "RRD", "RLB", "RLW", "RLD", "FILL",
    # 逻辑运算
    "ANDB", "ANDW", "ANDD", "ORB", "ORW", "ORD",
    "XORB", "XORW", "XORD", "INVB", "INVW", "INVD",
    # 数学
    "+I", "-I", "*I", "/I", "+D", "-D", "*D", "/D", "+R", "-R", "*R", "/R",
    "MUL", "DIV", "SQRT", "LN", "EXP", "SIN", "COS", "TAN",
    "INCB", "INCW", "INCD", "DECB", "DECW", "DECD",
    # 字符串
    "SLEN", "SCAT", "SCPY", "SSCPY", "CFND", "SFND",
    # 表操作
    # 出处：S7-200 SMART 系统手册 E.4 指令表
    # "ATT DATA,TBL / LIFO TBL,DATA / FIFO TBL,DATA / FND= TBL,PTN,INDX /
    #  FND<> / FND< / FND>"
    # 2026-12-03 删除 `FNDT`：官方表格指令只有 FND= / FND<> / FND< / FND> 四种，
    # 没有 FNDT（该写法是误拼，原来被判 PASS 属白名单多了假指令）。
    "ATT", "LIFO", "FIFO", "FND=", "FND<>", "FND<", "FND>",
    # 转换
    # 出处：S7-200 SMART 系统手册 E.4 指令表
    # "DECO IN,OUT / ENCO IN,OUT / SEG IN,OUT / ITS IN,FMT,OUT / DTS IN,FMT,OUT /
    #  RTS IN,FMT,OUT / STI STR,INDX,OUT / STD STR,INDX,OUT / STR STR,INDX,OUT"
    "BCDI", "IBCD", "BTI", "ITB", "ITD", "DTI", "DTR",
    "ROUND", "TRUNC", "ATH", "HTA", "ITA", "DTA", "RTA",
    "DECO", "ENCO", "SEG", "ITS", "DTS", "STR", "STI", "STD", "RTS",
    # 中断
    "CRETI", "ENI", "DISI", "ATCH", "DTCH", "CEVNT",
    # 通信
    "XMT", "RCV", "GET", "PUT", "GPA", "SPA", "GIP", "SIP",
    # 高速计数 / 脉冲输出
    "HDEF", "HSC", "PLS",
    # 回路控制
    "PID",
}

# 比较类：装载 LD / 串联 A / 并联 O + 数据类型 B W D R + 运算符
# 官方只有正向装载，取反比较用 NOT 串联，没有 LDNW= 这类指令
# 数值比较数据类型只有四种：B 字节 / W 整数 / D 双字 / R 实数。
#
# 字符串比较（S 型）是独立的一套：系统手册 V2.8 §9.4.2「比较字符串」
#   LDS= IN1, IN2 / AS= / OS=     相等
#   LDS<> IN1, IN2 / AS<> / OS<>  不等
# 操作数为 STRING（VB/LB/*VD/*LD/*AC 或双引号常数字符串）。
# **字符串只有 `=` 和 `<>` 两种运算符**，没有 >= <= > <——所以不能用同一套
# _CMP_OPS，否则 `LDS>` 这种不存在的写法会被放行。
#
# 2026-12-03 教训（第三轮审计）：上一轮把 S 从 _CMP_RE 删掉是**错的**。
# 依据是"19 份导出件零出现 + 文档没列"，但零出现不等于不存在。删除是不可逆的，
# 会让做密码校验/字符串比对的程序全被判"未知助记符"。
_CMP_OPS = r"(?:=|<>|>=|<=|>|<)"
_CMP_RE = re.compile(rf"^(?:LD|A|O)[BWDR]{_CMP_OPS}$")
_STR_OPS = r"(?:=|<>)"          # 字符串只支持等于/不等于
_SCMP_RE = re.compile(rf"^(?:LD|A|O)S{_STR_OPS}$")

# 逻辑行起始指令（数值比较 + 字符串比较都算 LD 起始）
# `LDS n`（装载逻辑堆栈）也算：名字就是 Load，从堆栈第 n 层复制到栈顶，
# 不消费当前栈顶，语法上可作一条 rung 的首指令。2026-12-03 第四轮审计发现
# 它既不在 _LD_RE 也不在 _LOGIC_ONLY，作首指令时被判"缺少 LD 起始"——
# 而同一指令写在 LPS 分支里却正常，说明是按位置漏判，不是指令本身不认。
_LD_RE = re.compile(
    r"^(?:LD|LDN|LDI|LDNI|LDS)$"
    rf"|^(?:LD)[BWDR]{_CMP_OPS}$"
    rf"|^(?:LD)S{_STR_OPS}$")

# 多输入框：需要消费的前置 LD 总数（CTU=2、CTUD=3），以及额外消耗的 rung 数
_MULTI_INPUT = {"CTU": 2, "CTD": 2, "CTUD": 3}

# 不需要 rung 的独立指令
# 出处：S7-200 SMART 系统手册 V2.3 E.4 指令表（"LSCR N / SCRT N / CSCRE / SCRE"），
# CSCRE 与 SCRE 同级，2026-12-03 审计补——原来漏了 CSCRE，独立成网络会误报缺 LD。
_STANDALONE = {
    "NEXT", "LBL", "MEND", "END", "STOP", "LSCR", "SCRE", "CSCRE",
    "RET", "CRET", "CRETI",
}

# 纯逻辑运算（不产生输出，只在栈上操作）
_LOGIC_ONLY = {
    "A", "O", "AN", "ON", "AI", "OI", "ANI", "ONI",
    "NOT", "EU", "ED", "LPS", "LRD", "LPP", "OLD", "ALD",
}

# SMART 不支持的助记符（2026-08-25 引擎实测 22 条，只有这两个）
_NOT_IN_SMART = {
    "NETR": "S7-200 的 PPI 网络读，SMART 没有；以太网 S7 通信改用 GET（如 GET VB780）",
    "NETW": "S7-200 的 PPI 网络写，SMART 没有；改用 PUT（如 PUT VB800）",
}

# 存疑助记符：**不判错，只提示**。
# 2026-12-03 第三轮审计定下的规矩：删除条目的门槛必须高于新增——只有拿到
# "官方指令表里确实没有"的**反证**才能删，查不到只能标"待核"。
# 理由：误杀是静默的（用户只看到检查器报错，不知道是白名单缺了东西，
# 会去改本来正确的程序）；而放过一条真不存在的指令，MicroWIN 编译当场报错，
# 不静默。所以证据不足时宁放不杀。
_DOUBTFUL = {
    "DLED": ("DLED（LED 诊断）是 S7-200 的指令。S7-200 SMART V2.8 系统手册 §9.13"
             "程序控制里没有它；西门子官方《S7-200 SMART 和 S7-200 指令的异同》"
             "称 SMART 用 GET_ERROR 取代。**SMART 的 STL 写法是 `GERR ECODE`**。"
             "若你确实要用 DLED，以 MicroWIN 编译结果为准；建议改用 GERR"),
}

# 块头 -> 块尾
# DATA_BLOCK 的配对必须收：awl-syntax.md 把它列为合法块类型之一，检查器原来
# 见到 END_DATA_BLOCK 就报"没有对应的块头"，自相矛盾。2026-12-03 审计补。
# 注意：S7-200 SMART 的「导出程序块」通常只导 POU，数据块走单独的数据块页面导出，
# 所以 DATA_BLOCK 出现在 .awl 里的形态**未经导出件验证**，这里只做到不误杀。
_BLOCK_PAIRS = {
    "ORGANIZATION_BLOCK": "END_ORGANIZATION_BLOCK",
    "SUBROUTINE_BLOCK": "END_SUBROUTINE_BLOCK",
    "INTERRUPT_BLOCK": "END_INTERRUPT_BLOCK",
    "DATA_BLOCK": "END_DATA_BLOCK",
}

_VAR_START_RE = re.compile(r"^VAR(?:_INPUT|_OUTPUT|_IN_OUT)?\b")
_BLOCK_HEAD_RE = re.compile(
    r"^(ORGANIZATION_BLOCK|SUBROUTINE_BLOCK|INTERRUPT_BLOCK|DATA_BLOCK)\b")

# ---------------------------------------------------------------- 地址范围
# 型号 -> (DI, DO)。出处：西门子官方选型表
# https://wap.siemens.com.cn/Download/documentdetail_17711.html
# 与 V2.5/V2.3 技术参数页（"本机数字量I/O"行），2026-12-03 核对。
# 默认不查（auto）：真实导出件来自不同机型（换热站是 24 DO，有 Q1.0），
# 一律按 SR20 查会把好文件误杀。生成程序时必须显式传 --cpu <型号>。
_CPU_IO = {
    "sr20": (12, 8), "st20": (12, 8),          # 6ES7 288-1SR20/ST20-0AA1
    "sr30": (18, 12), "st30": (18, 12),        # 6ES7 288-1SR30/ST30-0AA1
    "cr20s": (12, 8), "cr30s": (18, 12),       # 经济型，无信号板/模块扩展
    "cr40": (24, 16), "cr40s": (24, 16),
    "sr40": (24, 16), "st40": (24, 16),
    "sr60": (36, 24), "st60": (36, 24),
}

# 用户 2026-12-03 指出：SR20 / SR30 / ST20 / ST30 都常见，不能拘泥一种。
# `--cpu=common` = 这四个型号取交集（12 DI / 8 DO），即"型号未定但一定不出界"的安全边界。
_COMMON_CPUS = ("sr20", "st20", "sr30", "st30")

# M 区固定 MB0~MB31（所有 V2.x 型号一致），与型号无关，始终检查
_M_MAX_BYTE = 31

_IO_BIT_RE = re.compile(r"\b([IQ])(\d+)\.([0-7])\b")
_M_BIT_RE = re.compile(r"\bM(\d+)\.([0-7])\b")
_M_BYTE_RE = re.compile(r"\bMB(\d+)\b")
_M_MULTI_RE = re.compile(r"\bM([WDB])(\d+)\b")
_M_SIZE = {"B": 1, "W": 2, "D": 4}

# 操作数个数（min, max）。只收参数个数确定的高频指令，其余不校验。
# 加新条目的硬约束：必须能指出该指令的参数个数出处（官方手册章节 / 导出件文件名+行号）。
# 2026-12-03 补：白名单原来只校验助记符名，`PID VD204, AIW0, VD208, VD212`
# 这种四操作数写法照样绿灯，等于第 2 条必错写法没堵住。
_ARITY = {
    # 回路 / 定时器 / 计数器
    "PID": (2, 2), "TON": (2, 2), "TOF": (2, 2), "TONR": (2, 2),
    "CTU": (2, 2), "CTD": (2, 2), "CTUD": (2, 2),
    # 传送
    "MOVB": (2, 2), "MOVW": (2, 2), "MOVD": (2, 2), "MOVR": (2, 2),
    "BIR": (2, 2), "BIW": (2, 2), "SWAP": (1, 1),
    # 置位 / 复位（带位数 N，缺 N 是错写法）
    "S": (2, 2), "R": (2, 2), "SI": (2, 2), "RI": (2, 2),
    # 输出线圈
    "=": (1, 1), "=I": (1, 1),
    # 位逻辑
    "LD": (1, 1), "LDN": (1, 1), "LDI": (1, 1), "LDNI": (1, 1),
    "A": (1, 1), "AN": (1, 1), "AI": (1, 1), "ANI": (1, 1),
    "O": (1, 1), "ON": (1, 1), "OI": (1, 1), "ONI": (1, 1),
    # 堆栈：LDS 必须带层号 n（系统手册 V2.8 §9.1.4「LDS（装入堆栈）」，
    # N 为 BYTE 常数 0~31，不是变量。范围和类型在下面单独校验，_ARITY 只管个数）
    "LDS": (1, 1),
    # 转换
    "BTI": (2, 2), "ITB": (2, 2), "ITD": (2, 2), "DTI": (2, 2),
    "DTR": (2, 2), "ROUND": (2, 2), "TRUNC": (2, 2),
    # 注意：BCDI / IBCD 在 S7-200 SMART 上是**单操作数就地转换**（`BCDI LW0`），
    # 不是 S7-200 的 `IN, OUT` 两操作数形态。2026-12-03 用 5 份真实导出件实证，
    # 不能照 S7-200 手册写 2，否则误杀。
    # 数学
    "SQRT": (2, 2), "LN": (2, 2), "EXP": (2, 2),
    "SIN": (2, 2), "COS": (2, 2), "TAN": (2, 2),
    "+I": (2, 2), "-I": (2, 2), "*I": (2, 2), "/I": (2, 2),
    "+D": (2, 2), "-D": (2, 2), "*D": (2, 2), "/D": (2, 2),
    "+R": (2, 2), "-R": (2, 2), "*R": (2, 2), "/R": (2, 2),
    "MUL": (2, 2), "DIV": (2, 2),
    "INCB": (1, 1), "INCW": (1, 1), "INCD": (1, 1),
    "DECB": (1, 1), "DECW": (1, 1), "DECD": (1, 1),
    # 程序控制
    # GERR：系统手册 V2.8 §9.13.5，STL 形态 `GERR ECODE`，一个 WORD 操作数
    "GERR": (1, 1),
    # CALL：`CALL SBRn` 至少一个操作数（子程序编号），无参子程序也只写 SBRn。
    # 原来 CALL 不进表，`CALL` 后面什么都不写照样 PASS（2026-12-03 第三轮审计）。
    "CALL": (1, 99),
}

# 手写网络标记（不是 MicroWIN 格式，导入不认）
# re.M 必须放在 compile 里：`pattern.search(text, re.M)` 的第二个**位置**参数
# 是 pos 不是 flags（re 的 search/findall/finditer 签名是 (string, pos, endpos)），
# 传进去等于"从第 8 个字符开始搜"，`^` 依然只锚定整个字符串开头。
# 2026-12-03 第四轮审计踩到：加了 re.M 却还是检测不到中间行的手写标记。
_HANDWRITTEN_NET_RE = re.compile(
    r"【\s*网络\s*\d+\s*】|^\s*//[^\n]*网络\s*\d+", re.M)


def _operand_args(line):
    """取一行指令的操作数列表（已切行尾注释、已去空）。

    **所有参数级校验都必须走这里**，不要自己再写 split。
    2026-12-03 第六轮审计：LDS 层号校验自己写了 `ln.split(None, 1)`，
    没切 `//` 注释，于是 `LDS 5    //  第5层` 被判"层号不是常数"——
    静默误杀，用户会去改本来正确的程序。同文件两套取操作数的写法，
    是结构问题不是笔误：收敛成一个入口，以后新加的校验不可能再漏。
    """
    code = line.split("//", 1)[0].strip()
    parts = code.split(None, 1)
    if len(parts) < 2:
        return []
    return [p.strip() for p in parts[1].split(",") if p.strip()]


def _operand_count(line):
    """数一行指令的操作数个数。行尾注释先截掉。"""
    return len(_operand_args(line))


def _is_ld(op):
    return bool(_LD_RE.match(op))


def _is_known(op):
    return op in _SIMPLE or bool(_CMP_RE.match(op)) or bool(_SCMP_RE.match(op))


def _parse_cpu(spec):
    """解析 --cpu 取值。返回 (标签, di, do)；无型号返回 (None, None, None)。

    支持三种写法：
      --cpu=sr30              单型号
      --cpu=sr20,sr30         多型号 → 取交集（最紧的那个），用于"确定是这两个之一"
      --cpu=common            常见四型号（SR20/ST20/SR30/ST30）交集 = 12DI/8DO
    型号无法识别时标签返回 "?"，由调用方报错。
    """
    if not spec:
        return None, None, None
    names = [s.strip().lower() for s in spec.replace("+", ",").split(",") if s.strip()]
    if "common" in names:
        names = list(_COMMON_CPUS)
    if not names or any(n not in _CPU_IO for n in names):
        return "?", None, None
    if len(names) == 1:
        di, do = _CPU_IO[names[0]]
        return names[0].upper(), di, do
    return ("/".join(n.upper() for n in names),
            min(_CPU_IO[n][0] for n in names),
            min(_CPU_IO[n][1] for n in names))


def _io_extent(text):
    """程序实际用到的最大 I/Q 位索引（byte*8+bit）。返回 (max_i, max_q)，未用则 -1。

    2026-12-04 加。出发点修正：型号**不是**动手前的门槛——一份只用
    I0.0~I1.3 / Q0.0~Q0.7 的程序在 SR20~SR60 全系列都能跑（大机型是小机型的
    超集）。所以要回答的不是"你的 PLC 是哪款"，而是"这份程序最低需要哪款"。
    这个结论可以从程序本身算出来，不该问用户。
    """
    max_i = max_q = -1
    for ln in text.splitlines():
        code = ln.split("//", 1)[0]
        for m in _IO_BIT_RE.finditer(code):
            idx = int(m.group(2)) * 8 + int(m.group(3))
            if m.group(1) == "I":
                max_i = max(max_i, idx)
            else:
                max_q = max(max_q, idx)
    return max_i, max_q


_AI_RE = re.compile(r"\b(A[IQ])W(\d+)\b")


def _io_usage(text):
    """扫程序实际用到的 I/O，返回 {地址: [网络号, ...]}。

    2026-12-04 加，思路借鉴 tnunnink/logix-ioList 的 used/unused 过滤：
    点表若只从需求正向列，会和程序脱节——点表里有、程序里没用（线白接），
    程序里用了、点表里没有（现场找不到线）。这个函数给对账用。
    """
    usage = {}
    for net in parse_networks(text):
        for ln in net["lines"]:
            code = ln.split("//", 1)[0]
            for m in _IO_BIT_RE.finditer(code):
                a = "%s%s.%s" % (m.group(1), m.group(2), m.group(3))
                usage.setdefault(a, [])
                if net["n"] not in usage[a]:
                    usage[a].append(net["n"])
            for m in _AI_RE.finditer(code):
                a = "%sW%s" % (m.group(1), m.group(2))
                usage.setdefault(a, [])
                if net["n"] not in usage[a]:
                    usage[a].append(net["n"])
    return usage


def _io_sort_key(a):
    """I0.0 < I0.1 < I1.0 < Q0.0 < AIW16 < AQW16。"""
    m = re.match(r"^([IQ])(\d+)\.(\d+)$", a)
    if m:
        return (0 if m.group(1) == "I" else 1, int(m.group(2)), int(m.group(3)))
    m = re.match(r"^(A[IQ])W(\d+)$", a)
    if m:
        return (2 if m.group(1) == "AI" else 3, int(m.group(2)), 0)
    return (9, 0, 0)


def _print_io_usage(usage):
    """打印实际用点清单，供点表对账。"""
    if not usage:
        print("  --- 实际用到的 I/O：0 个（程序里没有 I/Q/AIW/AQW 地址）---")
        return
    items = sorted(usage.items(), key=lambda kv: _io_sort_key(kv[0]))
    print(f"  --- 实际用到的 I/O：{len(items)} 个 ---")
    for a, nets in items:
        kind = "DI" if a.startswith("I") and "." in a else \
               "DO" if a.startswith("Q") else \
               "AI" if a.startswith("AIW") else "AO"
        print("  %-9s %-3s 网络 %s" % (a, kind, ", ".join(str(n) for n in nets)))


def _compat_models(max_i, max_q):
    """哪些型号的本体点数装得下这份程序，按点数从小到大排。"""
    return [n for n in sorted(_CPU_IO, key=lambda k: (_CPU_IO[k], k))
            if max_i < _CPU_IO[n][0] and max_q < _CPU_IO[n][1]]


def _extent_label(max_i, max_q):
    """(11, 11) -> ("I1.3", "Q1.3")；未用返回"未用"。"""
    def one(ch, idx):
        return f"{ch}{idx // 8}.{idx % 8}" if idx >= 0 else "未用"
    return one("I", max_i), one("Q", max_q)


def check_addresses(net, cpu=None):
    """地址范围检查。返回问题字符串列表。

    M 区（MB0~MB31）与型号无关，始终检查（官方 V2.x 技术参数：位存储区 32 字节，
    全系列一致，含经济型 CR）。
    I/Q 区按 cpu 型号检查；cpu=None（auto）时跳过——真实导出件来自不同机型，
    一律按 SR20 查会把 24 DO 的工程（含 Q1.0）误杀。生成程序时必须显式传型号。
    """
    problems = []
    label, di, do = _parse_cpu(cpu)

    for ln in net["lines"]:
        code = ln.split("//", 1)[0]

        for m in _M_BIT_RE.finditer(code):
            if int(m.group(1)) > _M_MAX_BYTE:
                problems.append(
                    f"M{m.group(1)}.{m.group(2)} 超出 M 区范围："
                    f"M 区只有 MB0~MB{_M_MAX_BYTE}（所有 V2.x 型号一致）")
        for m in _M_BYTE_RE.finditer(code):
            if int(m.group(1)) > _M_MAX_BYTE:
                problems.append(
                    f"MB{m.group(1)} 超出 M 区范围：M 区只有 MB0~MB{_M_MAX_BYTE}")
        for m in _M_MULTI_RE.finditer(code):
            start, size = int(m.group(2)), _M_SIZE[m.group(1)]
            if start + size - 1 > _M_MAX_BYTE:
                problems.append(
                    f"M{m.group(1)}{start} 占 MB{start}~MB{start + size - 1}，"
                    f"超出 M 区上限 MB{_M_MAX_BYTE}")

        if di is None:
            continue
        for m in _IO_BIT_RE.finditer(code):
            area, byte, bit = m.group(1), int(m.group(2)), int(m.group(3))
            limit = di if area == "I" else do
            if byte * 8 + bit >= limit:
                kind = "输入" if area == "I" else "输出"
                multi = "/" in label
                problems.append(
                    f"{area}{byte}.{bit} 超出 {label} 本体{kind}范围："
                    f"{'取交集后最紧的型号只有' if multi else '本体只有'} "
                    f"{limit} 个{kind}点"
                    f"（{area}0.0~{area}{(limit - 1) // 8}.{(limit - 1) % 8}）。"
                    f"挂了 EM 扩展模块（EM DE08/DR08/DR16/DR32 等）会扩展点数，"
                    f"若确实配了扩展模块，此项可忽略")
    return problems


# ---------------------------------------------------------------- 解析

def parse_networks(text):
    """解析 AWL 文本为 [{n, comment, ops:[助记符], lines:[原始指令行]}]。

    VAR/END_VAR 声明块不是指令，整块跳过——真实导出的 VAR_INPUT 行若被
    当指令，会误报"缺少 LD 起始"。
    """
    text = text.replace("\r\n", "\n")
    nets, cur, in_var = [], None, False
    for line in text.split("\n"):
        s = line.strip()
        if _VAR_START_RE.match(s):
            in_var = True
            continue
        if s == "END_VAR":
            in_var = False
            continue
        if in_var:
            continue
        # 块头之后不是上一个网络的延续；DATA_BLOCK 里根本没有 Network
        if _BLOCK_HEAD_RE.match(s):
            cur = None
            continue
        m = re.match(r"Network\s+(\d+)", s)
        if m:
            cur = {"n": int(m.group(1)), "comment": None, "ops": [], "lines": []}
            nets.append(cur)
            continue
        if cur is None:
            continue
        if s.startswith("//"):
            if cur["comment"] is None:
                cur["comment"] = s[2:]
            continue
        if s and not _BLOCK_HEAD_RE.match(s) \
                and not s.startswith("END_") \
                and s != "BEGIN" and not s.startswith("TITLE=") \
                and not re.match(r"^[A-Z_]+_BLOCK\s", s):
            cur["ops"].append(s.split()[0])
            cur["lines"].append(s)
    return nets


def _produces_output(op):
    if _is_ld(op) or op in _LOGIC_ONLY or op in _STANDALONE:
        return False
    if _CMP_RE.match(op) or _SCMP_RE.match(op):
        return False
    return True


def _is_lib_call_template(net):
    """识别 MicroWIN 库调用的标准参数准备模板。

    2026-12-01 实证：真实工程里 MBUS_MSG、MAP 等库调用都在一个 Network 内
    用多组 `LD ... = Lxx.x` 准备 En/First 参数，最后一条是 `CALL SBRx, ...`。
    STL 中 CALL 不消耗逻辑栈顶，这种写法合法。

    判据必须收紧到"输出目标全在 L 区"：仅凭"多个 = 加一个 CALL"会放过
    真正的多 rung 错误（2026-12-03 边界用例暴露）。
    """
    lines = net["lines"]
    if not lines or not lines[-1].upper().startswith("CALL"):
        return False
    outs = []
    for ln in lines:
        parts = ln.split(None, 1)
        if len(parts) < 2 or parts[0] != "=":
            continue
        # 取目标地址也走 _operand_args：`= L60.0  //  En` 这种带行尾注释的
        # 写法如果不切注释，会拼成 "L60.0  //  En" 而匹配不上 L 区正则，
        # 于是合法的"多组 = 准备参数 + CALL"被判成多 rung。与 LDS 同一个坑。
        args = _operand_args(ln)
        if args:
            outs.append(args[0])
    if not outs:
        return False
    # 参数准备模板的输出目标只能是局部变量区 L（L60.0 这类）
    return all(re.match(r"^L\d+\.\d+$", o) for o in outs)


def check_network(net, cpu=None):
    """检查单网络。返回 (是否有效, 原因)。"""
    ops = net["ops"]
    if not ops:
        return True, "空网络"

    for op in ops:
        if op in _NOT_IN_SMART:
            return False, f"{op} 在 S7-200 SMART 上不存在 —— {_NOT_IN_SMART[op]}"
        if op in _DOUBTFUL:
            net.setdefault("warnings", []).append(f"{op}：{_DOUBTFUL[op]}")
            continue
        if not _is_known(op):
            if re.match(r"^[=\-*#_~]{4,}$", op):
                return False, (
                    f"网络里有分隔线（{op[:12]}…）：这不是 AWL 指令，"
                    f"MicroWIN 导入会报错，交付前必须删掉"
                )
            return False, (
                f"未知助记符 {op}：不在 S7-200 SMART 指令白名单内。"
                f"拼错的助记符不报编译错，只会让整网变无效程序段。"
                f"常见错法：CU/CD/LD/R 是梯形图引脚名，不是语句表助记符"
                f"（计数器要写 LD 计数输入 / LD 复位 / CTU C0, PV）。"
                f"若确认该指令合法，补进 check_awl.py 的 _SIMPLE"
            )

    if "FOR" in ops and "NEXT" in ops:
        return False, "FOR 与 NEXT 在同一网络（NEXT 必须单独成段）"

    # 操作数个数校验：助记符对但参数个数错，MicroWIN 同样报错
    for ln in net["lines"]:
        op = ln.split()[0]
        n = _operand_count(ln)
        if op in _ARITY:
            lo, hi = _ARITY[op]
            if not (lo <= n <= hi):
                want = f"{lo}" if lo == hi else f"{lo}~{hi}"
                return False, (f"{op} 应有 {want} 个操作数，实际 {n} 个："
                               f"{ln.strip()}。参数个数不对 MicroWIN 同样报错，"
                               f"而白名单只查助记符名，查不出这种")
        elif (_CMP_RE.match(op) or _SCMP_RE.match(op)) and n != 2:
            return False, (f"比较指令 {op} 应有 2 个操作数（IN1, IN2），"
                           f"实际 {n} 个：{ln.strip()}")

        # LDS 的层号必须是常数 0~31（手册 §9.1.4：N 为 BYTE，操作数"常数 0~31"）。
        # 只查个数查不出 `LDS 32`（超范围）、`LDS VB0`（变量）这类错——
        # 助记符对、个数对、编译报错，属静默放行。2026-12-03 第五轮审计补。
        # 取操作数一律走 _operand_args：自己写 split 会漏切 `//` 行尾注释（第六轮 M1）。
        if op == "LDS":
            args = _operand_args(ln)
            arg = args[0] if args else ""
            # 允许正负号：AWL 常数普遍带符号（`CTU C0, +10` 就是模板里的写法），
            # 收紧到纯数字会误杀 `LDS +5`。十六进制 `16#05` 未验证，暂不放行。
            if not re.match(r"^[+-]?\d+$", arg):
                return False, (f"LDS 层号必须是常数，实际是 `{arg}`：{ln.strip()}。"
                               f"手册 §9.1.4：N 为 BYTE 常数 0~31，不能写变量")
            if not (0 <= int(arg) <= 31):
                return False, (f"LDS 层号 {arg} 超出范围（合法 0~31）：{ln.strip()}。"
                               f"手册 §9.1.4：N 为 BYTE 常数 0~31")

    addr = check_addresses(net, cpu)
    if addr:
        more = f"（本网络另有 {len(addr) - 1} 处地址越界）" if len(addr) > 1 else ""
        return False, addr[0] + more

    if not any(_is_ld(o) for o in ops):
        if all(o in _STANDALONE for o in ops):
            return True, "独立指令段"
        return False, f"缺少 LD 起始（ops={ops[:4]}）"

    rungs = 0
    depth = 0
    seen_output = False
    pending_ld = 0  # 自上次输出以来遇到的 LD 数，供多输入框消费

    for op in ops:
        if _is_ld(op):
            pending_ld += 1
            if rungs == 0:
                rungs = 1
            elif depth == 0 and seen_output:
                rungs += 1
                seen_output = False
                pending_ld = 1
            continue
        if op == "LPS":
            depth += 1
            continue
        if op == "LPP":
            depth = max(0, depth - 1)
            continue
        if op in _MULTI_INPUT:
            # 只有前置 LD 数量够（CTU 需 2 个、CTUD 需 3 个）才抵扣，
            # 否则这些 LD 属于别的 rung，抵扣会掩盖真实错误
            need = _MULTI_INPUT[op]
            if pending_ld >= need:
                rungs = max(1, rungs - (need - 1))
                pending_ld -= need
            seen_output = False
            continue
        if op in ("OLD", "ALD"):
            rungs = max(1, rungs - 1)
            seen_output = False
            pending_ld = 0
            continue
        if _produces_output(op):
            seen_output = True
            pending_ld = 0

    if rungs > 1:
        if _is_lib_call_template(net):
            return True, "库调用参数准备模板（L 区多 LD + CALL）"
        return False, (f"包含 {rungs} 条独立逻辑行，一个网络只能 1 条"
                       f"（请拆成 {rungs} 个 Network）")
    return True, "OK"


# ---------------------------------------------------------------- 格式

def check_style(text):
    """风格项（语法上合法，但与本项目导出件写法不一致）。可用 --skip-style 跳过。

    S/R 的位数 N 是 BYTE 常数，`+1` 与 `1` 语法等价（系统手册 7.1.8：N 类型 BYTE，
    操作数可为常数）。这里判 FAIL 只是强制与用户两份导出件的实际写法一致，
    不是"带 + 会报错"。工程里本来就用 + 的，加 --skip-style。
    """
    lines = text.replace("\r\n", "\n").split("\n")
    in_var = False
    for i, line in enumerate(lines):
        s = line.strip()
        if _VAR_START_RE.match(s):
            in_var = True
        elif s == "END_VAR":
            in_var = False
        if in_var or s.startswith("//") or s.startswith("TITLE="):
            continue
        m = re.match(r"^[SR]\s+\S+,\s*(\+?\d+)\s*$", line)
        if m and m.group(1).startswith("+"):
            return False, (f"第 {i+1} 行 S/R 位数带 +（{s}）：语法上合法，"
                           f"但两份真实导出件都写不带 + 的位数。"
                           f"按风格统一改掉，或加 --skip-style 跳过本项")
    return True, "OK"


def check_format(text):
    """检查用户真实导出实证的格式规则。返回 (是否有效, 原因)。"""
    lines = text.replace("\r\n", "\n").split("\n")
    in_var = False
    for i, line in enumerate(lines):
        s = line.strip()
        if _VAR_START_RE.match(s):
            in_var = True
        elif s == "END_VAR":
            in_var = False
        if in_var:
            # VAR 声明行允许 Tab：真实导出里 `PV_I:INT;\t// 注释` 就是原生格式
            continue
        if s.startswith("//"):
            # 注释行允许 Tab：真实导出的 SCALE 向导注释里有 `//  Ov\t\t=\t...`
            continue
        if s.startswith("TITLE="):
            # TITLE 行允许 Tab：真实导出的库块标题里有 `TITLE=NAME: \t  Modulo`
            continue
        if "\t" in line:
            return False, f"第 {i+1} 行含 Tab，V2.8 原生格式为空格对齐（助记符补到 7 字符）"
        if re.match(r"^[A-Z_]+_BLOCK\b.*\bTITLE=", line):
            return False, f"第 {i+1} 行块头与 TITLE= 写在同一行，必须分两行"
    return True, "OK"


def check_structure(text):
    """块头/块尾配对、PROGRAM_BLOCK 误用、块内 Network 号重复。"""
    lines = text.replace("\r\n", "\n").split("\n")
    stack = []          # [(块类型, 行号)]
    seen = {}           # 块序号 -> {Network 号: 行号}
    block_idx = -1
    in_var = False
    between = False     # 块头与 BEGIN 之间

    for i, line in enumerate(lines, 1):
        s = line.strip()
        if not s:
            continue
        # VAR 声明块内的行不是块结构，END_VAR 也不是块尾
        if _VAR_START_RE.match(s):
            in_var = True
            continue
        if s == "END_VAR":
            in_var = False
            continue
        if in_var:
            continue
        if s.startswith("PROGRAM_BLOCK"):
            return False, (f"第 {i} 行用了 PROGRAM_BLOCK：主程序必须是 "
                           f"ORGANIZATION_BLOCK。写成 PROGRAM_BLOCK 导入会返回成功"
                           f"但什么都没导进去")
        m = _BLOCK_HEAD_RE.match(s)
        if m:
            stack.append((m.group(1), i))
            block_idx += 1
            seen[block_idx] = {}
            between = True
            continue
        if s == "BEGIN":
            between = False
            continue
        # 块头到 BEGIN 之间只允许 TITLE= 与 // 注释。手加的 `====` 分隔线、
        # 误粘的指令行都会落在这里——导入会报错，必须拦。
        if between:
            if s.startswith("//") or s.startswith("TITLE="):
                continue
            return False, (f"第 {i} 行在块头与 BEGIN 之间出现非注释内容"
                           f"（{s[:40]}）：这段只允许 `TITLE=` 和 `//` 注释。"
                           f"若是注释分隔线，补 `//` 前缀即可；若是误粘的指令，删掉。"
                           f"另一种常见成因：上一行末尾是裸 LF 而不是 CRLF，"
                           f"把 `// ====` 劈成了两行，`====` 丢了前缀")
        if s.startswith("END_"):
            want = _BLOCK_PAIRS.get(stack[-1][0]) if stack else None
            if not stack:
                return False, f"第 {i} 行 {s.split()[0]} 没有对应的块头"
            if s.split()[0] != want:
                return False, (f"第 {i} 行块尾 {s.split()[0]} 与第 {stack[-1][1]} 行"
                               f"块头 {stack[-1][0]} 不匹配（应为 {want}）")
            stack.pop()
            continue
        m = re.match(r"^Network\s+(\d+)", s)
        if m and block_idx >= 0:
            n = int(m.group(1))
            if n in seen[block_idx]:
                return False, (f"第 {i} 行 Network {n} 重复（第 "
                               f"{seen[block_idx][n]} 行已用过）。MicroWIN 导出时会"
                               f"自己重编号，返工对不上，先统一编号")
            seen[block_idx][n] = i

    if stack:
        return False, (f"第 {stack[-1][1]} 行 {stack[-1][0]} 没有闭合"
                       f"（缺 {_BLOCK_PAIRS[stack[-1][0]]}）")
    return True, "OK"


def check_bytes(raw):
    """编码与换行：GBK + CRLF 是 V2.8 原生格式。返回问题列表。"""
    problems = []
    if raw.startswith(b"\xef\xbb\xbf"):
        problems.append("文件带 UTF-8 BOM，V2.8 原生为 GBK 无 BOM（中文块名会乱码）")
    lf = raw.count(b"\n")
    crlf = raw.count(b"\r\n")
    if lf > crlf:
        problems.append(f"含 {lf - crlf} 个裸 LF，V2.8 原生为 CRLF 换行")
    body = raw[3:] if raw.startswith(b"\xef\xbb\xbf") else raw
    if any(b >= 0x80 for b in body):
        try:
            body.decode("utf-8")
            problems.append("文件是 UTF-8 编码，V2.8 原生为 GBK/ANSI"
                            "（导入后中文块名变乱码，随后按名字找会报块未找到）")
        except UnicodeDecodeError:
            pass
    return problems


# ---------------------------------------------------------------- 入口

def check(text, cpu=None, skip_style=False):
    nets = parse_networks(text)
    bad = []

    # 解析到 0 个网络 = 检查根本没跑，绝不能报 PASS。
    # 2026-12-03 实测漏判：手写 `//---【网络 1】---` 标记的文件 nets=0 却判通过，
    # 而这类片段正是手改工程时最常交付的形态。
    if not nets:
        hint = ""
        if _HANDWRITTEN_NET_RE.search(text):
            hint = ("；检测到手写网络标记（如 `//---【网络 1】---`），MicroWIN 只认 "
                    "`Network 1 ` 这种行（行尾带一个空格），手写标记导入不进去")
        elif re.search(r"^\s*DATA_BLOCK\b", text, re.M):
            hint = ("；这是数据块（DATA_BLOCK），里面没有 Network。"
                    "本检查器只查 POU 程序块，数据块请在 MicroWIN 数据块页面核对")
        bad.append({"network": 0,
                    "reason": "未解析到任何 Network，本次检查未生效"
                              + (hint or "；确认文件里确实有 `Network N` 行"),
                    "comment": "解析"})

    ok, why = check_format(text)
    if not ok:
        bad.append({"network": 0, "reason": why, "comment": "格式"})
    if not skip_style:
        ok, why = check_style(text)
        if not ok:
            bad.append({"network": 0, "reason": why, "comment": "风格"})
    ok, why = check_structure(text)
    if not ok:
        bad.append({"network": 0, "reason": why, "comment": "结构"})

    warns = []
    for net in nets:
        ok, why = check_network(net, cpu=cpu)
        for w in net.get("warnings", []):
            warns.append({"network": net["n"], "text": w})
        if not ok:
            bad.append({"network": net["n"], "reason": why, "comment": net["comment"]})
    max_i, max_q = _io_extent(text)
    return {
        "valid": not bad,
        "total": len(nets),
        "invalid_count": len(bad),
        "invalid": bad,
        "warnings": warns,
        "io_extent": (max_i, max_q),
        # 没给型号时不算"没查"，而是算出这份程序最低需要哪款（见 _io_extent 注释）
        "compat": None if cpu else _compat_models(max_i, max_q),
    }


def check_file(path, skip_encoding=False, cpu=None, skip_style=False):
    with open(path, "rb") as f:
        raw = f.read()
    problems = [] if skip_encoding else check_bytes(raw)
    body = raw[3:] if raw.startswith(b"\xef\xbb\xbf") else raw
    try:
        text = body.decode("utf-8")
    except UnicodeDecodeError:
        text = body.decode(ANSI, "replace")
    res = check(text, cpu=cpu, skip_style=skip_style)
    for p in problems:
        res["invalid"].insert(0, {"network": 0, "reason": p, "comment": "编码"})
    if problems:
        res["invalid_count"] = len(res["invalid"])
        res["valid"] = False
    return res


# 尺寸表容差（KB）。0.06 = "一位小数的四舍五入最大误差 0.05" + 一点点。
# 原先是 0.15，第八轮审计抓出后果：instructions.md 被改了 91 字节（+0.089KB），
# 表格里的 13.8 却没跟着改，差值 0.138 < 0.15 所以静默放行——哨兵活着，但只剩
# 12 字节余量，等于靠运气。容差的意义是"容忍四舍五入"，不是"容忍忘了改表"。
# 收紧到 0.06 后，任何超过约 50 字节的改动都会逼着人回来改表格。
_DOC_KB_TOL = 0.06


def _doc_root():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _doc_count_files(root):
    """份数口径要扫哪些文件。

    只扫技能内容，**不扫根目录的日志/审计报告**——那两份文件里会引用
    历史份数（如 "20 份"）这类旧说法，扫进来会污染口径。
    `references/` 用 os.walk 递归：`libraries/` 子目录下 8 个库文件最容易
    被复制粘贴，漏扫等于哨兵瞎一半。
    """
    files = [os.path.join(root, "SKILL.md")]
    sdir = os.path.join(root, "scripts")
    if os.path.isdir(sdir):
        files += [os.path.join(sdir, f) for f in sorted(os.listdir(sdir))
                  if f.endswith(".py")]
    for dirpath, _, names in os.walk(os.path.join(root, "references")):
        files += [os.path.join(dirpath, f) for f in sorted(names) if f.endswith(".md")]
    return [f for f in files if os.path.isfile(f)]


def _check_doc_sizes(root):
    """资源表尺寸 vs 磁盘实际字节。返回 (ok, 核对行数)。"""
    skill = os.path.join(root, "SKILL.md")
    txt = open(skill, encoding="utf-8").read()
    row = re.compile(
        r"\|\s*`((?:references|scripts|assets)/[^`]+)`\s*\|[^|]*\|\s*([0-9.]+)\s*(KB|B)\s*\|")
    checked, size_ok = 0, True
    for m in row.finditer(txt):
        rel, val, unit = m.group(1), float(m.group(2)), m.group(3)
        path = os.path.join(root, rel.replace("/", os.sep))
        if not os.path.exists(path):
            print(f"[FAIL] 尺寸表指向不存在的文件：{rel}")
            size_ok = False
            continue
        real = os.path.getsize(path)
        want = val * 1024 if unit == "KB" else val
        tol = _DOC_KB_TOL * 1024 if unit == "KB" else 2
        checked += 1
        if abs(real - want) > tol:
            # 报错文案要跟口径一致：B 口径就报字节，别把 2139B 显示成 "2.1KB"
            # （第九轮实测踩到：表=2137.0B 实=2.1KB，读的人看不出差多少）
            if unit == "B":
                print(f"[FAIL] 尺寸过期 {rel}：表={int(val)}B 实={real}B（差 {real - int(val):+d}B）")
            else:
                print(f"[FAIL] 尺寸过期 {rel}：表={val}KB 实={real / 1024:.2f}KB")
            size_ok = False
    return size_ok, checked


def _check_doc_count(root):
    """全仓"N 份导出件"必须**恰好一个**值。返回 (ok, 说明)。

    **零值判 FAIL**（2026-12-03 第七轮 F1）：一个数字都找不到，说明这句话
    被删了或换了措辞，哨兵已经失效。这时判 PASS 就是"用没有证明没有"——
    正是第六轮 M6 要封的那类错，不能在新代码里复发。空集不是"没问题"，
    是"检查对象消失了"。
    """
    vals = set()
    for d in _doc_count_files(root):
        t = open(d, encoding="utf-8", errors="replace").read()
        vals |= set(re.findall(r"(\d+)\s*份导出件", t))
    if len(vals) == 1:
        return True, f"单值 {sorted(vals)[0]} 份"
    if not vals:
        return False, "未出现（文档里已无该口径句，哨兵失效，不能当通过）"
    return False, f"多值 {sorted(vals)}（改一处漏三处）"


def _check_doc_sentinels(root, n_cases):
    """文档里"N 条哨兵"必须等于程序用例数。返回 (ok, 说明)。

    口径约定：文档里的数字只数**程序用例**，不数文档口径自检本身
    （否则每加一条文档检查就要改一次数字，又回到"多处同步"的老路）。
    """
    txt = open(os.path.join(root, "SKILL.md"), encoding="utf-8").read()
    nums = {int(m.group(1))
            for m in re.finditer(r"\*\*(\d+) 条\*\*(?=[^\n]{0,24}哨兵)", txt)}
    if nums == {n_cases}:
        return True, f"{n_cases} 条"
    return False, f"{sorted(nums) or '未出现'} vs 实际 {n_cases} 条"


def _selfcheck_doc_count():
    """F1 的哨兵：份数口径检查自己必须能抓"零值"和"多值"。

    在临时目录上构造 SKILL.md，不动真文档。
    这条存在的理由：`len(vals) <= 1` 让空集变成 PASS，而空集恰恰是
    "哨兵失效"的信号。校验逻辑自己不测，就永远不知道它什么时候瞎了。
    """
    import shutil
    import tempfile
    tmp = tempfile.mkdtemp(prefix="awl_doc_")
    cases = [
        ("零值必须 FAIL", "本文件没有任何口径句。\n", False),
        # 下面两条故意拆成字符串拼接：源码里不能出现连续的"N 份导出件"字面量，
        # 否则 _check_doc_count 扫到本文件时会把**用例本身**当成口径，报"多值"。
        # 本轮实测踩到过——校验逻辑的测试数据也是被扫描对象。
        ("多值必须 FAIL", "19 份" + "导出件\n20 份" + "导出件\n", False),
        ("单值必须 PASS", "19 份" + "导出件\n", True),
    ]
    ok = True
    try:
        for i, (name, body, want) in enumerate(cases):
            d = os.path.join(tmp, str(i))
            os.makedirs(d)
            open(os.path.join(d, "SKILL.md"), "w", encoding="utf-8").write(body)
            got, why = _check_doc_count(d)
            passed = got == want
            ok &= passed
            print(f"[{'PASS' if passed else 'FAIL'}] 份数哨兵自测 {name}：{why}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return ok


def _doc_metrics(n_cases, doc_root=None):
    """文档口径哨兵（2026-12-03 第六轮 M6，第七轮 F1 补零值自测）。

    这类问题连续三轮复发——第 4 轮"18 份/15 个 3"、第 5 轮"23KB/6.8KB/20 份"、
    第 6 轮"55 条/20 份 ×3/7.3KB"。规律是：**改了我点到的地方，没改同类的地方**。
    靠审计方一轮轮挑，永远慢一步；写进自检才封得住。

    四项：尺寸表 / 份数口径 / 哨兵数 / 份数哨兵自测。
    """
    root = doc_root or _doc_root()
    skill = os.path.join(root, "SKILL.md")
    if not os.path.isfile(skill):
        # 脚本被单独拷出去用时没有文档。跳过必须打印——静默跳过等于没检查，
        # 也绝不能把没跑的用例算成 PASS。
        print(f"[SKIP] 文档口径哨兵：{skill} 不存在（脚本被单独拷出？）")
        return True

    ok = True
    size_ok, checked = _check_doc_sizes(root)
    ok &= size_ok
    print(f"[{'PASS' if size_ok else 'FAIL'}] 尺寸表 {checked} 个数值行与实际字节一致")

    count_ok, why = _check_doc_count(root)
    ok &= count_ok
    print(f"[{'PASS' if count_ok else 'FAIL'}] 导出件份数口径：{why}")

    sent_ok, why = _check_doc_sentinels(root, n_cases)
    ok &= sent_ok
    print(f"[{'PASS' if sent_ok else 'FAIL'}] 文档哨兵数：{why}")

    ok &= _selfcheck_doc_count()
    ok &= _check_select_plc(root)
    return ok


def _check_select_plc(root):
    """选型器自检必须真跑一遍全过。

    子脚本自己打印「23 PASS」不算数——那和「文档说 71 条」是同一类自述。
    这里只验 rc=0 且 FAIL=0 且 PASS>0，不锁条数（锁条数会多一个同步点）。
    """
    path = os.path.join(root, "scripts", "select_plc.py")
    if not os.path.isfile(path):
        print("[FAIL] 选型器缺失 scripts/select_plc.py")
        return False
    try:
        r = subprocess.run([sys.executable, path, "--self-test"],
                           capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=120)
    except Exception as e:
        print(f"[FAIL] 选型器自检跑不起来：{e}")
        return False
    m = re.search(r"自检：(\d+) PASS / (\d+) FAIL", r.stdout or "")
    if not m:
        print(f"[FAIL] 选型器自检无输出（rc={r.returncode}）")
        return False
    p, f = int(m.group(1)), int(m.group(2))
    ok = r.returncode == 0 and f == 0 and p > 0
    print(f"[{'PASS' if ok else 'FAIL'}] 选型器自检 {p} PASS / {f} FAIL")
    return ok


def self_test():
    """反向哨兵：已知坏样本必须 FAIL，已知好样本必须 PASS。

    2026-12-03 补充的用例全部来自实测暴露的漏判，不是想象的场景。
    """
    good = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
//  启停自锁
LD     I0.0
O      M0.0
AN     I0.1
=      M0.0
Network 2 
//  计数器（LD 计数 / LD 复位 / CTU）
LD     I0.2
LD     I0.3
CTU    C0, +10
Network 3 
//  顺控
LSCR   S0.0
Network 4 
LD     SM0.0
=      Q0.0
Network 5 
SCRE
END_ORGANIZATION_BLOCK
"""
    bad_two_rungs = """ORGANIZATION_BLOCK MAIN:OB1
BEGIN
Network 1
LD I0.0
= Q0.0
LD I0.1
= Q0.1
END_ORGANIZATION_BLOCK
"""
    bad_netr = """ORGANIZATION_BLOCK MAIN:OB1
BEGIN
Network 1
LD SM0.0
NETR VB300, 0
END_ORGANIZATION_BLOCK
"""
    bad_for_next = """ORGANIZATION_BLOCK MAIN:OB1
BEGIN
Network 1
FOR VW0, 1, 10
NEXT
END_ORGANIZATION_BLOCK
"""
    # 反向哨兵：S/R 位数带 + 必须被抓出（用户真实导出证明不带 +）
    bad_sr_plus = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     I0.0
S      M0.1, +1
END_ORGANIZATION_BLOCK
"""
    # 反向哨兵：Tab 缩进必须被抓出（V2.8 原生格式为空格对齐）
    bad_tab = "ORGANIZATION_BLOCK 程序块:OB1\nTITLE=test\nBEGIN\nNetwork 1 \n\tLD I0.0\n\t= Q0.0\nEND_ORGANIZATION_BLOCK\n"
    # 正向哨兵：VAR 声明行含 Tab 是原生格式，不得误报
    good_var_tab = """SUBROUTINE_BLOCK 测试:SBR1
TITLE=test
VAR_INPUT
PV_I:INT;\t// 过程变量输入：范围 0 到 15000
Setpoint_R:REAL;\t// 设定值
END_VAR
BEGIN
Network 1 
LD     SM0.0
=      Q0.0
END_SUBROUTINE_BLOCK
"""
    # 正向哨兵：LPS...LPP...LD...ALD 是单 rung，不得误报（真实工程 SBR16/SBR23）
    good_ald = """SUBROUTINE_BLOCK 阀控:SBR16
TITLE=test
BEGIN
Network 1 
LD     SM0.0
LPS
AW=    VW316, 0
S      M30.0, 1
LPP
LDW=   VW316, 0
OW=    VW316, 1
O      SM0.1
ALD
R      M30.0, 1
END_SUBROUTINE_BLOCK
"""
    # 正向哨兵：库调用参数准备模板（L 区多 LD/=/EU + CALL）不得误报
    good_lib_call = """SUBROUTINE_BLOCK 测试:SBR1
TITLE=test
BEGIN
Network 1 
LD     M9.5
=      L60.0
LD     M9.5
EU
=      L63.7
LD     L60.0
CALL   SBR7, L63.7, 81, 0, 40001, +4, &VB108, M10.3, VB23
END_SUBROUTINE_BLOCK
"""
    # 反向哨兵：多 LD/=/CALL 但输出不在 L 区 → 真多 rung，必须 FAIL
    bad_fake_lib_call = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     I0.0
=      Q0.0
LD     I0.1
=      Q0.1
LD     I0.2
CALL   SBR7
END_ORGANIZATION_BLOCK
"""
    # 反向哨兵：LD/=/LD/CTU 是真双 rung，CTU 不得凭空抵扣
    bad_ctu_two_rungs = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     I0.0
=      Q0.0
LD     I0.1
CTU    C0, 10
END_ORGANIZATION_BLOCK
"""
    # 反向哨兵：CU 是梯形图引脚名，不是语句表助记符
    bad_cu = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     I0.0
CU     CTU C0, +10
END_ORGANIZATION_BLOCK
"""
    # 反向哨兵：LDNW= 不存在（官方只有正向比较装载，取反用 NOT）
    bad_ldnw = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LDNW=  VW0, 5
=      Q0.0
END_ORGANIZATION_BLOCK
"""
    # 反向哨兵：块不闭合
    bad_no_end = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     I0.0
=      Q0.0
"""
    # 反向哨兵：块内 Network 号重复
    bad_dup_net = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     I0.0
=      Q0.0
Network 1 
LD     I0.1
=      Q0.1
END_ORGANIZATION_BLOCK
"""
    # 反向哨兵：PROGRAM_BLOCK 当主程序
    bad_program_block = """PROGRAM_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     I0.0
=      Q0.0
END_PROGRAM_BLOCK
"""
    # 正向哨兵：注释行含 Tab 是原生格式（SCALE 向导注释），不得误报
    good_comment_tab = "ORGANIZATION_BLOCK 程序块:OB1\nTITLE=test\nBEGIN\nNetwork 1 \n//  Ov\t\t=\tscaled output value\nLD     SM0.0\n=      Q0.0\nEND_ORGANIZATION_BLOCK\n"
    # 正向哨兵：TITLE 行含 Tab 是库块原生标题，不得误报（示例程序.awl 第 4591 行）
    good_title_tab = "SUBROUTINE_BLOCK MOD_W:SBR26\nTITLE=NAME: \t  Modulo\nBEGIN\nNetwork 1 \nLD     SM0.0\n=      Q0.0\nEND_SUBROUTINE_BLOCK\n"
    # 正向哨兵：多块文件里每块都从 Network 1 起，不得误报重复
    good_multi_block = """SUBROUTINE_BLOCK A:SBR1
TITLE=a
BEGIN
Network 1 
LD     SM0.0
=      Q0.0
END_SUBROUTINE_BLOCK
SUBROUTINE_BLOCK B:SBR2
TITLE=b
BEGIN
Network 1 
LD     SM0.0
=      Q0.1
END_SUBROUTINE_BLOCK
"""
    # 反向哨兵：手写网络标记 → 解析到 0 个网络，绝不能报 PASS
    bad_handwritten_net = """//------------ 【网络 1】 ------------
LD     SM0.0
=      Q0.0
//------------ 【网络 2】 ------------
LD     SM0.1
=      Q0.1
"""
    # 反向哨兵：四操作数 PID（第 2 条必错写法）
    bad_pid_arity = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     SM0.0
PID    VD204, AIW0, VD208, VD212
END_ORGANIZATION_BLOCK
"""
    # 反向哨兵：TON 缺 PV
    bad_ton_arity = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     SM0.0
TON    T37
END_ORGANIZATION_BLOCK
"""
    # 反向哨兵：MOVW 缺目标
    bad_movw_arity = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     SM0.0
MOVW   VW0
END_ORGANIZATION_BLOCK
"""
    # 反向哨兵：S 缺位数
    bad_s_arity = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     SM0.0
S      M0.1
END_ORGANIZATION_BLOCK
"""
    # 正向哨兵：正确的 PID / S 写法不得误报
    good_arity = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     SM0.0
PID    VB200, 0
Network 2 
LD     I0.0
S      M0.1, 1
END_ORGANIZATION_BLOCK
"""
    # 反向哨兵：UTF-8 + 裸 LF 文件（字节级）
    bad_bytes = "ORGANIZATION_BLOCK 程序块:OB1\nTITLE=测试\nBEGIN\nNetwork 1 \nLD     SM0.0\n=      Q0.0\nEND_ORGANIZATION_BLOCK\n".encode("utf-8")
    # 正向哨兵：GBK + CRLF 文件
    good_bytes = "ORGANIZATION_BLOCK 程序块:OB1\r\nTITLE=测试\r\nBEGIN\r\nNetwork 1 \r\nLD     SM0.0\r\n=      Q0.0\r\nEND_ORGANIZATION_BLOCK\r\n".encode("gbk")
    # 正向哨兵：CSCRE 独立成网络（系统手册 E.4 指令表与 SCRE 同级，2026-12-03 审计补）
    good_cscre = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     I0.0
LSCR   S0.0
Network 2 
LD     SM0.0
=      Q0.0
Network 3 
SCRE
Network 4 
CSCRE
END_ORGANIZATION_BLOCK
"""
    # 正向哨兵：DATA_BLOCK 块尾不得报"没有对应的块头"
    good_data_block = """DATA_BLOCK 数据:DB1
TITLE=test
BEGIN
VW0 100
END_DATA_BLOCK
"""
    # 反向哨兵：Q1.7 超出 SR20 的 8 个输出点（原始三处必错写法之三）
    bad_q17 = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     SM0.5
=      Q1.7
END_ORGANIZATION_BLOCK
"""
    # 正向哨兵：Q0.7 在 SR20 范围内
    good_q07 = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     SM0.5
=      Q0.7
END_ORGANIZATION_BLOCK
"""
    # 反向哨兵：MD100 超出 M 区 MB0~MB31（与型号无关）
    bad_md100 = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     SM0.0
MOVD   MD100, VD100
END_ORGANIZATION_BLOCK
"""
    # 正向哨兵：M30.0 在 M 区内
    good_m30 = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     I0.0
S      M30.0, 1
END_ORGANIZATION_BLOCK
"""
    # 型号边界哨兵（2026-12-03 用户指出 SR20/SR30/ST20/ST30 都常见，不能拘泥一种）
    # Q1.0：20 系列（12DI/8DO）不存在；30 系列（18DI/12DO，输出到 Q1.3）合法
    q10 = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     SM0.0
=      Q1.0
END_ORGANIZATION_BLOCK
"""
    # Q1.4：30 系列只有 12 个输出点，边界是 Q1.3，Q1.4 已越界
    q14 = q10.replace("Q1.0", "Q1.4")
    # 型号反推用：Q1.3 是 30 系列输出的边界（装得下）；
    # Q10.0 = 第 81 个输出点，超出全系列本体上限（SR60 只有 24 DO）。
    # 注意 q10 这个变量名指的是 Q1.0，别拿来当 Q10.0 用（本轮踩过）。
    q13_text = q10.replace("Q1.0", "Q1.3")
    q10_text = q10.replace("Q1.0", "Q10.0")
    # I2.1：30 系列输入 18 点（I0.0~I2.1）合法；20 系列只有 12 点（到 I1.3）
    i21 = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     I2.1
=      Q0.0
END_ORGANIZATION_BLOCK
"""

    # 正向哨兵：字符串比较 LDS= / LDS<> 是合法指令（系统手册 V2.8 §9.4.2）。
    # 2026-12-03 第三轮审计：上一轮按"导出件零出现"推断它不存在并删掉，是错的。
    good_strcmp = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LDS=   VB100, VB200
=      Q0.0
Network 2 
LDS<>  VB100, VB200
=      Q0.1
END_ORGANIZATION_BLOCK
"""
    # 反向哨兵：字符串只有 = 和 <> 两种运算符，LDS> 不存在
    bad_strcmp_gt = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LDS>   VB100, VB200
=      Q0.0
END_ORGANIZATION_BLOCK
"""
    # 正向哨兵：LDS 装载堆栈（与 LDS= 字符串比较是两条不同指令，别混）
    # **两种位置形态都要测**（2026-12-03 第四轮审计教训）：原用例前面有 LD，
    # 只覆盖了"分支内"，LDS 作首指令时仍被判"缺少 LD 起始"，而这个位置恰恰
    # 是用户实测出来的。只测一个位置的哨兵会漏掉按位置分支的判定逻辑。
    good_lds_stack = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     I0.0
LDS    3
=      Q0.0
END_ORGANIZATION_BLOCK
"""
    # 正向哨兵：LDS 作网络首指令（装载类，不依赖前置栈顶）
    good_lds_first = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LDS    5
=      Q0.0
END_ORGANIZATION_BLOCK
"""
    # 反向哨兵：LDS 必须带层号 n
    bad_lds_noarg = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LDS
=      Q0.0
END_ORGANIZATION_BLOCK
"""
    # 层号边界（手册 §9.1.4：N 为 BYTE 常数 0~31）——**上下界各测一端**，
    # 只测 31 会漏掉下界判错（比如写成 1~31 排除 0），只测 32 会漏掉负数。
    good_lds_0 = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LDS    0
=      Q0.0
END_ORGANIZATION_BLOCK
"""
    good_lds_31 = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LDS    31
=      Q0.0
END_ORGANIZATION_BLOCK
"""
    bad_lds_32 = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LDS    32
=      Q0.0
END_ORGANIZATION_BLOCK
"""
    bad_lds_neg = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LDS    -1
=      Q0.0
END_ORGANIZATION_BLOCK
"""
    bad_lds_var = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LDS    VB0
=      Q0.0
END_ORGANIZATION_BLOCK
"""
    # 第六轮 M1 回归哨兵：行尾 `//` 注释必须切掉再取层号。
    # 这一条是"按形态各测"——同一指令，带注释和不带注释结论必须一致。
    good_lds_comment = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LDS    5    //  第5层
=      Q0.0  //  输出
END_ORGANIZATION_BLOCK
"""
    # 反向配对：切注释后类型校验必须仍然生效，否则"切注释"会把变量也放过去
    bad_lds_var_comment = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LDS    VB0  //  层号
=      Q0.0
END_ORGANIZATION_BLOCK
"""
    # 正向：常数带正号。AWL 常数普遍带符号（`CTU C0, +10` 是模板写法），
    # 只认纯数字会把 `LDS +5` 误杀
    good_lds_plus = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LDS    +5
=      Q0.0
END_ORGANIZATION_BLOCK
"""
    # 正向哨兵：GERR（= GET_ERROR，系统手册 V2.8 §9.13.5，STL 写法 GERR ECODE）
    good_gerr = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     SM0.0
GERR   VW10
END_ORGANIZATION_BLOCK
"""
    # 反向哨兵：CALL 后面什么都不写（缺子程序编号）
    bad_call_empty = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     SM0.0
CALL
END_ORGANIZATION_BLOCK
"""
    # 正向哨兵：CALL SBR0 是合法的最短形态
    good_call_sbr = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     SM0.0
CALL   SBR0
END_ORGANIZATION_BLOCK
"""
    # 存疑助记符：DLED 只提示不判错（证据不足不下"不存在"结论）
    doubtful_dled = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     SM0.0
DLED   VB0
END_ORGANIZATION_BLOCK
"""
    # 反向哨兵：FNDT 不存在（官方表格指令只有 FND= / FND<> / FND< / FND>）
    bad_fndt = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     SM0.0
FNDT   VW0
=      Q0.0
END_ORGANIZATION_BLOCK
"""
    # 正向哨兵：RLB 是官方循环左移字节（系统手册 7.14），不能误杀
    good_rlb = """ORGANIZATION_BLOCK 程序块:OB1
TITLE=test
BEGIN
Network 1 
LD     SM0.0
RLB    VB0, 2
END_ORGANIZATION_BLOCK
"""

    cases = [
        ("good", good, True),
        ("two rungs", bad_two_rungs, False),
        ("NETR", bad_netr, False),
        ("FOR+NEXT", bad_for_next, False),
        ("S/R with +", bad_sr_plus, False),
        ("Tab indent", bad_tab, False),
        ("VAR decl Tab", good_var_tab, True),
        ("ALD merged rung", good_ald, True),
        ("lib call template", good_lib_call, True),
        ("fake lib call (Q 区)", bad_fake_lib_call, False),
        ("LD/=/LD/CTU", bad_ctu_two_rungs, False),
        ("CU mnemonic", bad_cu, False),
        ("LDNW=", bad_ldnw, False),
        ("no END block", bad_no_end, False),
        ("duplicate Network", bad_dup_net, False),
        ("PROGRAM_BLOCK", bad_program_block, False),
        ("comment Tab", good_comment_tab, True),
        ("TITLE Tab", good_title_tab, True),
        ("multi block restart", good_multi_block, True),
        ("handwritten net markers", bad_handwritten_net, False),
        ("PID 4 operands", bad_pid_arity, False),
        ("TON missing PV", bad_ton_arity, False),
        ("MOVW missing dest", bad_movw_arity, False),
        ("S missing count", bad_s_arity, False),
        ("correct PID/S arity", good_arity, True),
        ("CSCRE standalone", good_cscre, True),
        ("LDS= string compare", good_strcmp, True),
        ("LDS> invalid op", bad_strcmp_gt, False),
        ("LDS load stack", good_lds_stack, True),
        ("LDS as first op", good_lds_first, True),
        ("LDS without level", bad_lds_noarg, False),
        ("LDS level 0 (lower bound)", good_lds_0, True),
        ("LDS level 31 (upper bound)", good_lds_31, True),
        ("LDS level 32 (out of range)", bad_lds_32, False),
        ("LDS level -1 (negative)", bad_lds_neg, False),
        ("LDS level as variable", bad_lds_var, False),
        ("LDS with trailing comment", good_lds_comment, True),
        ("LDS variable with comment", bad_lds_var_comment, False),
        ("LDS level +5", good_lds_plus, True),
        ("GERR is real", good_gerr, True),
        ("CALL without SBR", bad_call_empty, False),
        ("CALL SBR0", good_call_sbr, True),
        ("FNDT not a mnemonic", bad_fndt, False),
        ("RLB is real", good_rlb, True),
    ]
    ok_all = True
    n_cases = 0          # 实际跑了多少条用例（文档口径哨兵要用它）
    for name, text, expected in cases:
        res = check(text)
        passed = res["valid"] == expected
        ok_all &= passed
        n_cases += 1
        print(f"[{'PASS' if passed else 'FAIL'}] {name}: valid={res['valid']} "
              f"(expected {expected}), nets={res['total']}")
        if res["valid"] != expected:
            for b in res["invalid"]:
                print(f"       net {b['network']}: {b['reason']}")

    # 存疑助记符：不判错，但必须出提示（"待核"不等于"不存在"，也不能静默通过）
    res = check(doubtful_dled)
    passed = res["valid"] is True and len(res["warnings"]) == 1
    ok_all &= passed
    n_cases += 1
    print(f"[{'PASS' if passed else 'FAIL'}] DLED 存疑只提示: valid={res['valid']}, "
          f"warnings={len(res['warnings'])} (expected True, 1)")

    # 地址范围（M 区与型号无关；I/Q 区按型号）
    for name, text, cpu, expected in [
        ("Q1.7 over SR20", bad_q17, "sr20", False),
        ("Q0.7 in SR20", good_q07, "sr20", True),
        ("Q1.7 ok on SR40", bad_q17, "sr40", True),
        ("MD100 over M area", bad_md100, None, False),
        ("M30.0 in M area", good_m30, None, True),
        # 20 系列 vs 30 系列边界
        ("Q1.0 over SR20", q10, "sr20", False),
        ("Q1.0 over ST20", q10, "st20", False),
        ("Q1.0 ok on SR30", q10, "sr30", True),
        ("Q1.0 ok on ST30", q10, "st30", True),
        ("Q1.4 over SR30", q14, "sr30", False),
        ("I2.1 ok on SR30", i21, "sr30", True),
        ("I2.1 over SR20", i21, "sr20", False),
        # 多型号取交集 / common 别名
        ("Q1.0 over sr20,sr30", q10, "sr20,sr30", False),
        ("Q1.0 over common", q10, "common", False),
        ("I2.1 over common", i21, "common", False),
        ("Q0.7 in common", good_q07, "common", True),
    ]:
        res = check(text, cpu=cpu)
        passed = res["valid"] == expected
        ok_all &= passed
        n_cases += 1
        print(f"[{'PASS' if passed else 'FAIL'}] {name}: valid={res['valid']} "
              f"(expected {expected}), nets={res['total']}")
        if not passed:
            for b in res["invalid"]:
                print(f"       net {b['network']}: {b['reason']}")

    # 型号反推（2026-12-04）：不传 --cpu 时必须算出"这份程序最低需要哪款"，
    # 而不是当成"没查"。正反成对：装得下的要列出、装不下的要判空。
    for name, text, want_in, want_out in [
        ("反推 Q1.3 兼容 SR30 及以上", q13_text, "sr30", "sr20"),
        ("反推 Q10.0 超出全系列",     q10_text, None,   "sr60"),
    ]:
        res = check(text, cpu=None)
        comp = res.get("compat")
        if want_in:
            passed = bool(comp) and want_in in comp and want_out not in comp
            detail = f"compat={comp}"
        else:
            passed = comp == []
            detail = f"compat={comp}（应为空，超出全系列本体）"
        ok_all &= passed
        n_cases += 1
        print(f"[{'PASS' if passed else 'FAIL'}] {name}: {detail}")

    # DATA_BLOCK：结构检查必须认这个块类型，不能报"没有对应的块头"
    res = check(good_data_block)
    reasons = " ".join(b["reason"] for b in res["invalid"])
    passed = "没有对应的块头" not in reasons and "数据块" in reasons
    ok_all &= passed
    n_cases += 1
    print(f"[{'PASS' if passed else 'FAIL'}] DATA_BLOCK 不误判块尾: nets={res['total']} "
          f"reasons={reasons[:60]}")

    # --skip-style：S/R 带 + 属风格项，跳过即通过
    res = check(bad_sr_plus, skip_style=True)
    passed = res["valid"] is True
    ok_all &= passed
    n_cases += 1
    print(f"[{'PASS' if passed else 'FAIL'}] skip-style 放行 S/R 带 +: valid={res['valid']}")

    for name, raw, expected in [
        ("GBK+CRLF bytes", good_bytes, True),
        ("UTF-8+LF bytes", bad_bytes, False),
    ]:
        probs = check_bytes(raw)
        passed = (not probs) == expected
        ok_all &= passed
        n_cases += 1
        print(f"[{'PASS' if passed else 'FAIL'}] {name}: problems={probs} "
              f"(expected {'no problem' if expected else 'problem'})")

    # I/O 反查（2026-12-04，思路借鉴 ioList 的 used/unused 过滤）
    io_src = ("ORGANIZATION_BLOCK 测试:OB1\nTITLE=t\nBEGIN\n"
              "Network 1 \n"
              "//  注释里写 I7.7 不算\n"
              "LD     I0.0\n"
              "=      Q0.1\n"
              "Network 2 \n"
              "LD     I0.0\n"
              "MOVW   AIW16, VW0\n"
              "=      Q0.2\n"
              "END_ORGANIZATION_BLOCK\n")
    u = _io_usage(io_src)
    for name, passed, detail in [
        ("I/O 反查：I0.0 出现在网络 1、2", u.get("I0.0") == [1, 2], str(u.get("I0.0"))),
        ("I/O 反查：注释里的 I7.7 不算", "I7.7" not in u, str(sorted(u))),
        ("I/O 反查：AIW16 单独成项，不被拆成 I 位",
         "AIW16" in u and "I16.0" not in u, str(sorted(u))),
    ]:
        ok_all &= passed
        n_cases += 1
        print(f"[{'PASS' if passed else 'FAIL'}] {name}"
              + ("" if passed else f"  detail={detail}"))

    # 文档口径哨兵（第六轮 M6，第七轮 F1 补零值自测）。
    # 口径约定：文档里的"N 条"只数**程序用例**（n_cases），不数文档口径自检
    # 本身——否则每加一条文档检查都要改一次文档数字，又回到"多处同步"。
    ok_all &= _doc_metrics(n_cases)
    return 0 if ok_all else 1


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    if args[0] == "--self-test":
        return self_test()

    skip_encoding = "--skip-encoding" in args
    skip_style = "--skip-style" in args
    show_io = "--io-usage" in args
    cpu = None
    for a in args:
        if a.startswith("--cpu="):
            cpu = a.split("=", 1)[1].strip().lower()
    if cpu:
        label, _, _ = _parse_cpu(cpu)
        if label == "?":
            print(f"未知型号 --cpu={cpu}\n"
                  f"  可选单型号：{', '.join(sorted(_CPU_IO))}\n"
                  f"  可选多型号：--cpu=sr20,sr30（取交集，最紧的为准）\n"
                  f"  常见四型号交集：--cpu=common（= SR20/ST20/SR30/ST30 取最紧，12DI/8DO）")
            return 2
    args = [a for a in args
            if a not in ("--skip-encoding", "--skip-style", "--io-usage")
            and not a.startswith("--cpu=")]

    failed = False
    for path in args:
        res = check_file(path, skip_encoding=skip_encoding, cpu=cpu,
                         skip_style=skip_style)
        print(f"=== {path} ===")
        label, _, _ = _parse_cpu(cpu)
        print(f"网络数: {res['total']}  无效: {res['invalid_count']}  "
              f"结论: {'PASS' if res['valid'] else 'FAIL'}"
              + (f"  (型号 {label})" if label else "  (型号未指定：按程序实际用量反推兼容型号)"))
        if not cpu:
            mi, mq = res.get("io_extent", (-1, -1))
            il, ql = _extent_label(mi, mq)
            comp = res.get("compat") or []
            if comp:
                print(f"  I/Q 最大用到 {il} / {ql} → 本体兼容：{', '.join(x.upper() for x in comp)}")
            elif mi >= 0 or mq >= 0:
                print(f"  I/Q 最大用到 {il} / {ql} → 超出全系列本体点数"
                      f"（最大 SR60/ST60 = 36DI/24DO），必须挂 EM 扩展模块或改设计")
        for b in res["invalid"]:
            comment = f"  [{b['comment']}]" if b["comment"] else ""
            print(f"  Network {b['network']}: {b['reason']}{comment}")
        for w in res.get("warnings", []):
            print(f"  [提示] Network {w['network']}: {w['text']}")
        if show_io:
            try:
                with open(path, encoding="gbk", errors="replace") as f:
                    text = f.read()
            except OSError as e:
                print(f"  --- 实际用到的 I/O：读文件失败 {e} ---")
                text = ""
            if text:
                _print_io_usage(_io_usage(text))
        if not res["valid"]:
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
