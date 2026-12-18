# S7-200 SMART 现场库函数清单（8 个）

> 来源（两路交叉核对，2026-12-01）：
> ① 用户本机 `E:\OneDrive\程序\下载的程序\200SMART库文件` 下 8 个 `.smartlib` 解包——库与 `.smart` 同格式（`SH3\0` + `R02.04.00.00`，zlib@0x70），可解包读**库名 / POU 名 / 引脚名 / 中文网络注释 / 内部指令统计**；读不到库内 AWL 源码（解压数据里 AWL 助记符密度为 0）。
> ② 同目录 6 份西门子官方 PDF 说明书（去重后）的**程序块引脚表**——给出引脚方向（IN/INOUT/OUT）与数据类型，是类型信息的权威来源。
> 标注规则：【已提取】= 二进制原文字符串；【PDF·页码】= 官方说明书引脚表原文；【推断】= 命名/注释推断。两路对不上的地方明确列出，不擅自统一。

## 怎么用这份清单（按 V2.8 实际界面）

先分清两个位置，别找错菜单：

- **找库 / 调用库**：左侧 **指令树 → 指令 → 库**。库文件都在“用户库文件夹”，默认 `C:\Users\Public\Documents\Siemens\STEP 7-MicroWIN SMART\Lib`。【已证实·本机实测 2026-12-01】这个目录里已有 8 个 `.smartlib`，**不需要我以前说的“添加库”**。V2.2 起官方已取消“添加/删除库”，改成“打开库文件夹”：右键指令树的库/指令库分支 → “打开库文件夹”放文件/删文件 → 关闭项目重开软件，或右键“刷新库”。
- **分配库存储器**：左侧 **项目树 → 程序块 → 库**（只有程序里已经调用了库，这个“库”子节点才会出现），**右键这个“库”子节点** → **库存储器...** → **建议地址** → 确定。不是右键 MAIN，也不是右键“程序块”本身：老资料/英文资料写右键 Program Block，但 V2.8 中文带图教程明确是“程序块 > 库，在库图标上单击右键”；以本机界面为准。官方手册另一条入口是顶部 **文件** 功能区 → **库** 区域 → **存储器**。菜单名是“库存储器”，**不是“库存储区”**。只有库用了全局 V 区、编译报“V存储器未分配给库”时才必须做；地址不能和程序 V 区或 Modbus 保持寄存器区重叠。
- **调用**：把“指令 → 库”里对应 POU 拖到 OB1 或中断里；导出的 AWL 里是 `LD SM0.0` + `CALL SBR编号, 参数...`。库内部不用管。
- **验证**：编译无错后切 LAD 看有无红字/无效程序段，再导出 AWL 核对。

### AWL 调用真值【已证实·用户导出 2026-12-02】

| 样本文件 | 样本内映射 | 结论 |
|---|---|---|
| `F:\WorkBuddy\西门子编程\200Smart\SMART基本库（LBC）的使用.awl` | `ScopeLimitReal/Dint/Int/Byte` = `SBR102/103/104/105` | AWL 里写 **SBR 编号**，不是库符号名；4 参数顺序 `Input, ISH, ISL, Output` |
| `F:\WorkBuddy\西门子编程\200Smart\多泵轮换.awl` | `MultiPumpSwitchover` = `SBR1` | 13 参数顺序与 PDF 引脚表一致（去掉 EN） |
| `F:\WorkBuddy\西门子编程\200Smart\量程转换库文件.awl` | `SC_ITR/SC_RTR/SC_RTI` = `SBR1/2/3`，`ScopeLimitReal` = `SBR4` | **同一库在不同工程 SBR 编号不同**：`ScopeLimitReal` 在 LBC 样本是 `SBR102`，这里是 `SBR4`；18 参数，`static` 在 `status` 前，与 PDF 行序冲突 |
| `F:\WorkBuddy\西门子编程\200Smart\温压补偿.awl` | 无 CALL；块头 `FlowCompensation:SBR0` | 首个拿到**库内部完整 AWL**的样本；6 参数顺序 `Flow, Press, PressD, Temperature, TemperD, FlowOut`；变量名与 PDF 的 `Temp/TempD` 不同 |
| `F:\WorkBuddy\西门子编程\200Smart\modbus轮询.awl` | `ModbusQueue=SBR0`，`ValueChangeInt/Real/Dint=SBR1/5/6`，`MBUS_CTRL=SBR2`，`MBUS_MSG=SBR3` | 队列块 7 参数、ValueChange 9 参数（`countOut:INT` 与 PDF WORD 冲突，以 AWL 为准）、MBUS_CTRL 7 参数、MBUS_MSG 8 参数 |
| `F:\WorkBuddy\西门子编程\200Smart\电机控制.awl` | `LGF_Motor=SBR100`，`PosRev_Motor=SBR101` | 两个库内部 AWL 可读；`LGF_Motor` 10 参数、`PosRev_Motor` 14 参数；`controlTable` AWL 是 WORD（PDF 的 BYTE 作废） |
| `F:\WorkBuddy\西门子编程\200Smart\温控控制.awl` | `MBUS_CTRL=SBR33`，`MBUS_MSG=SBR12`，`S_ITR=SBR32`，`MBUSM1=SBR34`，`MBUSM2=INT0` | 整套温室工程（24 块 223 网络 PASS）。Modbus 编号又变：另一样本 `MBUS_CTRL=SBR2`/`MBUS_MSG=SBR3`；7/8 参数顺序一致。该样本 `S_ITR` 只有块头无 CALL |
| `F:\WorkBuddy\西门子编程\200Smart\示例程序.awl` | `MBUS_CTRL=SBR2`，`MBUS_MSG=SBR3`，`S_ITR=SBR51`，`NET_EXE=SBR60`，`MBUSM1=SBR4`，`MBUSM2=INT0` | 大型工艺工程（66 块 671 网络 PASS）。**补上 S_ITR CALL 真值**：6 实参 `Input,ISH,ISL,OSH,OSL,Output`，例 `CALL SBR51, VW48, 27648, 5530, 100.0, 0.0, LD0`；NET_EXE（GET/PUT 向导块）3 参数 `超时:INT, 周期:BOOL, 错误:BOOL`，`CALL SBR60, +0, L0.0, L0.1` |

**规则**：

1. CALL 目标必须按**当前工程导出**的 `SUBROUTINE_BLOCK <库名>:SBRn` 查，**禁止跨工程套 SBR 编号**。
2. 参数顺序 = 当前导出文件里该 SBR 的 `VAR_INPUT` → `VAR_IN_OUT` → `VAR_OUTPUT` 声明顺序。PDF 引脚表只作交叉参考；冲突时以 AWL 真值为准。`VAR` 段里的变量是库内部变量，**不出现在 CALL 参数里**。
3. EN 不写进参数表，由 `LD SM0.0` 作使能条件。
4. 其他库没有各自导出真值前，参数顺序未知，不得猜；即使有同类样本，SBR 编号也必须按当前工程重新查。
5. 同一个库在多份工程里编号不同是常态：`MBUS_CTRL` 在 modbus轮询/示例程序样本是 `SBR2`、温控控制样本是 `SBR33`；`MBUS_MSG` 是 `SBR3` / `SBR12`；`ScopeLimitReal` 是 `SBR102` / `SBR4`；`S_ITR` 是 `SBR32`（仅块头）/ `SBR51`（有 CALL）。**任何编号都只在导出它的那份工程内有效**。

**格式边界**：多泵轮换导出样本有 1 处裸 LF + 1 行裸 `====` 分隔线，离线检查器报 1 处无效；本样本只用于确认 CALL 真值，**不得当格式模板照抄**。

写程序时先查这里：**能用现场现成库就别手写**。例如多泵轮换直接调 `MultiPumpSwitchover`，不要自己拼 8 台泵的计时互锁。

**PDF 来源说明**（6 份去重）：`SMART MODBUS轮询的应用库.pdf`（13 页）、`SMART多泵轮换功能库.pdf`（10 页）、`SMART 电机启动控制.pdf`（9 页）、`SMART_维护预警.pdf`（9 页）、`SMART基本库（LBC）的使用.pdf`（48 页，覆盖 ScopeLimit / ProcessScaling / FlowCompensation 三库）、`SMART在温室控制上的应用.pdf`（13 页，对应未纳入的滤波库）。

---

## 库文件索引（按需读，别整份读）

每个库单独一个文件，写哪个库就读哪个。`CALL` 的 SBR 编号必须按**当前工程导出**查，禁止跨工程套用。

| 库 | 文件 | 什么时候用 | 大小 |
|---|---|---|---|
| ModbusQueue | `libraries/ModbusQueue.md` | Modbus 轮询里要插写请求 | 4273 B |
| MultiPumpSwitchover | `libraries/MultiPumpSwitchover.md` | 多泵轮换 | 4219 B |
| MotorControl | `libraries/MotorControl.md` | 电机启停 / 正反转 | 4160 B |
| CountDown | `libraries/CountDown.md` | 维护倒计时 | 1318 B |
| PredictiveMainten | `libraries/PredictiveMainten.md` | 设备维护预警 | 2216 B |
| FlowCompensation | `libraries/FlowCompensation.md` | 温压补偿 | 2280 B |
| ScopeLimit | `libraries/ScopeLimit.md` | 输出限幅 | 1839 B |
| ProcessScaling | `libraries/ProcessScaling.md` | 量程转换 | 3284 B |

## 未纳入的库文件

- `S7-200SMART在温室控制上的应用\smart-average-filter-control.zip`：均值滤波控制库，只有 zip 未解包。对应 PDF `SMART在温室控制上的应用.pdf`（13 页）已确认存在但未细读，内容未知。
- LBC 基本库另有 12 类功能【PDF 目录】：顺序启动停止、多路复用器、IO 调整、数字量信号、三位执行器、双手操纵、两位执行器、8 路连锁、正弦发生器、平均扫描用时、实数编码——本机只有 ScopeLimit / ProcessScaling / FlowCompensation 三个库文件，其余只有说明书无库文件。
- 各 `.hmismart` 是 HMI 画面文件，`.log.ldf*` 是数据库日志，与 AWL 生成无关
- `PredictiveMainten.smartlib.ERR`：异常副本，不纳入

## 事实边界

- 引脚**方向/类型/说明**来自西门子官方 PDF 引脚表【已证实】，不是推断。
- 从 `.smartlib` 二进制解压读不到 AWL 源码（助记符密度为 0），清单里的"内部指令统计"是功能框直方图，**不表示能从二进制还原源码**；但 2026-12-02 用户导出 `温压补偿.awl` 拿到了 `FlowCompensation` 的完整内部 AWL（2 网络），说明**从示例工程导出 AWL 可以读到库源码**。两者不矛盾。
- PDF 与二进制提取的引脚名有 3 处拼写差异（已在对应库下「差异提醒」列出）；2026-12-02 拿到 AWL 真值后，**拼写/类型/顺序冲突一律以 AWL 真值为准**，PDF 只作交叉参考。
- ScopeLimit 四块、MultiPumpSwitchover、ProcessScaling、ModbusQueue/ValueChange/MBUS_CTRL/MBUS_MSG、MotorControl 两块的 AWL CALL 真值，以及 FlowCompensation / MotorControl 的完整库内 AWL，已由用户 2026-12-02 六份导出确认；剩余库（CountDown 倒计时、PredictiveMainten 维护预警）没有各自导出真值，参数顺序未知，不得猜。SBR 编号按工程变化，任何库都必须查当前工程的 `SUBROUTINE_BLOCK <库名>:SBRn`，禁止跨工程套用。
- 所有库函数调用前仍须在 MicroWIN V2.8 里导入 `.smartlib` 并编译确认；本清单的 CALL 真值来自用户导出的西门子示例工程，下载到 CPU 与在线运行仍由人确认。
