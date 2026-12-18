# ModbusQueue — Modbus 轮询写队列
- 文件：`S7-200SMARTMODBUS轮询的应用库\ModbusQueue.smartlib`（4380 B → 解压 49713 B）
- 示例工程：`ModbusPollingExample.smart`（37056 B）
- 主 POU【已提取】：`ModbusQueue`
- 值变化触发 POU【已提取】：`ValueChangeInt`、`ValueChangeReal`、`ValueChangeDint`（三种数据类型）
- 引脚名【已提取】：`slave`、`slaveOut`、`addr`、`addrOut`、`countOut`、`dataPtr`、`dataPtrOut`、`write`、`lastValue`、`lastQueue`、`readStart`、`readCtrl`、`readDone`、`writeCtrl`、`writeDone`
- 中文注释原文【已提取】：
  - "当整数操作值改变时，传送从站地址，MODBUS地址，数量和指针地址到输出"
  - "每个扫描周期检测一次操作值是否有变化，当操作值有变化时，置位输出write"
  - "当浮点数操作值改变时，传送从站地址，MODBUS地址，数量和指针地址到输出"
  - "当双整数操作值改变时，传送从站地址，MODBUS地址，数量和指针地址到输出"
  - "当任意站点读完成时，有写入信号输入时开始写入操作，并记录读操作中断位置"
  - "写入完成后，返回之前读操作的位置继续读轮询，写操作结束"
- 内部指令【已提取】：`MOV_DW`×11、`MOV_W`×6、`MOV_B`×3、`MOV_R`×1、`ROL_DW`×1、`ROL_W`×1、`NET_EXE`×1
- 用途【PDF·p5】：产生读队列 `readCtrl` 和写队列 `writeCtrl`，正常只跑读队列；有写操作时中断读、优先写，写完返回中断点继续读。读队列最多 32 站（DWORD 每位一站），写队列最多 16 站（WORD 每位一站）。需配合 Modbus 通信库使用。

**引脚表【PDF·p5~p8】**：

`ModbusQueue`（轮询队列控制块）：
| 引脚 | 方向 | 类型 | 说明 |
|---|---|---|---|
| EN | — | BOOL | 程序块使能 |
| readStart | IN | BOOL | 启动读轮询队列，上升沿触发 |
| write | IN/OUT | BOOL | 启动写轮询队列，用置位信号 |
| readDone | IN/OUT | BOOL | 读指令 MSG 完成位 |
| writeDone | IN/OUT | BOOL | 写指令 MSG 完成位 |
| readCtrl | IN/OUT | DWORD | 读 MSG 控制字，每位控制一站，最多 32 站 |
| WriteCtrl | IN/OUT | WORD | 写 MSG 控制字，每位控制一站，最多 16 站写 |
| lastQueue | IN/OUT | DWORD | 储存写入时的读取队列，写完返回队列 |

`ValueChangeInt` / `ValueChangeDint` / `ValueChangeReal`（设定值改变输出块，三块引脚相同，仅 `lastValue` 类型不同）：
| 引脚 | 方向 | 类型（Int / Dint / Real） | 说明 |
|---|---|---|---|
| EN | — | BOOL | 程序块使能 |
| slave | IN | BYTE | 从站地址（参考 MBUS_MSG） |
| addr | IN | DWORD | 参数地址（参考 MBUS_MSG） |
| dataPtr | IN | DWORD | 数据指针（参考 MBUS_MSG） |
| lastValue | IN/OUT | WORD / DWORD / REAL | 存储上一周期参数值 |
| write | IN/OUT | BOOL | 参数改变时置位该位输出 |
| slaveOut | IN/OUT | BYTE | 参数改变时输出从站地址 |
| addrOUT | IN/OUT | DWORD | 参数改变时输出参数地址 |
| countOut | IN/OUT | WORD | 参数改变时输出参数数量 |
| dataPtrOut | IN/OUT | DWORD | 参数改变时输出数据指针 |

【PDF·p11】写控制字例程：`MW4` 的 bit0~bit7 = `M5.0~5.7`，bit8~bit15 = `M4.0~4.7`；每个写指令由对应位控制，可按现场增减写指令数。

**AWL 调用真值【已证实·用户导出 2026-12-02】**：`F:\WorkBuddy\西门子编程\200Smart\modbus轮询.awl` 中该样本映射：`ModbusQueue=SBR0`、`ValueChangeInt=SBR1`、`MBUS_CTRL=SBR2`、`MBUS_MSG=SBR3`、`ValueChangeReal=SBR5`、`ValueChangeDint=SBR6`。队列块原文：

```
LD     SM0.0
=      L60.0
LD     SM0.1
LD     V0.0
EU
OLD
=      L63.7
LD     L60.0
CALL   SBR0, L63.7, V0.1, V1000.1, V1000.2, MD0, MW4, MD6
```

7 参数顺序 = `readStart, write, readDone, writeDone, readCtrl, writeCtrl, lastQueue`。`ValueChange*` 调用 9 参数 = `slave, addr, dataPtr, lastValue, write, slaveOut, addrOut, countOut, dataPtrOut`；AWL 里 `countOut:INT`，PDF 写 WORD，**以 AWL 真值为准**。该样本还给出 `MBUS_CTRL`（SBR2，7 参数）与 `MBUS_MSG`（SBR3，8 参数）的真实调用例，可直接照抄结构。
