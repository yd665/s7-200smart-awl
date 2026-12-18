# MotorControl — 电机控制（基本 + 正反转）
- 文件：`S7-200SMART电机的控制功能库的使用\电机控制功能库\MotorControl.smartlib`（4777 B → 解压 58043 B）
- 示例：`MotorControl.smart`、`电机启动控制.hmismart`
- POU【已提取】：`LGF_Motor`（基本电机控制）、`PosRev_Motor`（正反转电机控制，由 `releasePos`/`releaseRev`/`outputPos`/`outputRev` 推断）
- 引脚名【已提取】：`remoteFb`、`release`、`eStop`（急停）、`faultFb`、`runFb`、`runNoFault`、`output`、`faultQ`、`controlTable`、`internalRegister`；`releasePos`、`releaseRev`、`runPosFb`、`runNoFaultPos`、`runRevFb`、`runNoFaultRev`、`outputPos`、`outputRev`、`interlock`（互锁）
- 中文注释【已提取】："L1.4   offset3  sim output  仿真输出"（仅此 1 条）
- 内部指令【已提取】：`INC_B`×2、`MOV_B`×2、`ADD_I`×2、`MOV_W`×2、`LGF_M`×1

**引脚表 — `LGF_Motor` 单方向电机【PDF·p5~p6】**：
| 引脚 | 方向 | 类型 | 说明 |
|---|---|---|---|
| EN | — | BOOL | 使能，用 SM0.0 |
| remoteFb | IN | BOOL | 远程/就地反馈，1 远程 0 就地 |
| runFb | IN | BOOL | 运行反馈，1 运行 0 停止 |
| faultFb | IN | BOOL | 故障反馈，1 故障 0 正常 |
| release | IN | BOOL | 联锁反馈，1 联锁满足 0 不满足 |
| eStop | IN | BOOL | 急停反馈 |
| controlTable | INOUT | BYTE | 控制字节：bit0 手自动(1 自动)、bit1 手动启动、bit2 手动停止、bit3 自动启停、bit4 仿真模式、bit5 维护模式、bit6/7 备用 |
| internalRegister | INOUT | DWORD | 内部寄存器 |
| output | OUT | BOOL | PLC 控制输出 |
| runNoFault | OUT | BOOL | 设备已运行且无故障 |
| faultQ | OUT | BOOL | 故障输出 |

**引脚表 — `PosRev_Motor` 正反转电机【PDF·p6~p7】**：
| 引脚 | 方向 | 类型 | 说明 |
|---|---|---|---|
| EN | — | BOOL | 使能，用 SM0.0 |
| remoteFb | IN | BOOL | 远程/就地反馈，1 远程 0 就地 |
| runPosFb | IN | BOOL | 正转运行反馈 |
| runRevFb | IN | BOOL | 反转运行反馈 |
| faultFb | IN | BOOL | 故障反馈，1 故障 0 正常 |
| releasePos | IN | BOOL | 正转联锁反馈 |
| releaseRev | IN | BOOL | 反转联锁反馈 |
| eStop | IN | BOOL | 急停反馈 |
| controlTable | INOUT | WORD | 控制字：bit0 手自动、bit1 正转手动启动、bit2 反转手动启动、bit3 手动停止、bit4 正转自动启停、bit5 反转自动启停、bit6 备用、bit7 维护模式、bit8 正转仿真、bit9 反转仿真 |
| internalRegister | INOUT | DWORD | 内部寄存器 |
| outputPos | OUT | BOOL | PLC 控制正转输出 |
| outputRev | OUT | BOOL | PLC 控制反转输出 |
| runNoFaultPos | OUT | BOOL | 已正转运行且无故障 |
| runNoFaultRev | OUT | BOOL | 已反转运行且无故障 |
| faultQ | OUT | BOOL | 故障输出 |

**差异提醒（已按 AWL 真值更正 2026-12-02）**：PDF 写 `LGF_Motor` 的 `controlTable` 是 **BYTE**，`PosRev_Motor` 是 **WORD**；但用户导出的 AWL 真值里 **`LGF_Motor` 的 `controlTable` 也是 `WORD`**（注释按 L1.0~L1.5）。以 AWL 为准，两个块都按 WORD 接。二进制提取到的 `interlock` 在 PDF 和 AWL 引脚表里都没有，不接。

**AWL 调用真值【已证实·用户导出 2026-12-02】**：`F:\WorkBuddy\西门子编程\200Smart\电机控制.awl` 中 `LGF_Motor=SBR100`、`PosRev_Motor=SBR101`，且两份库内部 AWL 都未加密、可读。调用原文：

```
LD     M0.0
=      L63.7
LD     M0.1
=      L63.6
LD     M0.2
=      L63.5
LD     M0.3
=      L63.4
LD     M0.4
=      L63.3
LD     L60.0
CALL   SBR100, L63.7, L63.6, L63.5, L63.4, L63.3, VW0, VD4, M1.0, M1.1, M1.2
```

`LGF_Motor` 10 参数顺序 = `remoteFb, runFb, faultFb, release, eStop, controlTable, internalRegister, output, runNoFault, faultQ`；`PosRev_Motor` 14 参数顺序 = `remoteFb, runPosFb, runRevFb, faultFb, releasePos, releaseRev, eStop, controlTable, internalRegister, outputPos, outputRev, runNoFaultPos, runNoFaultRev, faultQ`。样本里 SBR100/101 是工程局部编号，禁止跨工程套用。
