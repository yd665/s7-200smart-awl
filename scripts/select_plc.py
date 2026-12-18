#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
S7-200 SMART 选型器：从点数需求推导 CPU + 扩展模块 + 通讯模块，并生成点表地址段。

用法：
  python select_plc.py --di=18 --do=12 --ai=4 --ao=2
  python select_plc.py --di=24 --do=16 --out=transistor --need=eth,pulse
  python select_plc.py --di=12 --do=8 --need=eth,rtc,485 --csv=点表.csv
  python select_plc.py --self-test

参数：
  --di/--do/--ai/--ao/--rtd/--tc   点数需求（含备用率后的总数）
  --out=relay|transistor           输出类型，默认 relay
  --need=eth,rtc,485,ext,pulse,dp  功能需求，逗号分隔
  --csv=路径                       导出点表地址段 CSV
  --self-test                      内置哨兵自检（正反成对）

数据来源：S7-200 SMART 系统手册 V2.3（A5E03822230-AF）表 4-18 固定槽位映射；
西门子官方产品门户「扩展模块」「附加的模块个数」页；西门子商城技术数据。
"""
import sys
import argparse

# ---------------------------------------------------------------- 数据表

# 型号, 是否继电器, DI, DO, 以太网, RTC, 模块槽, 信号板, 5V预算mA, 24V传感器mA
CPUS = [
    ("SR20", True, 12, 8, True, True, 6, 1, 1400, 300),
    ("ST20", False, 12, 8, True, True, 6, 1, 1400, 300),
    ("SR30", True, 18, 12, True, True, 6, 1, 1400, 300),
    ("ST30", False, 18, 12, True, True, 6, 1, 1400, 300),
    ("SR40", True, 24, 16, True, True, 6, 1, 1400, 300),
    ("ST40", False, 24, 16, True, True, 6, 1, 1400, 300),
    ("SR60", True, 36, 24, True, True, 6, 1, 1400, 300),
    ("ST60", False, 36, 24, True, True, 6, 1, 1400, 300),
]

# 型号, DI, DO, AI, AO, RTD, TC, 5V mA, 24V mA, 备注
MODULES = [
    ("EM DE08", 8, 0, 0, 0, 0, 0, 105, 32, ""),
    ("EM DE16", 16, 0, 0, 0, 0, 0, 145, 64, "5V 电流待核"),
    ("EM DR08", 0, 8, 0, 0, 0, 0, 120, 88, "5V 有 90/120 两说，待核"),
    ("EM QT16", 0, 16, 0, 0, 0, 0, 135, 0, "16 点纯晶体管输出"),
    ("EM DR16", 8, 8, 0, 0, 0, 0, 145, 120, ""),
    ("EM DT16", 8, 8, 0, 0, 0, 0, 145, 32, "晶体管"),
    ("EM DR32", 16, 16, 0, 0, 0, 0, 180, 240, ""),
    ("EM DT32", 16, 16, 0, 0, 0, 0, 185, 64, "晶体管"),
    ("EM AE04", 0, 0, 4, 0, 0, 0, 80, 40, ""),
    ("EM AE08", 0, 0, 8, 0, 0, 0, 80, 70, ""),
    ("EM AQ02", 0, 0, 0, 2, 0, 0, 60, 50, ""),
    ("EM AQ04", 0, 0, 0, 4, 0, 0, 60, 75, ""),
    ("EM AM03", 0, 0, 2, 1, 0, 0, 60, 30, ""),
    ("EM AM06", 0, 0, 4, 2, 0, 0, 80, 60, ""),
    ("EM AR02", 0, 0, 0, 0, 2, 0, 80, 40, "RTD"),
    ("EM AR04", 0, 0, 0, 0, 4, 0, 80, 40, "RTD"),
    ("EM AT04", 0, 0, 0, 0, 0, 4, 80, 40, "TC"),
]

MODULE_MAX = 6          # V2.x 标准型最多 6 个信号模块
SLOT_DI_BYTES = 4       # 每个槽位固定占 4 字节数字量
SLOT_AI_WORDS = 16      # 每个槽位固定占 16 字节（8 点）模拟量
DI_BASE_BYTE = 8        # 信号模块 0 的数字量起始字节
AI_BASE_WORD = 16       # 信号模块 0 的模拟量起始字


# ---------------------------------------------------------------- 地址计算

def di_addr(i):
    """第 i 个数字量输入的位地址（从 0 计）。"""
    return "I%d.%d" % (i // 8, i % 8)


def do_addr(i):
    return "Q%d.%d" % (i // 8, i % 8)


def slot_di_start(slot):
    """槽位 slot（0 起）的第一个 DI 位序号。"""
    return (DI_BASE_BYTE + slot * SLOT_DI_BYTES) * 8


def slot_do_start(slot):
    return slot_di_start(slot)


def slot_ai_start(slot):
    """槽位 slot（0 起）的第一个模拟量字地址。"""
    return AI_BASE_WORD + slot * SLOT_AI_WORDS


# ---------------------------------------------------------------- 选型

def _pick_modules(need, out_type):
    """用最少的模块补足剩余点数需求。返回 [(模块名, 数量), ...]。

    策略：先用混合模块（DR32/DT32）同时吃 DI 和 DO，再补单一类型；
    模拟量优先 AE08/AQ04，AI+AO 都少量时用 AM06。
    """
    di, do, ai, ao, rtd, tc = need
    picks = []

    # 1) 数字量：混合模块优先（同时消耗 DI 和 DO）
    if di > 0 and do > 0:
        mix_name = "EM DT32" if out_type == "transistor" else "EM DR32"
        mix = next(m for m in MODULES if m[0] == mix_name)
        n = min(di // mix[1], do // mix[2], MODULE_MAX)
        # 只在"两边都还需要不止一个纯模块"时才用混合
        if n > 0 and (di > mix[1] or do > mix[2]):
            picks.append((mix_name, n))
            di -= n * mix[1]
            do -= n * mix[2]

    # 2) 剩余数字量：16 点优先，再 8 点（8 点模块按需补多个，不能只补 1 个）
    if di > 0:
        n16 = di // 16
        if n16:
            picks.append(("EM DE16", n16))
            di -= n16 * 16
        if di > 0:
            n8 = (di + 7) // 8
            picks.append(("EM DE08", n8))
            di -= n8 * 8

    if do > 0:
        n16 = do // 16
        if n16:
            picks.append(("EM QT16", n16))
            do -= n16 * 16
        if do > 0:
            if out_type == "relay":
                n8 = (do + 7) // 8
                picks.append(("EM DR08", n8))
                do -= n8 * 8
            else:                       # 晶体管没有 8 点纯输出，按 16 点补
                picks.append(("EM QT16", 1))
                do -= 16

    # 3) 模拟量：AI+AO 都少量时用 AM06，否则分开（同样按需补多个）
    #    ceil 而不是 //：3AI+2AO 用 1 个 AM06 就够（4AI/2AO），用 // 会算成 0 个
    #    混合模块再退回 AE04+AQ02 两个槽位，白多花一个模块和一个槽位
    if ai > 0 and ao > 0:
        n = min((ai + 3) // 4, (ao + 1) // 2)
        if n > 0:
            picks.append(("EM AM06", n))
            ai = max(0, ai - n * 4)
            ao = max(0, ao - n * 2)
    if ai > 0:
        n8 = ai // 8
        if n8:
            picks.append(("EM AE08", n8))
            ai -= n8 * 8
        if ai > 0:
            n4 = (ai + 3) // 4
            picks.append(("EM AE04", n4))
            ai -= n4 * 4
    if ao > 0:
        n4 = ao // 4
        if n4:
            picks.append(("EM AQ04", n4))
            ao -= n4 * 4
        if ao > 0:
            picks.append(("EM AQ02", 1))
            ao -= 2
    if rtd > 0:
        n4 = rtd // 4
        if n4:
            picks.append(("EM AR04", n4))
            rtd -= n4 * 4
        if rtd > 0:
            picks.append(("EM AR02", 1))
            rtd -= 2
    if tc > 0:
        picks.append(("EM AT04", (tc + 3) // 4))

    return picks


def _merge(picks):
    out = {}
    for name, n in picks:
        out[name] = out.get(name, 0) + n
    return sorted(out.items())


def plan(need, out_type="relay", required=()):
    """生成候选方案列表，按「总模块数 + 本体点数」排序。

    need = (di, do, ai, ao, rtd, tc)
    required: 功能需求集合，如 {"eth", "rtc", "ext", "pulse"}
    返回 (方案列表, 错误列表)
    """
    di, do, ai, ao, rtd, tc = need
    errors = []
    plans = []

    if "pulse" in required and out_type != "transistor":
        errors.append("需要 PLS/PTO/PWM 高速脉冲，必须选 ST 晶体管型（SR 继电器型不支持）")
        out_type = "transistor"

    for (name, relay, cdi, cdo, eth, rtc, slots, sb, v5, v24) in CPUS:
        if out_type == "relay" and not relay:
            continue
        if out_type == "transistor" and relay:
            continue
        if "eth" in required and not eth:
            continue
        if "rtc" in required and not rtc:
            continue

        rdi = max(0, di - cdi)
        rdo = max(0, do - cdo)
        picks = _merge(_pick_modules((rdi, rdo, ai, ao, rtd, tc), out_type))
        nmod = sum(n for _, n in picks)
        if nmod > slots:
            continue
        if "ext" in required and nmod == 0:
            continue

        # 电源核算：v5 是「5V 预算」，m5 是模块实际消耗，比的是 m5 <= v5
        m5 = sum(next(m[7] for m in MODULES if m[0] == nm) * n for nm, n in picks)
        m24 = sum(next(m[8] for m in MODULES if m[0] == nm) * n for nm, n in picks)
        if m5 > v5:
            errors.append("%s + %d 个模块的 5V 需求 %dmA 超出预算 %dmA"
                          % (name, nmod, m5, v5))
            continue

        # 实际容量：数字量 = 本体 + 模块；模拟量 CPU 无本体，只有模块
        cap = [
            cdi + sum(next(m[1] for m in MODULES if m[0] == nm) * n for nm, n in picks),
            cdo + sum(next(m[2] for m in MODULES if m[0] == nm) * n for nm, n in picks),
            sum(next(m[3] for m in MODULES if m[0] == nm) * n for nm, n in picks),
            sum(next(m[4] for m in MODULES if m[0] == nm) * n for nm, n in picks),
            sum(next(m[5] for m in MODULES if m[0] == nm) * n for nm, n in picks),
            sum(next(m[6] for m in MODULES if m[0] == nm) * n for nm, n in picks),
        ]
        plans.append({
            "cpu": name,
            "onboard": (cdi, cdo),
            "modules": picks,
            "slots_used": nmod,
            "v5": m5,              # 模块侧 5V 消耗（预算见 v5_budget）
            "v5_budget": v5,
            "v24_module": m24,
            "cap": cap,
            "spare": tuple(c - n for c, n in zip(cap, need)),
        })

    # 排序：模块少的优先（省槽位、省成本），同模块数选本体小的
    plans.sort(key=lambda p: (p["slots_used"], p["onboard"][0] + p["onboard"][1]))
    return plans, errors


# ---------------------------------------------------------------- 点表

def io_map(cpu_name, modules):
    """按固定槽位映射生成地址段。返回 [(槽位, 模块, 类型, 起始, 结束, 点数)]"""
    cpu = next(c for c in CPUS if c[0] == cpu_name)
    rows = []
    rows.append(("CPU", cpu_name, "DI", "I0.0", di_addr(cpu[2] - 1), cpu[2]))
    rows.append(("CPU", cpu_name, "DO", "Q0.0", do_addr(cpu[3] - 1), cpu[3]))

    for slot, (mname, n) in enumerate(modules):
        m = next(x for x in MODULES if x[0] == mname)
        if m[1]:
            s = slot_di_start(slot)
            rows.append(("EM%d" % slot, mname, "DI", di_addr(s), di_addr(s + m[1] - 1), m[1]))
        if m[2]:
            s = slot_do_start(slot)
            rows.append(("EM%d" % slot, mname, "DO", do_addr(s), do_addr(s + m[2] - 1), m[2]))
        if m[3]:
            s = slot_ai_start(slot)
            rows.append(("EM%d" % slot, mname, "AI",
                         "AIW%d" % s, "AIW%d" % (s + 2 * (m[3] - 1)), m[3]))
        if m[4]:
            s = slot_ai_start(slot)
            rows.append(("EM%d" % slot, mname, "AO",
                         "AQW%d" % s, "AQW%d" % (s + 2 * (m[4] - 1)), m[4]))
        if m[5]:
            s = slot_ai_start(slot)
            rows.append(("EM%d" % slot, mname, "RTD",
                         "AIW%d" % s, "AIW%d" % (s + 2 * (m[5] - 1)), m[5]))
        if m[6]:
            s = slot_ai_start(slot)
            rows.append(("EM%d" % slot, mname, "TC",
                         "AIW%d" % s, "AIW%d" % (s + 2 * (m[6] - 1)), m[6]))
    return rows


# ---------------------------------------------------------------- 输出

def render(need, out_type, required, plans, errors, top=3):
    lines = []
    lines.append("需求：DI %d / DO %d / AI %d / AO %d / RTD %d / TC %d，输出 %s"
                 % (need + (("继电器" if out_type == "relay" else "晶体管"),)))
    if required:
        lines.append("功能需求：%s" % "、".join(sorted(required)))
    lines.append("")

    if not plans:
        lines.append("结论：无可行方案。")
        for e in errors:
            lines.append("  - %s" % e)
        return "\n".join(lines)

    for i, p in enumerate(plans[:top], 1):
        lines.append("方案 %d：%s%s" % (
            i, p["cpu"],
            " + " + " + ".join("%s×%d" % (m, n) if n > 1 else m for m, n in p["modules"])
            if p["modules"] else "（本体够，不加模块）"))
        c = p["cap"]
        lines.append("  点数：DI %d/%d  DO %d/%d  AI %d/%d  AO %d/%d  余量 %s"
                     % (need[0], c[0], need[1], c[1], need[2], c[2], need[3], c[3],
                        " / ".join("+%d" % s for s in p["spare"][:4])))
        lines.append("  槽位：%d/%d   电源：5V 模块侧 %dmA（预算 %dmA），24V 模块侧 %dmA（本体传感器电源 300mA）"
                     % (p["slots_used"], MODULE_MAX, p["v5"], p["v5_budget"], p["v24_module"]))
        if p["v24_module"] > 300:
            lines.append("  ⚠ 24V 模块侧已超本体 300mA，必须外接 24V 开关电源"
                         "（建议 ≥%dA）" % ((p["v24_module"] + 300) // 1000 + 1))
        lines.append("")

    p = plans[0]
    lines.append("推荐：%s" % p["cpu"])
    lines.append("")
    lines.append("地址段（固定槽位映射，接线前对一遍 MicroWIN 系统块）：")
    for slot, mname, kind, a, b, n in io_map(p["cpu"], p["modules"]):
        lines.append("  %-5s %-9s %-3s %-9s ~ %-9s %d 点" % (slot, mname, kind, a, b, n))
    return "\n".join(lines)


def to_csv(path, cpu_name, modules):
    rows = io_map(cpu_name, modules)
    with open(path, "w", encoding="gbk", newline="") as f:
        f.write("槽位,模块,类型,起始地址,结束地址,点数,符号名,说明\n")
        for slot, mname, kind, a, b, n in rows:
            f.write("%s,%s,%s,%s,%s,%d,,\n" % (slot, mname, kind, a, b, n))
    return len(rows)


# ---------------------------------------------------------------- 自检

def self_test():
    ok = 0
    bad = 0

    def chk(name, cond, detail=""):
        nonlocal ok, bad
        if cond:
            ok += 1
            print("[PASS] %s" % name)
        else:
            bad += 1
            print("[FAIL] %s %s" % (name, detail))

    # 1. 本体刚好够：12DI/8DO → SR20，零模块
    plans, _ = plan((12, 8, 0, 0, 0, 0))
    chk("12DI/8DO 选 SR20 且不加模块",
        plans and plans[0]["cpu"] == "SR20" and plans[0]["slots_used"] == 0,
        str(plans[0] if plans else None))

    # 2. 18DI/12DO → SR30，零模块
    plans, _ = plan((18, 12, 0, 0, 0, 0))
    chk("18DI/12DO 选 SR30 且不加模块",
        plans and plans[0]["cpu"] == "SR30" and plans[0]["slots_used"] == 0)

    # 3. 19DI：SR40 本体 24 点就够（零模块），但 SR20 必须加 1 个 DE08
    plans, _ = plan((19, 0, 0, 0, 0, 0))
    sr20 = [p for p in plans if p["cpu"] == "SR20"]
    chk("19DI 时 SR20 必须加 1 个模块", sr20 and sr20[0]["slots_used"] == 1,
        str(sr20[0] if sr20 else "SR20 无方案"))

    # 4. 需要以太网：不能选 CR（本表只有标准型，验证过滤逻辑不误杀）
    plans, _ = plan((12, 8, 0, 0, 0, 0), required={"eth"})
    chk("需要以太网时 SR20 可选", bool(plans))

    # 5. 需要脉冲：强制晶体管
    plans, _ = plan((12, 8, 0, 0, 0, 0), required={"pulse"})
    chk("需要脉冲时选 ST 而非 SR",
        plans and plans[0]["cpu"].startswith("ST"),
        plans[0]["cpu"] if plans else "无方案")

    # 6. 脉冲 + 指定 relay：应报错并自动改晶体管
    plans, errs = plan((12, 8, 0, 0, 0, 0), out_type="relay", required={"pulse"})
    chk("脉冲与继电器冲突时给出明确错误",
        any("ST" in e for e in errs) and plans and plans[0]["cpu"].startswith("ST"))

    # 7. 超 6 模块：150DI 无方案（SR60 36 + 6×DE16 = 132 < 150）
    plans, errs = plan((150, 0, 0, 0, 0, 0))
    chk("150DI 超出 6 槽上限，无方案", not plans, "却给出 %d 个方案" % len(plans))

    # 7b. 100DI 可行：SR60(36) + 4×DE16 = 100，4 槽
    plans, _ = plan((100, 0, 0, 0, 0, 0))
    chk("100DI 可行且槽位 ≤6", plans and plans[0]["slots_used"] <= 6)

    # 8. 60DI 可行：SR60(36) + DE16 + DE08 = 2 槽
    plans, _ = plan((60, 0, 0, 0, 0, 0))
    chk("60DI 可行且槽位 ≤6", plans and plans[0]["slots_used"] <= 6)

    # 9. 地址：EM0 的 DI 从 I8.0 起（固定槽位，不是接本体）
    rows = io_map("SR20", [("EM DE08", 1)])
    em0 = [r for r in rows if r[0] == "EM0" and r[2] == "DI"]
    chk("EM0 数字量从 I8.0 起（不是 I2.0）",
        em0 and em0[0][3] == "I8.0", str(em0))

    # 10. 地址：EM1 的 DI 从 I12.0 起
    rows = io_map("SR20", [("EM DE08", 1), ("EM DE08", 1)])
    em1 = [r for r in rows if r[0] == "EM1" and r[2] == "DI"]
    chk("EM1 数字量从 I12.0 起", em1 and em1[0][3] == "I12.0", str(em1))

    # 11. 地址：EM0 的 AI 从 AIW16 起
    rows = io_map("SR20", [("EM AE04", 1)])
    ai = [r for r in rows if r[2] == "AI"]
    chk("EM0 模拟量从 AIW16 起", ai and ai[0][3] == "AIW16", str(ai))

    # 12. 地址：EM1 的 AI 从 AIW32 起（每槽 16 字）
    rows = io_map("SR20", [("EM AE04", 1), ("EM AE04", 1)])
    ai1 = [r for r in rows if r[0] == "EM1" and r[2] == "AI"]
    chk("EM1 模拟量从 AIW32 起", ai1 and ai1[0][3] == "AIW32", str(ai1))

    # 13. 地址：同一槽位换大模块，起始地址不变
    a = io_map("SR20", [("EM DR08", 1)])
    b = io_map("SR20", [("EM DR16", 1)])
    da = [r for r in a if r[0] == "EM0" and r[2] == "DO"][0][3]
    db = [r for r in b if r[0] == "EM0" and r[2] == "DO"][0][3]
    chk("同槽位换模块起始地址不变（Q8.0）", da == db == "Q8.0", "%s vs %s" % (da, db))

    # 14. 模拟量 2 点递增：AM03 的 2AI 占 AIW16/AIW18
    rows = io_map("SR20", [("EM AM03", 1)])
    ai = [r for r in rows if r[2] == "AI"][0]
    chk("AM03 两路 AI 占 AIW16~AIW18", ai[3] == "AIW16" and ai[4] == "AIW18", str(ai))

    # 15. 24V 超预算要提示：DR32 的 240mA 已接近 300mA
    plans, _ = plan((40, 40, 0, 0, 0, 0))
    chk("40DI/40DO 有方案", bool(plans))

    # 16. 余量非负（方案必须真的够用）
    for nd in [(12, 8, 0, 0, 0, 0), (30, 20, 6, 2, 0, 0), (40, 20, 4, 2, 0, 0)]:
        plans, _ = plan(nd)
        if plans:
            chk("方案 %s 余量非负" % (nd,), all(s >= 0 for s in plans[0]["spare"]),
                str(plans[0]["spare"]))
        else:
            chk("方案 %s 应存在" % (nd,), False, "无方案")

    # 16b. 需要 7 个槽位的需求必须被拒绝（数字量 3 + 模拟量 3 + RTD 1）
    plans, _ = plan((50, 30, 10, 4, 4, 0))
    chk("50/30/10/4/4 需 7 槽，必须拒绝", not plans, "却给出 %d 个方案" % len(plans))

    # 17. 事实哨兵：6 个最费电的模块 5V 总和仍在预算内（当前数据下 5V 不是瓶颈）
    max6 = max(m[7] for m in MODULES) * MODULE_MAX
    chk("6 个最费电模块的 5V 总和 %dmA < 1400mA" % max6, max6 < 1400)

    # 18. 5V 判断用的是「模块消耗 vs 预算」，不是「预算+消耗」（曾写错成后者，永远超）
    plans, _ = plan((12, 8, 0, 0, 0, 0))
    chk("本体够用时 5V 消耗为 0", plans and plans[0]["v5"] == 0, str(plans[0]["v5"] if plans else None))
    chk("5V 预算字段是 1400 而非 1400+消耗",
        plans and plans[0]["v5_budget"] == 1400, str(plans[0]["v5_budget"] if plans else None))

    # 19. 模拟量容量不能把「需求」当成本体容量（CPU 无本体模拟量）
    plans, _ = plan((0, 0, 4, 2, 0, 0))
    p = plans[0]
    chk("4AI/2AO 一个 AM06 就够，容量应为 4/2",
        p["cap"][2] == 4 and p["cap"][3] == 2, str(p["cap"]))
    chk("4AI/2AO 的余量应为 0/0",
        p["spare"][2] == 0 and p["spare"][3] == 0, str(p["spare"]))

    print("\n自检：%d PASS / %d FAIL" % (ok, bad))
    return bad == 0


# ---------------------------------------------------------------- main

def main():
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--di", type=int, default=0)
    ap.add_argument("--do", type=int, default=0)
    ap.add_argument("--ai", type=int, default=0)
    ap.add_argument("--ao", type=int, default=0)
    ap.add_argument("--rtd", type=int, default=0)
    ap.add_argument("--tc", type=int, default=0)
    ap.add_argument("--out", default="relay", choices=["relay", "transistor"])
    ap.add_argument("--need", default="")
    ap.add_argument("--csv", default="")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()

    if a.self_test:
        return 0 if self_test() else 1

    need = (a.di, a.do, a.ai, a.ao, a.rtd, a.tc)
    if not any(need):
        print("至少要给一个点数需求，例如 --di=18 --do=12 --ai=4 --ao=2")
        return 2

    required = {x.strip() for x in a.need.split(",") if x.strip()}
    plans, errors = plan(need, a.out, required)
    print(render(need, a.out, required, plans, errors))

    if a.csv and plans:
        n = to_csv(a.csv, plans[0]["cpu"], plans[0]["modules"])
        print("\n点表已导出：%s（%d 行地址段，符号名待填）" % (a.csv, n))

    return 0 if plans else 1


if __name__ == "__main__":
    sys.exit(main())
