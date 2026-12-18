# s7-200smart-awl

为西门子 S7-200 SMART 老款 CPU（V2.x 固件，STEP 7-Micro/WIN SMART V2.8.x）生成 AWL/STL 程序文本，并做离线静态检查。

## 适用范围

- **目标**：S7-200 SMART 老款 CPU（V2.x 固件），STEP 7-Micro/WIN SMART V2.8.2.1
- **不适用**：S7-200 SMART G2 / V3.x 固件 CPU，S7-1200/1500（博途 SCL），S7-200 老款（非 SMART）
- **常见型号**：SR20 / ST20（12 DI / 8 DO）、SR30 / ST30（18 DI / 12 DO）；SR 继电器输出，ST 晶体管输出

## 能力

- 控制需求 → 可直接导入 MicroWIN V2.8 的 `.awl` 文件
- I/O 符号表规划、控制回路模板（启停自锁、定时器、PID、SCR 顺控）
- AWL 合法性离线预检（`scripts/check_awl.py`、`check_blocks.py`）
- 按 I/Q 用量推导最低兼容型号（不靠提问）；高速脉冲 PLS/PTO/PWM 仅 ST 型号支持
- 内置库索引：Modbus 轮询队列、多泵轮换、流量补偿、预测维护、过程标定等标准块

## 边界

本技能只生成 AWL 文本 + 离线检查，不写工程文件、不下载 PLC。导入、编译、下载由人在 MicroWIN V2.8 中完成。**离线检查通过不等于真机可用**，禁止宣称「已验证可运行」。

## 目录

- `SKILL.md` —— 技能主文档（含界面核实三查、型号边界、交付头规范）
- `references/` —— AWL 语法、块结构、CPU 型号、指令、库索引、现场模式
- `scripts/` —— AWL 检查器、块检查、型号选择、符号表工具
- `assets/` —— AWL 模板

## 许可

供学习与工程参考；程序上线前须在 MicroWIN 与真机验证。西门子官方库示例的密码保护注释原样保留，未破解。
