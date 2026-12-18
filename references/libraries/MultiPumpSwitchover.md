# MultiPumpSwitchover — 多泵轮换
- 文件：`S7-200SMART多泵轮换功能库\MultiPumpSwitchover.smartlib`（9453 B → 解压 151080 B）
- 示例：`多泵轮换案例程序.smart`（17276 B）、`多泵轮换.hmismart`（15 MB）
- 主 POU【已提取】：`MultiPumpSwitchover`
- 引脚名【已提取】：`paraPtr`（参数指针地址）、`runtime1`~`runtime8`（1~8 号运行时间指针地址）、`processtime`、`runTimeTurn`、`reset`（复位运行时间）、`turnTime`（轮换时间设置，单位小时）、`start`（启动，8 位每位一泵）、`runPumpCnt`（运行电机数量）、`switchOn`、`faultNC`（故障返回常闭，8 位，0 故障 1 正常）、`error`（错误，每位代表每泵是否故障）、`mode`（操作模式，8 位，0 手动 1 自动）、`status`（状态，每位代表手/自动）、`manual`（手动操作，8 位，0 停 1 运行）、`run`（运行返回，8 位）、`processValue`（过程变量）
- 中文注释原文（31 条）【已提取】，关键几条：
  - "设置运行时间指针地址" / "复位运行时间" / "生成秒脉冲" / "判断运行泵数量"
  - "把输入的轮换时间小时转换成秒单位" / "检测启动信号下降沿" / "给定到输出"
  - "最大最小值指针地址" / "轮换运行时间指针地址"
- 内部指令【已提取】：`ADD_DI`×20、`MOV_B`×20、`MOV_DW`×19、`INC_B`×8、`WXOR_B`×2、`FILL_N`×1、`MUL_R`×1、`ADD_R`×1、`MOV_R`×1
- 用途【PDF·p5】：多泵运行时间统计 + 轮换。**轮换原则：启动运行时间最短的泵，停止运行时间最长的泵**，最多 8 台。

**引脚表【PDF·p5~p6】**：
| 引脚 | 方向 | 类型 | 说明 |
|---|---|---|---|
| EN | — | BOOL | 程序块使能 |
| start | IN | BOOL | 启动多泵轮换 |
| reset | IN | BOOL | 复位各泵运行时间 |
| mode | IN | BYTE | 操作模式，0 手动 1 自动，bit0~bit7 对应泵 1~8 |
| manual | IN | BYTE | 手动操作，0 停 1 运行，bit0~bit7 对应泵 1~8 |
| run | IN | BYTE | 运行返回，0 未运行 1 运行，bit0~bit7 对应泵 1~8 |
| faultNC | IN | BYTE | 故障返回常闭，0 故障 1 无故障，bit0~bit7 对应泵 1~8 |
| runPumpCnt | IN | BYTE | 设置运行电机数量 |
| turnTime | IN | REAL | 轮换时间设置，单位小时 |
| paraPtr | IN | DWORD | 参数指针地址（见下表） |
| processValue | IN/OUT | WORD | 存储过程变量 |
| switchOn | OUT | BYTE | 启动信号，bit0~bit7 对应泵 1~8 |
| status | OUT | BYTE | 状态，0 自动 1 手动，bit0~bit7 对应泵 1~8 |
| error | OUT | BYTE | 错误，0 无故障 1 故障，bit0~bit7 对应泵 1~8 |

**paraPtr 参数区布局【PDF·p6】**（DWORD 指针指向的连续 V 区，字节偏移）：
| 偏移 | 类型 | 功能 |
|---|---|---|
| 0~3 | DWORD | 泵 1 运行时间（秒） |
| 4~7 | DWORD | 泵 2 运行时间（秒） |
| … | … | 泵 3~8 各占 4 字节（偏移 8~31） |
| 32 | BYTE | 待运行泵编号 |
| 33 | BYTE | 待停止泵编号 |
| 34 | BYTE | 实际运行泵数量 |
| 35~38 | DWORD | 存储过程时间值 |
| 39~42 | REAL | 实际运行的轮换时间（秒） |

**注意【PDF·p6】**：① 输入 mode/manual/run/faultNC 与输出 switchOn/status/error 每字节 8 位分别对应泵 1~8，现场要跟实际 I/O 一一对应；② 要断电保持运行时间，paraPtr 指向的地址区必须设为断电保持；③ 运行时间按秒计，显示分钟/小时在触摸屏做比例换算。

**CALL 真值【已证实·用户导出 2026-12-02】**：`F:\WorkBuddy\西门子编程\200Smart\多泵轮换.awl` 里主 POU 是 `SBR1`，调用原文：

```
LD     SM0.0
=      L60.0
LD     M10.0
=      L63.7
LD     M10.1
=      L63.6
LD     L60.0
CALL   SBR1, L63.7, L63.6, VB0, VB1, VB2, VB3, VB4, VD5, &VB100, VW9, VB11, VB12, VB13
```

13 个实参对应 PDF 引脚表去掉 EN 后的顺序：`start, reset, mode, manual, run, faultNC, runPumpCnt, turnTime, paraPtr, processValue, switchOn, status, error`。`runtime1~runtime8` 等位于 `VAR` 段，是库内部变量，**不是 CALL 引脚**；此前"引脚名【已提取】"把它们列在一起，按本节为准。
