# 现场成熟模板（第二部分）（源自用户真实工程导出）

**来源**：`F:\WorkBuddy\西门子编程\200Smart\换热站单机组导出.awl`（24 块 / 138 网络 / 566 指令，能编译运行的现场工程），2026-12-01 逐块提取。所有片段的助记符对齐、注释空格、常数写法**逐字照抄原文**；地址与变量名是示例，按实际工程替换。

**优先级**：写换热站/供热类程序优先套本节；第一部分 8 个模板是通用骨架。常数 `+` 号在本节**原样保留**（同一工程内就混用：`-I +5530, AC0` 带 +，`-I 0, AC0` 不带），不要"统一修正"——照抄用户最近一次导出即可。

**24 块分工**：OB1 只调度 → SBR7 采集（SBR3/4/6/32）→ SBR11 逻辑（SBR16/18/19/23/26）→ SBR8 报警（SBR9/10）→ SBR20 时间 → SBR21/24 时钟与时段 → SBR1/2/5 + INT1 为 PID 向导生成（密码保护，内部不可手工改写）。

### A. OB1 分层调度（OB1）

只做四个 CALL，不写逻辑。CALL 一律用 `SM0.0` 常通。

```
ORGANIZATION_BLOCK 程序块:OB1
TITLE= 
// PROGRAM COMMENTS
// Press F1 for help and example program
//  
BEGIN
Network 1 
//  采集
LD     SM0.0
CALL   SBR7
Network 2 
//  逻辑
LD     SM0.0
CALL   SBR11
Network 3 
//  报警
LD     SM0.0
CALL   SBR8
Network 4 
//  时间
LD     SM0.0
CALL   SBR20
END_ORGANIZATION_BLOCK
```

### B. 采集调度 + 标定子程序调用（SBR4）

子程序带参数调用，一类信号一条 Network；量程下限可为常数 `0.0`。

```
SUBROUTINE_BLOCK _2_1_AI_collect:SBR4
TITLE=
BEGIN
Network 1 
//  一次供温
LD     SM0.0
CALL   SBR3, AIW20, VD1372, VD1376, VD1168, VD2000, VW2
Network 2 
//  一次供压
LD     SM0.0
CALL   SBR3, AIW16, VD1404, 0.0, VD1184, VD2120, VW10
Network 3 
//  1#循环泵频率反馈
LD     SM0.0
CALL   SBR32, AIW48, 50.0, 0.0, VD2088, VW28
END_SUBROUTINE_BLOCK
```

### C. 模拟量标定子程序（SBR3）

`(AI-5530)/22118×(量程上限-下限)+下限+修正`，同时输出实数与整数。用 `AC0/AC1` 累加器，三个 Network 分段。

```
SUBROUTINE_BLOCK _2_1_1_I_collect:SBR3
TITLE=（#AI_IN:LW0-5530）/22118*(#AI_H_Range:LD2-#AI_L_Range:LD6)+#AI_L_Range:LD6+#AI_Correct:LD10
VAR_INPUT
AI_IN:INT;	// 模拟量输入
AI_H_Range:REAL;	// 量程上限
AI_L_Range:REAL;	//  量程下限
AI_Correct:REAL;	// 修正值
END_VAR
VAR_OUTPUT
AI_Out_real:REAL;	// 工程量（浮点）
AI_Out_int:INT;	// 工程量（整数）
END_VAR
BEGIN
Network 1 
//  原始值转标准化实数
LD     SM0.0
MOVW   LW0, AC0
-I     +5530, AC0
ITD    AC0, AC0
DTR    AC0, AC0
/R     22118.0, AC0
Network 2 
//  量程换算 + 修正
LD     SM0.0
MOVR   LD2, AC1
-R     LD6, AC1
*R     AC0, AC1
+R     LD6, AC1
+R     LD10, AC1
Network 3 
//  输出实数与整数
LD     SM0.0
MOVR   AC1, LD14
*R     100.0, AC1
ROUND  AC1, AC1
DTI    AC1, LW18
END_SUBROUTINE_BLOCK
```

### D. 4-20mA 频率反馈标定（SBR32）

0~27648 原始值转 0~量程上限，结构同 C 但无修正值。

```
SUBROUTINE_BLOCK _2_1_4_Pumb_collect:SBR32
TITLE=
VAR_INPUT
AI_IN:INT;
AI_H_Range:REAL;
AI_L_Range:REAL;
END_VAR
VAR_OUTPUT
AI_Out_real:REAL;
AI_Out_int:INT;
END_VAR
BEGIN
Network 1 
//  4-20MA
LD     SM0.0
MOVW   LW0, AC0
-I     0, AC0
ITD    AC0, AC0
DTR    AC0, AC0
/R     27648.0, AC0
Network 2 
LD     SM0.0
MOVR   LD2, AC1
-R     LD6, AC1
*R     AC0, AC1
+R     LD6, AC1
Network 3 
LD     SM0.0
MOVR   AC1, LD10
*R     100.0, AC1
ROUND  AC1, AC1
DTI    AC1, LW14
END_SUBROUTINE_BLOCK
```

### E. 设定值上下限钳位（SBR0）

`AR>=`/`AR<=` 判合法 → `MOVR` 存入备份 → `NOT` 取反 → 用备份覆盖原值。这是该工程统一写法，整数用 `AW>=`/`AW<=` + `MOVW`。

```
Network 1 
//  循环泵手动给定频率限值
LD     SM0.0
AR>=   VD280, 0.0
AR<=   VD280, 50.0
MOVR   VD280, VD2048
NOT
MOVR   VD2048, VD280
Network 2 
//  时间段偏移--小时1
LD     SM0.0
AW>=   VW680, 0
AW<=   VW680, 23
MOVW   VW680, VW2064
NOT
MOVW   VW2064, VW680
```

### F. 温度压力报警防抖（SBR9）

超限 → `TON Txx, 30`（3 秒防抖）→ `A Txx` → 置 V 区报警位。一条一路，不锁存（信号消失即复位）。

```
SUBROUTINE_BLOCK _3_1_TP_alarm:SBR9
TITLE=
BEGIN
Network 1 
//  一次回水温度高报警
LD     SM0.0
AR>    VD2004, VD420
TON    T37, 30
A      T37
=      V91.0
Network 2 
//  二次供水压力高报警
LD     SM0.0
AR>    VD2024, VD428
TON    T41, 30
A      T41
=      V91.2
Network 3 
//  二次回水压力低报警
LD     SM0.0
AR<    VD2124, VD432
TON    T42, 30
A      T42
=      V91.3
END_SUBROUTINE_BLOCK
```

### G. 报警锁存与释放（SBR10）

`LPS` 分支里 `TON` 防抖后 `S` 锁存，`LPP` 分支用反向条件 `R` 释放——滞环锁存，防止报警在阈值附近抖动。

```
Network 4 
//  水箱液位低报警
LD     SM0.0
LPS
AR<=   VD2132, VD368
TON    T51, 30
LRD
A      T51
S      V90.3, 1
LPP
AR>=   VD2132, VD364
R      V90.3, 1
Network 3 
//  电调阀失控报警（双条件并联块用 ALD）
LD     SM0.0
LPS
MOVW   VW22, AC0
-I     VW68, AC0
LDW>   AC0, 1000
OW<    AC0, -1000
ALD
TON    T50, 30
LPP
A      T50
=      V90.5
```

### H. 泵一用一备互锁（SBR18 / SBR19）

> **地址注意**：本段原文含 `Q1.0`（第 272 行 `AN Q1.0`）。`Q1.0` 在 20 系列（SR20/ST20，8 个输出，`Q0.0~Q0.7`）上不存在，在 30 系列（SR30/ST30，12 个输出，`Q0.0~Q1.3`）上合法。本工程 138 网络在 SR30 口径下零越界，说明现场至少是 30 系列，不必假设它挂了扩展模块。照抄前先确认自己的 CPU 型号，20 系列要把 Q1.x 改到 Q0.x 并重新核对点位够不够。

模式字 `VW1660`=1 选 1#、=2 选 2#、=0 全停（`R Q0.5, 4` 一次清 4 位）。每台启动都串 `AN` 对方的运行位做硬件互锁。故障延时 3 秒停（`TON T101, 30`）。补水泵同结构，把 Q0.5/Q0.6 换成 Q0.1/Q0.2、模式字换 VW1662、`R Q0.1, 4`。

```
Network 1 
//  初次上电，清泵运行状态
LD     SM0.1
O      V93.0
LDW=   VW740, 0
A      V93.4
OLD
MOVW   0, VW272
MOVW   0, VW274
Network 2 
//  1#循环泵启停控制
LD     SM0.0
LPS
LD     V91.5
ON     V83.0
ALD
TON    T101, 30
LPP
A      T101
MOVW   0, VW272
NOT
AW=    VW272, 1
=      V87.0
Network 3 
// 循环泵启停选择控制
LD     SM0.0
A      V87.0
LPS
AW=    VW1660, 1
AN     Q0.7
AN     Q0.6
=      Q0.5
LRD
AW=    VW1660, 2
AN     Q1.0
AN     Q0.5
=      Q0.6
LPP
AW=    VW1660, 0
R      Q0.5, 4
```

### I. PID 手自动切换 + 输出限幅（SBR18 / SBR26）

**模式字=0 为自动**：`AW= VW278, 0` 是"等于"比较，VW278=0 时结果才为 1 → `= L11.0` 置位 → 传给 `CALL SBR2` 的第 3 个参数（Auto_Manual），**该参数 1=自动、0=手动**。报警时 `R L11.0, 1` + `MOVR 0.0, LD7` 强制转手动并零输出。`CALL` 向导块传 5 个参数。输出先 `ITD`/`DTR`/`/R` 归一，再用 `LDR>=`/`OR<=` 判区间、越界用 `MOVR` 钳到 0.0 或 50.0。

> **本节原来写的是"模式字=0 为手动"，与它自己下面贴的代码矛盾**（2026-12-04 按代码逐行核对后修正）。判据看代码不看文字描述：`AW=` 等于比较在 VW278=0 时才输出 1，而 Auto_Manual 参数 1 才是自动，所以 0 只能是自动。同文件 J 节的 `VW316`（阀门）也是 0=自动，但**两个模式字变量各自独立，不能互相套用**——接手别人的程序先看它自己的 `AW=`/`LDW=` 怎么判，别按变量名或旧注释猜。

```
Network 8 
//  手自动模式切换
LD     SM0.0
AW=    VW278, 0
=      L11.0
Network 9 
//  报警产生后逻辑输出
LD     SM0.0
A      L0.0
R      L11.0, 1
MOVR   0.0, LD7
Network 10 
//  PID运算
LD     SM0.0
CALL   SBR2, LW1, LD3, L11.0, LD7, AC0
Network 11 
//  输出值上下限
LD     SM0.0
LPS
ITD    AC0, AC1
AENO
DTR    AC1, AC2
AENO
/R     100.0, AC2
LRD
LDR>=  AC2, 0.0
OR<=   AC2, 50.0
ALD
MOVR   AC2, AC3
LPP
LPS
AR<=   AC2, 0.0
MOVR   0.0, AC3
LPP
AR>=   AC2, 50.0
MOVR   50.0, AC3
```

`I` 参数单位转换：协议给秒、PID 块用分钟，必须 `/R 60.0`（`MOVR VD1024, VD4260` → `/R 60.0, VD4260`）。

### J. 阀门滞环控制（SBR16 注水阀 / SBR23 泄压阀）

`S`/`R` 用不同阈值构成滞环，模式字=0 自动、=1 手动，`O SM0.1` 保证首次上电关闭。输出用 `OLD` 合并自动/手动两路。

```
Network 1 
//  注水阀状态，初次上电注水阀关闭
LD     SM0.0
LPS
AW=    VW316, 0
AR<    VD2132, VD360
S      M30.0, 1
LPP
LDW=   VW316, 0
AR>    VD2132, VD356
OW=    VW316, 1
O      SM0.1
ALD
R      M30.0, 1
Network 2 
//  自动模式时，手动为关阀
LDW=   VW316, 0
MOVW   0, VW318
Network 3 
//  注水阀状态输出
LDW=   VW316, 0
A      M30.0
LDW=   VW316, 1
AW=    VW318, 1
OLD
=      V86.0
```

### K. 时段温度设定（SBR24）

把时分折算成分钟（`*I +60, AC0` + `+I AC0, LW0`），用 `LPS`/`LRD`/`LPP` 逐级比较，后段条件覆盖前段结果，最后按段号取对应设定值。

```
Network 1 
//  计算系统时间 分
LD     SM0.0
MOVW   VW946, AC0
*I     +60, AC0
MOVW   VW948, LW0
+I     AC0, LW0
Network 2 
//  判断在哪个时间段
LD     SM0.0
LPS
AW<    LW0, LW2
MOVW   6, LW14
LRD
AW>=   LW0, LW2
MOVW   1, LW14
LRD
AW>=   LW0, LW4
MOVW   2, LW14
LPP
AW>=   LW0, LW12
MOVW   6, LW14
Network 3 
//  按段号取设定值
LD     SM0.0
LPS
AW=    LW14, 1
MOVR   VD704, VD964
LRD
AW=    LW14, 2
MOVR   VD708, VD964
LPP
AW=    LW14, 6
MOVR   VD724, VD964
```

### K2. 按时段取温度设定（SBR26，温控控制.awl）

**来源**：`F:\WorkBuddy\西门子编程\200Smart\温控控制.awl` 1878~2046 行，2026-12-02 导出，223 网络校验 PASS。与 K 节区别：K 是把时分折成单一分钟数比较；这里是**按参数组循环，逐组比较起止时分，取满足条件组的设定温度**，且参数组首地址是 `DWORD` 指针、每组含 4 字节起止时分 + 2 个 REAL 设定值。

形参（VAR_INPUT）：`currentHourIn:BYTE, currentMinIn:BYTE, parameterStartAdress:DWORD, lightEnable:WORD, lightOnTemp:REAL, lightOffTemp:REAL, parameterNum:INT`；输出 `tempSet:REAL`。CALL 写法：

```
Network 11 
//  温度值设定判断
LD     SM0.0
CALL   SBR26, VB179, VB178, &VB201, VW192, VD950, VD954, 16, VD1750
```

核心骨架（循环找最早/最晚时分，判断当前时刻落在哪个区间取不同设定值）：

> **⚠️ 非完整网络，按 Network 拆开再用**——下面是"逻辑骨架摘录"，不是能直接导入的完整网络：`FOR` 和 `NEXT` 在原文里分属不同 Network（NEXT 必须单独成段），后面几组比较+`MOVR` 也各自是独立网络。抄的时候按每个 `LD` 起一条独立 rung 拆开，`NEXT` 单独一个 Network，否则检查器报"FOR 与 NEXT 在同一网络"、MicroWIN 里整网无效。

```
//  ⚠ 示意骨架：非完整网络，FOR 与 NEXT 必须分属不同 Network，后面几组比较也各成网络（本行是标注，原文没有）
LD     SM0.0
FOR    LW22, 1, LW16
// 循环体内：按 L37.0 使能状态，用 LD29 作组指针，
// AB< / AB= 比较 LB38/39（最早）与 LB40/41（最晚）
NEXT
// 区间判断后：
LD     SM0.0
LDB<   LB0, LB38
LDB=   LB0, LB38
AB<    LB1, LB39
OLD
OB>    LB0, LB40
LDB=   LB0, LB40
AB>    LB1, LB41
OLD
ALD
MOVR   LD12, LD42    // 灯光关闭段取 lightOffTemp
LD     SM0.0
AB>=   LB0, LB38
AB>=   LB1, LB39
LDB<   LB0, LB40
LDB=   LB0, LB40
AB<    LB1, LB41
OLD
ALD
MOVR   LD8, LD42     // 灯光开启段取 lightOnTemp
MOVR   LD42, LD18    // 输出 tempSet
```

注意：该样本组指针用 `*LDxx` 间接寻址读参数（`MOVB *LD33, LB38`），不是直接 V 区地址；照抄前先确认自己工程的组结构与每组字节数（本例每组 20 字节）。

### K3. 空调模式 + 设定温度取整（SBR27，温控控制.awl）

**来源**：同上文件 2047~2114 行。当前温度与设定温度比较，加偏移形成上下限，输出模式字（`0` 全关 / `2` 制冷 / `3` 制热）+ 风速、设定温度（取整）。

形参（VAR_INPUT）：`currentTemp:REAL, currentSetTemp:REAL, offsetTemp:REAL`；输出（VAR_OUTPUT）：`allClose:WORD, mode:WORD, windSpeed:WORD, setTemp:WORD`。CALL 原文：

```
Network 12 
//  控制空调模式
LD     SM0.0
CALL   SBR27, VD30, VD1750, VD1754, VW1700, VW1702, VW1704, VW1706
```

核心骨架：

> **⚠️ 非完整网络，按 Network 拆开再用**——下面是"逻辑骨架摘录"，不是能直接导入的完整网络：原文里每一组 `LD ...` 起的新逻辑都在各自的 `Network N` 里（这里是 6 条独立 rung 并排贴）。抄的时候按 `LD` 逐个拆成独立 Network，一条 rung 一个网络。

```
//  ⚠ 示意骨架：非完整网络，下面 6 条 rung 需各自拆成独立 Network（本行是标注，原文没有）
// 上下限 = 设定温度 ± 偏移
LD     SM0.0
MOVR   LD4, LD20
AENO
+R     LD8, LD20
AENO
MOVR   LD4, LD24
-R     LD8, LD24
// 模式字：默认 0 全关
LD     SM0.0
MOVW   0, LW14
LD     SM0.0
AR<    LD0, LD24
MOVW   3, LW14       // 低于下限 → 3 制热
LD     SM0.0
AR>    LD0, LD20
MOVW   2, LW14       // 高于上限 → 2 制冷
// 设定温度取整送空调
LD     SM0.0
TRUNC  LD4, LD28
AENO
DTI    LD28, LW32
LD     SM0.0
MOVW   LW32, LW18
```

要点：`TRUNC` 直接截断小数（非四舍五入）；样本另有 `DTR`+`-R`+`AR>= 0.5` 算半度标志 `L41.7`，若需要半度精度再照抄那几行。模式字数值 `2/3` 是触摸屏空调协议约定，不是 STL 固定值，按现场 HMI 改。

### L. 时钟读写（SBR21）

`TODR`/`TODW` 读写 7 字节 BCD 时间缓冲区。读：`BTI`→`BCDI`→`MOVW`；写：`MOVW`→`IBCD`→`ITB`→`TODW`。命令字 `VW970`=0 读、=1 写。中间用 `AENO` 串接保证转换有效。

```
Network 1 
//  读时间
LD     SM0.0
AW=    VW970, 0
LPS
TODR   VB3000
BTI    VB3000, LW0
AENO
BCDI   LW0
AENO
MOVW   LW0, VW940
+I     +2000, VW940
LRD
BTI    VB3001, LW2
AENO
MOVW   LW2, VW942
BCDI   VW942
LPP
BTI    VB3005, LW10
AENO
MOVW   LW10, VW950
BCDI   VW950
Network 2 
//  写时间
LD     SM0.0
AW=    VW970, 1
LPS
MOVW   VW940, LW12
AENO
IBCD   LW12
AENO
ANDW   16#FF, LW12
AENO
ITB    LW12, VB3010
LPP
MOVW   VW950, LW22
AENO
IBCD   LW22
AENO
ITB    LW22, VB3015
TODW   VB3010
```

### M. PID 向导块与中断（SBR1/2/5 + INT1）

向导生成的块**带密码保护**，AWL 里 `Network 1` 内为空，只有 VAR 声明和注释；不要手工补逻辑。调用方用 `SM0.0` 每周期调 `PIDx_INIT`，中断块 `PID_EXE` 按采样周期执行。手动模式要给标准化输出（0.00~1.00），不能直接改输出点，否则回自动时无扰动传送失效。

```
SUBROUTINE_BLOCK PID0_INIT:SBR1
TITLE=此 POU 由 S7-200 指令向导的 PID 公式创建.
VAR_INPUT
PV_I:INT;	// 过程变量输入：范围 0 到 15000
Setpoint_R:REAL;	// 设定值输入：范围 0.0 到 150.0
Auto_Manual:BOOL;	// 自动或手动模式（0 = 手动模式，1 = 自动模式）.
ManualOutput:REAL;	// 手动模式下所需的回路输出：范围 0.0 到 1.0
END_VAR
VAR_OUTPUT
Output:INT;	// PID 输出：范围 0 到 10000
END_VAR
VAR
Tmp_DI:DWORD;
Tmp_R:REAL;
Tmp_Timer:DWORD;
END_VAR
BEGIN
Network 1 // 此 POU 针对编辑和查看设置了密码保护.

END_SUBROUTINE_BLOCK
INTERRUPT_BLOCK PID_EXE:INT1
TITLE=此 POU 由 S7-200 指令向导的 PID 公式创建.
BEGIN
Network 1 // 此 POU 针对编辑和查看设置了密码保护.

END_INTERRUPT_BLOCK
```

**导入提醒**：PID 向导块必须在 MicroWIN 里用向导生成，不要靠 AWL 重建——密码保护段一旦导入丢失，回路表参数无法恢复。生成程序时只写 `CALL SBRx, ...`，把向导块当黑盒。

### N. 远程监控位包搬运 + 多定时器并行分支（SBR2）

**来源**：`F:\豆包项目文件夹\恒压供水\恒压供水_含映射_可直接导入.awl`，`SUBROUTINE_BLOCK 状态输出:SBR2` 的 Network 20（位包搬运）与 Network 39（多定时器并行）。2026-12-01 逐字照抄原文；两个网络均经检查器验证合法。

**用途**：把分散在 T/M/Q 区的状态位集中写到连续 V 区位（下方写到 `V401.0~V401.7` 即整字节 `VB401`，另加 `V403.0`），上位机 Modbus 一次读一个字节即可拿到全部状态——远程监控位包的成熟套路。

**栈规则**：一条 rung 内串多条独立支路用 `LPS` / `LRD` / `LPP`——栈顶先 `LD SM0.0` 常通；`LPS` 压栈，中间每条支路 `LRD` 恢复栈后 `A <源位>` + `= <目标位>`，最后一条支路用 `LPP` 恢复并闭合。N 条支路 = 1 个 `LPS` + (N-1) 个 `LRD` + 1 个 `LPP`。最后一条支路可用 `A` 串多个条件（原文 `A M28.0` + `A Q5.0`）。

```
Network 20 
LD     SM0.0
LPS
A      T40
=      V401.0
LRD
A      T43
=      V401.1
LRD
A      T45
=      V401.2
LRD
A      T47
=      V401.3
LRD
A      M1.5
=      V401.4
LRD
A      M6.3
=      V401.5
LRD
A      M7.3
=      V401.6
LRD
A      M28.0
A      Q5.0
=      V401.7
LPP
A      T224
=      V403.0
```

同一栈模式也用于"一条 rung 驱动多组定时器"——每条支路一个 `TON`/`TOF`，可串接（前级定时器的触点作后级的源位）。这段是同一子程序的 Network 39：

```
Network 39 
LD     SM0.0
LPS
A      M1.0
TON    T40, +8
LRD
A      M1.1
TON    T42, +60
LRD
A      M1.7
TON    T223, +35
LRD
A      T223
TOF    T224, +3000
LRD
A      T42
TOF    T43, +1000
LRD
A      M1.2
TON    T44, +100
LRD
A      T44
TOF    T45, +500
LRD
A      M1.3
TOF    T47, +100
LPP
A      T230
TOF    T231, +2000
```

**注意**：这里 `TON/TOF` 常数带 `+`（`+8`、`+3000`），与换热站单机组导出的不带 `+` 写法并存——两份都是可编译真实工程，照抄最近一次导出即可，不要统一修正。

### O. 库函数 AWL 调用真值（ScopeLimit / MultiPumpSwitchover / ProcessScaling / FlowCompensation / ModbusQueue / MotorControl / S_ITR）

**来源**：用户 2026-12-02 导出七份真实 AWL：

- `F:\WorkBuddy\西门子编程\200Smart\SMART基本库（LBC）的使用.awl`
- `F:\WorkBuddy\西门子编程\200Smart\多泵轮换.awl`
- `F:\WorkBuddy\西门子编程\200Smart\量程转换库文件.awl`
- `F:\WorkBuddy\西门子编程\200Smart\温压补偿.awl`（无 CALL，但导出了库内部完整 AWL）
- `F:\WorkBuddy\西门子编程\200Smart\modbus轮询.awl`（含队列块、ValueChange、MBUS_CTRL/MSG 的真实 CALL）
- `F:\WorkBuddy\西门子编程\200Smart\电机控制.awl`（含 LGF_Motor / PosRev_Motor 真实 CALL 与完整库内 AWL）
- `F:\WorkBuddy\西门子编程\200Smart\温控控制.awl`（整套温室工程；含 MBUS_CTRL/MSG/S_ITR 的块头与 MBUS_CTRL/MSG 真实 CALL，223 网络校验 PASS）
- `F:\WorkBuddy\西门子编程\200Smart\示例程序.awl`（大型工艺工程 66 块 671 网络；含 S_ITR / NET_EXE 真实 CALL 与 MBUS 编号，671 网络校验 PASS）

**核心规则**：

1. 库函数在 AWL 里写 `CALL SBR编号, 参数...`，**不写库符号名**。EN 不进参数表，由 `LD SM0.0` 常通使能。
2. **SBR 编号是当前工程的块编号，跨工程不固定**：同一个 `ScopeLimitReal`，LBC 样本里是 `SBR102`，量程转换样本里是 `SBR4`。必须从当前导出的 `SUBROUTINE_BLOCK <库名>:SBRn` 查映射，禁止跨工程套用。
3. 参数顺序 = 当前导出该 SBR 的 `VAR_INPUT` → `VAR_IN_OUT` → `VAR_OUTPUT` 声明顺序。PDF 引脚表只作交叉参考；冲突时以 AWL 真值为准（ProcessScaling 的 `static` / `status` 顺序与 PDF 行序不同）。`VAR` 段内部变量不传。

ScopeLimit 四块，4 参数 `Input, ISH, ISL, Output`（LBC 样本）：

```
Network 1 
LD     SM0.0
CALL   SBR102, VD0, VD4, VD8, VD12
Network 2 
LD     SM0.0
CALL   SBR103, VD20, VD24, VD28, VD32
Network 3 
LD     SM0.0
CALL   SBR104, VW40, VW42, VW44, VW46
Network 4 
LD     SM0.0
CALL   SBR105, VB60, VB61, VB62, VB63
```

该样本映射：`ScopeLimitReal=SBR102`、`ScopeLimitDint=SBR103`、`ScopeLimitInt=SBR104`、`ScopeLimitByte=SBR105`。量程转换样本里 `ScopeLimitReal=SBR4`——证明编号不能跨工程套。

MultiPumpSwitchover，13 参数 `start, reset, mode, manual, run, faultNC, runPumpCnt, turnTime, paraPtr, processValue, switchOn, status, error`（多泵轮换样本）：

```
Network 1 
LD     SM0.0
=      L60.0
LD     M10.0
=      L63.7
LD     M10.1
=      L63.6
LD     L60.0
CALL   SBR1, L63.7, L63.6, VB0, VB1, VB2, VB3, VB4, VD5, &VB100, VW9, VB11, VB12, VB13
```

ProcessScaling `SC_ITR`，18 参数（量程转换样本）：

```
Network 1 
LD     SM0.0
CALL   SBR1, VW0, VW2, VW4, VD6, VD10, VD14, VD18, VD22, VD26, M0.0, VB35, VB34, VD30, M1.0, M1.1, M1.2, M1.3, M2.0
```

参数顺序：`Input, ISH, ISL, OSH, OSL, limitAH, limitWH, limitWL, limitAL, ack, static, status, Output, AH, WH, WL, AL, error`。注意 `static` 在 `status` 前面；PDF 表把 `stauts` 写在 `static` 前面，以 AWL 真值为准。该样本映射：`SC_ITR=SBR1`、`SC_RTR=SBR2`、`SC_RTI=SBR3`、`ScopeLimitReal=SBR4`。

FlowCompensation 样本没有 OB1 CALL，但导出了库内部完整 AWL：块头 `SUBROUTINE_BLOCK FlowCompensation:SBR0`，6 参数顺序 `Flow, Press, PressD, Temperature, TemperD, FlowOut`。变量名 `Temperature`/`TemperD` 与 PDF 的 `Temp`/`TempD` 不同；CALL 按位置传参，名字不同不改变顺序。该样本证明库内部 AWL 可以从示例工程导出读到。

ModbusQueue 样本映射：`ModbusQueue=SBR0`，`ValueChangeInt/Real/Dint=SBR1/5/6`，`MBUS_CTRL=SBR2`，`MBUS_MSG=SBR3`。队列块 7 参数顺序 `readStart, write, readDone, writeDone, readCtrl, writeCtrl, lastQueue`，调用原文：

```
Network 1 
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

`ValueChange*` 9 参数，AWL 里 `countOut:INT`（PDF 写 WORD，以 AWL 为准）；`MBUS_MSG` 8 参数 `First, Slave, RW, Addr, Count, DataPtr, Done, Error`。

MotorControl 样本映射：`LGF_Motor=SBR100`、`PosRev_Motor=SBR101`，库内部 AWL 未加密。`LGF_Motor` 10 参数调用原文：

```
Network 1 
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

`PosRev_Motor` 14 参数：`remoteFb, runPosFb, runRevFb, faultFb, releasePos, releaseRev, eStop, controlTable, internalRegister, outputPos, outputRev, runNoFaultPos, runNoFaultRev, faultQ`。两块的 `controlTable` 在 AWL 里都是 WORD，PDF 说 `LGF_Motor` 是 BYTE，以 AWL 为准。

温控控制样本（`温控控制.awl`，温室工程）再次印证编号按工程变：`MBUS_CTRL=SBR33`、`MBUS_MSG=SBR12`、`S_ITR=SBR32`、`MBUSM1=SBR34`、`MBUSM2=INT0`；而 modbus轮询样本里 `MBUS_CTRL=SBR2`、`MBUS_MSG=SBR3`。MBUS_CTRL 7 参数、MBUS_MSG 8 参数顺序与前述真值一致，调用原文：

```
Network 3 
LD     SM0.0
=      L60.0
LD     SM0.0
=      L63.7
LD     L60.0
CALL   SBR33, L63.7, 9600, 0, 0, +1000, V4000.0, LB0

Network 4 
LD     V4000.1
O      V4000.2
=      L60.0
LD     V4000.1
O      V4000.2
EU
=      L63.7
LD     L60.0
CALL   SBR12, L63.7, 1, 0, 40001, 1, &VB146, V4001.0, LB1
```

`S_ITR` 引脚声明：5 输入 `Input(INT), ISH(INT), ISL(INT), OSH(REAL), OSL(REAL)` + 1 输出 `Output(REAL)`；块头标题 `LIBARY: Scale V1.2 (bipolar scaling)`，库密码注释 `1234`。温控样本（SBR32）只有块头**没有 CALL**，不能当调用真值；**示例程序.awl 补上了 CALL 真值**：`S_ITR=SBR51`，6 实参顺序与声明一致——

> **⚠️ 下面是"参数顺序摘录"，不是完整网络**：真实导出里每行 CALL 都挂在具体逻辑行后面（`示例程序.awl` 第 2021 行前是 `LDW<> AIW82, VW48` / `O SM0.1` / `LPS` / `MOVW AIW82, VW48`；第 2045 行前是 `ALD` + `MOVW`）。单独成网导入会报"缺少 LD 起始"。

```
CALL   SBR51, VW48, 27648, 5530, 100.0, 0.0, LD0
CALL   SBR51, VW54, 27648, 0, 100.0, -150.0, LD0
CALL   SBR51, AIW86, 27648, 0, 5.0, -1.25, LD14
```

注意 S_ITR 输出是 REAL，和 ProcessScaling 的 18 参数不是同一块；SBR 编号仍须按当前工程查。

`NET_EXE` 是 GET/PUT 向导块（示例程序 `SBR60`）；CALL 3 参数 = 1 输入 `超时:INT` + 2 输出 `周期:BOOL, 错误:BOOL`，原文（真实形态是 `LD SM0.0` / `LPS` / `AN T255` 之后调一次、`LPP` 分支 `A T255` 再调一次，同一网络两条 CALL）：

```
CALL   SBR60, +0, L0.0, L0.1
```

该块标题注明"由 S7-200 指令向导的 GET/PUT 公式创建"，**必须重新运行向导改组态**，不能手写改参数；本样本组态是本地 `VB20300~VB20399` ↔ 远程 CPU `192.168.2.41` 的 `VB1000~VB1099`。

**边界**：`多泵轮换.awl` 含 1 处裸 LF 和 1 行裸 `====` 分隔线，离线检查器判 1 个网络无效；本模板只取 CALL 真值，**不得整份照抄当格式样本**。其余库没有各自导出真值前，参数顺序未知，不得猜；即使有同类样本，SBR 编号也必须按当前工程重新查。
