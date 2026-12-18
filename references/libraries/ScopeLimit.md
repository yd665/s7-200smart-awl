# ScopeLimit — 输出范围限制（4 种数据类型）
- 文件：`输出范围限制\02_输出范围限制\ScopeLimit.smartlib`（3022 B → 解压 34779 B）
- 示例：`ScopeLimit.smart`（10586 B）
- POU【已提取】：`ScopeLimitReal`、`ScopeLimitDint`、`ScopeLimitInt`、`ScopeLimitByte`
- 引脚名【已提取】：`ISH`（上限）、`ISL`（下限）、`Input`、`Output`
- 内部指令【已提取】：`MOV_R`×4、`MOV_DW`×4、`MOV_W`×4、`MOV_B`×4（各数据类型一套）
- 中文注释：均为默认 "程序段注释"
- 用途【PDF·p9】：输入≤下限输出下限；输入≥上限输出上限；之间输出等于输入。4 个块适配 4 种数据类型。

**引脚表【PDF·p9】**（以下为 Real 块，其余三块 `Input`/`ISH`/`ISL`/`Output` 类型分别换成 DINT / INT / BYTE）：
| 引脚 | 方向 | 类型 | 说明 |
|---|---|---|---|
| EN | — | BOOL | 使能，用 SM0.0 |
| Input | IN | REAL | 输入值 |
| ISH | IN | REAL | 输入值上限 |
| ISL | IN | REAL | 输入值下限 |
| Output | OUT | REAL | 限幅结果 |

**CALL 真值【已证实·用户导出 2026-12-02】**：`F:\WorkBuddy\西门子编程\200Smart\SMART基本库（LBC）的使用.awl` 原文：

> **⚠️ 非完整网络，按 Network 拆开再用**——下面这段是"调用形态摘录"，不是能直接导入的完整网络。原文里每组 `LD`+`CALL` 各自在自己的 `Network N` 里，这里为了对照参数顺序把四组并排贴出来了。抄进工程时**一组一个 Network**（`Network N ` 行尾带空格），否则检查器会按"包含 4 条独立逻辑行"报错，MicroWIN 里整网变无效程序段。

```
//  ⚠ 示意骨架：非完整网络，按 Network 拆开、补 Network N 行后再用（本行是标注，原文没有）
LD     SM0.0
CALL   SBR102, VD0, VD4, VD8, VD12
LD     SM0.0
CALL   SBR103, VD20, VD24, VD28, VD32
LD     SM0.0
CALL   SBR104, VW40, VW42, VW44, VW46
LD     SM0.0
CALL   SBR105, VB60, VB61, VB62, VB63
```

4 个参数顺序 = `Input, ISH, ISL, Output`（`VAR_INPUT` → `VAR_IN_OUT` → `VAR_OUTPUT`）；EN 不写在参数表里，由 `LD SM0.0` 作使能条件。SBR 编号映射（**仅限该样本工程**）：`Real=SBR102 / Dint=SBR103 / Int=SBR104 / Byte=SBR105`。量程转换样本里 `ScopeLimitReal=SBR4`，证明 SBR 编号按工程变化，禁止跨工程套用。
