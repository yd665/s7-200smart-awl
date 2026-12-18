# PredictiveMainten — 设备维护预警
- 文件：`S7-200SMART设备维护预警和倒计时的应用\SMART 维护预警和倒计时\PredictiveMainten.smartlib`（4195 B → 解压 50508 B）
- 注意：同目录有 `PredictiveMainten.smartlib.ERR`（4225 B），是错误/备份副本，别用
- POU【已提取】：`PredictiveMainten`，内部依赖 `LGF_PositiveEdge`
- 引脚名【已提取】：`TotDay`、`TotHour`、`TotMin`、`RunningDay`、`RunningHour`、`RunningMin`、`TotCounter`、`EquipStat`、`SetDay`、`SetHour`、`SetMin`、`MaintReq`、`StatusCtrl`
- 中文注释原文（11 条）【已提取】："复位总时间" / "复位运行时间" / "复位运行次数" / "设备运行上升沿检测" / "设备运行次数" / "检测SM0.4上升沿" / "分钟计时" / "Total 小时，天数转换" / "Running 小时，天数转换"
- 内部指令【已提取】：`MOV_W`×11、`INC_W`×7、`LGF_P`×6

**引脚表【PDF·p5~p6】**：
| 引脚 | 方向 | 类型 | 说明 |
|---|---|---|---|
| EN | — | BOOL | 使能，用 SM0.0 |
| EquipStat | IN | BOOL | 设备实际运行状态，1 运行 0 停止 |
| SetDay | IN | WORD | 设置维护天数（需断电保持） |
| SetHour | IN | WORD | 设置维护小时（需断电保持） |
| SetMin | IN | WORD | 设置维护分钟（需断电保持） |
| TotDay | INOUT | WORD | 设备总运行时长天（需断电保持） |
| TotHour | INOUT | WORD | 设备总运行时长小时（需断电保持） |
| TotMin | INOUT | WORD | 设备总运行时长分钟（需断电保持） |
| RunningDay | INOUT | WORD | 设备当前运行时长天（需断电保持） |
| RunningHour | INOUT | WORD | 设备当前运行时长小时（需断电保持） |
| RunningMin | INOUT | WORD | 设备当前运行时长分钟（需断电保持） |
| TotCounter | INOUT | WORD | 设备启停次数（需断电保持） |
| StatusCtrl | INOUT | WORD | 状态控制字：bit0=1 复位总时长、bit1=1 复位当前时长、bit2=1 复位启停次数 |
| MaintReq | OUT | BOOL | 维护预警输出 |

【PDF·p6】SetDay/Hour/Min、TotDay/Hour/Min、RunningDay/Hour/Min、TotCounter 全部要设断电保持，否则断电重启丢数据。
