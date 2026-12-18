# FlowCompensation — 温压补偿
- 文件：`温压补偿\11_温压补偿\FlowCompensation.smartlib`（2792 B → 解压 20938 B）
- 示例：`FlowCompensation.smart`（10856 B）
- POU【已提取】：`FlowCompensation`
- 引脚名【AWL 真值 2026-12-02】：`Flow`、`Press`、`PressD`、`Temperature`、`TemperD`、`FlowOut`；中间变量 `tempP`/`tempPd`/`tempPp`/`tempT`/`tempTd`/`tempTp`/`tempPT`/`tempSPT`。PDF 写 `Temp`/`TempD`，与 AWL 不同，见下方差异提醒。
- 中文注释原文【已提取】："补偿前流量" / "实测压力kPa" / "设计压力kPa" / "补偿后流量"
- 内部指令【已提取】：`ADD_R`×4、`DIV_R`×2、`MUL_R`×2
- 用途【PDF·p39】：气体温压补偿，标准参比条件绝对压力 101.325 kPa、温度 20℃。

**引脚表【PDF·p39~p40】**：
| 引脚 | 方向 | 类型 | 说明 |
|---|---|---|---|
| EN | — | BOOL | 使能，用 SM0.0 |
| Flow | IN | REAL | 补偿前流量 |
| Press | IN | REAL | 实测压力 kPa |
| PressD | IN | REAL | 设计压力 kPa |
| Temp | IN | REAL | 实测温度 ℃ |
| TempD | IN | REAL | 设计温度 ℃ |
| FlowOut | OUT | REAL | 补偿后流量 |

**公式【PDF·p39】**：`F = F0 × √((P+P0)/(Pb+P0) × (Tb+T0)/(T+T0))`；F 补偿后流量、F0 补偿前、P 实测压力、Pb 设计压力、T 实测温度、Tb 设计温度、T0 标准参比温度(K)。

**差异提醒**：PDF 引脚表写 `Temp`/`TempD`，但用户 2026-12-02 导出的 AWL 真值里变量名是 `Temperature`/`TemperD`。AWL 调用按位置传参，变量名不同不影响调用顺序；写说明/符号时以 AWL 真值为准，PDF 只作参考。

**AWL 真值【已证实·用户导出 2026-12-02】**：`F:\WorkBuddy\西门子编程\200Smart\温压补偿.awl` 导出了库子程序本体（未加密），块头 `SUBROUTINE_BLOCK FlowCompensation:SBR0`，2 个 Network 完整实现公式。这是首个拿到**库内部 AWL 源码**的样本，证明"二进制 .smartlib 读不到源码"不等于"导出 AWL 看不到源码"。该样本没有 OB1 CALL，所以 `SBR0` 只在该导出工程内成立；换工程仍要查当前 `SUBROUTINE_BLOCK FlowCompensation:SBRn`。6 个参数顺序按变量声明：`Flow, Press, PressD, Temperature, TemperD, FlowOut`。
