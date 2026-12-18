# ProcessScaling — 量程转换（LBC 基本库）
- 文件：`量程转换\05_量程转换\ProcessScaling.smartlib`（8239 B → 解压 101987 B）
- 示例：`ProcessScaling.smart`（15387 B）、`ProcessScaling.hmismart`
- POU【已提取】：`SC_ITR`、`SC_RTR`、`SC_RTI`；另有 `I_D`、`DI_` 等内部子块
- 引脚名【已提取】：`Input`、`ISL`、`ISH`、`Input_DI`、`ISL_DI`、`ISH_DI`、`Output`、`limitWH`/`WH`、`limitAH`/`AH`、`limitWL`/`WL`、`limitAL`/`AL`、`error`、`status`、`ack`/`Acknlowdge`（原文拼写）；`OSH_DI`、`OSL_DI`、`OSH_R`、`delta_R`、`delta_max`
- 中文注释：无（该库无中文注释）
- 内部指令【已提取】：`OSH_DI`×9、`OSH_R`×7、`MOV_B`×6、`SUB_R`×6、`MOV_R`×6、`ISH_DI`×5、`ISL_DI`×4、`OSL_DI`×4、`MOV_W`×3、`SUB_DI`×3、`DI_R`×3、`MUL_R`×3、`DIV_R`×3、`SC_ITR`×2、`ADD_R`×2、`SC_RTR`×2、`SC_RTI`×2、`ADD_DI`×1、`DI_I`×1
- 用途【PDF·p17】：`SC_ITR` 缩放模拟量输入值→工程量；`SC_RTR` 浮点数→浮点数；`SC_RTI` 工程量→硬件模拟输出值。自带上下限报警/警告状态。

**引脚表【PDF·p17~p18】**：
| 引脚 | 方向 | 类型 | 说明 |
|---|---|---|---|
| EN | — | BOOL | 程序块使能 |
| Input | IN | INT / REAL | 需要缩放的输入值 |
| ISH | IN | INT / REAL | 输入值范围上限 |
| ISL | IN | INT / REAL | 输入值范围下限 |
| OSH | IN | REAL / INT | 输出值范围上限 |
| OSL | IN | REAL / INT | 输出值范围下限 |
| LimitAH | IN | REAL / INT | 输出报警上限 |
| LimitWH | IN | REAL / INT | 输出警告上限（AH>WH） |
| LimitWL | IN | REAL / INT | 输出警告下限 |
| LimitAL | IN | REAL / INT | 输出报警下限（AL<WL） |
| ack | IN | BOOL | 报警确认 |
| stauts | INOUT | BYTE | 错误代码（PDF 原文拼写） |
| static | INOUT | BYTE | 过程变量 |
| Output | OUT | REAL / INT | 缩放后的输出值 |
| AH | OUT | BOOL | 到达报警上限 |
| WH | OUT | BOOL | 到达警告上限 |
| WL | OUT | BOOL | 到达警告下限 |
| AL | OUT | BOOL | 到达报警下限 |
| error | OUT | BOOL | 报错 |

**错误代码 status【PDF·p18】**：bit0 输入<ISL；bit1 输入>ISH；bit2 ISL>ISH；bit3 OSL≥OSH；bit4 LimitWL>LimitWH；bit5 LimitAL>LimitAH；bit6/7 备用。

**差异提醒**：二进制提取到 `limitWH`/`limitAH` 等小写开头，PDF 引脚表写 `LimitAH`/`LimitWH`/`LimitWL`/`LimitAL`（大写 L）；`status` vs PDF 拼写 `stauts`。**拼写按 PDF，参数顺序按下面的 AWL 真值**。`Acknlowdge` 是二进制里的拼写噪音，PDF 只有 `ack`。

**CALL 真值【已证实·用户导出 2026-12-02】**：`F:\WorkBuddy\西门子编程\200Smart\量程转换库文件.awl` 中 `SC_ITR` 原文：

```
LD     SM0.0
CALL   SBR1, VW0, VW2, VW4, VD6, VD10, VD14, VD18, VD22, VD26, M0.0, VB35, VB34, VD30, M1.0, M1.1, M1.2, M1.3, M2.0
```

18 参数顺序为 `Input, ISH, ISL, OSH, OSL, limitAH, limitWH, limitWL, limitAL, ack, static, status, Output, AH, WH, WL, AL, error`。注意 `static` 在 `status` 前，和 PDF 表中 `stauts` 先于 `static` 的行序不同；**以 AWL 真值为准**。该样本映射：`SC_ITR=SBR1`、`SC_RTR=SBR2`、`SC_RTI=SBR3`、`ScopeLimitReal=SBR4`。
