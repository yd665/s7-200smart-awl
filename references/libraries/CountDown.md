# CountDown — 维护倒计时
- 文件：`S7-200SMART设备维护预警和倒计时的应用\SMART 维护预警和倒计时\CountDown.smartlib`（3774 B → 解压 40224 B）
- POU【已提取】：`CountDown`，内部依赖 `LGF_PositiveEdge`
- 引脚名【已提取】：`Reset`、`Start`、`Day`、`Hour`、`Minute`、`Second`、`TimeUp`、`Status`；上升沿子块 `in`/`state`/`out`
- 中文注释原文【已提取】："输入信号上升沿" / "中间暂存变量" / "时钟上升沿" / "LB7 秒，LB8 分，LB9 时，LB10天"
- 内部指令【已提取】：`LGF_P`×5、`DEC_B`×4、`MOV_B`×3、`MOV_DW`×1

**引脚表【PDF·p6~p7】**：
| 引脚 | 方向 | 类型 | 说明 |
|---|---|---|---|
| EN | — | BOOL | 使能，用 SM0.0 |
| Start | IN | BOOL | 置 1 启动倒计时，置 0 停止计时 |
| Reset | IN | BOOL | 计数清零 |
| Day | INOUT | BYTE | 倒计时天数（需断电保持） |
| Hour | INOUT | BYTE | 倒计时小时数（需断电保持） |
| Minute | INOUT | BYTE | 倒计时分钟数（需断电保持） |
| Second | INOUT | BYTE | 倒计时秒数（需断电保持） |
| Status | INOUT | BYTE | 状态字 |
| TimeUp | OUT | BOOL | 计时完成 |

【PDF·p7】Day/Hour/Minute/Second 地址必须设为断电保持，否则 PLC 断电重启会丢。
