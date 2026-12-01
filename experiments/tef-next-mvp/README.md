# TEF Next MVP：单一AP状态实验

独立插件和桌面程序只观察状态，不发送按键；正式TEF／TEK保持隔离。客户端接口16001，当前实验格式5，插件与桌面必须同时更新。

## 唯一矩阵

已验证的战斗光环、实现原理、日志证据和奥术冲击未命中原因见[战斗光环链路技术文档](docs/VERIFIED_AURA_PIPELINE.md)。

客户区固定坐标16、128，32列×16行，每格3×3物理像素，总96×48。所有已实现状态在同一矩阵中传输，不再生成或读取外部颜色条，旧原生预览也不再加载。

前4行保留公开状态、技能、资源与诊断，第5行前11格是光环存在性和热力阈值。绿色表示存在或条件成立，红色表示不存在或条件不成立，灰色表示尚未就绪、失败或无法确认。其它格是协议字节，不能整块按红绿布尔解释。

光环顺序：10157、10220、22783、460939、10937、14818、400670、400589、12536、400573、400625。最后一格表示热力迸发是否达到三层，沿用旧AP2的原生阈值条，不读取秘密层数。

## 运行

更新后脱战执行：

```text
/reload
/tefstatelab show
/tefstatelab live
```

运行dist/tek/TEF-Next-MVP.exe，无需坐标设置或其它区域开关。光环控件脱战自动初始化，进战后继续更新；战斗中重载等待脱战。隐藏矩阵会隐藏所有信号，旧tefcolors on／off仅兼容为整个矩阵show／hide。

桌面统一显示光环状态；公开查询未知不覆盖有效AP状态。日志记录状态来源和原始查询诊断。生命、法力等未实现秘密识别的字段仍未知，不声称所有受限信息已恢复。

## 验证与构建

```text
python -m pytest -q experiments/tef-next-mvp/tests
pwsh.exe -NoLogo -NoProfile -File scripts/build-tef-next-mvp.ps1
```

固定输出dist/tek/TEF-Next-MVP.exe。用户运行无需另装Python，源码运行需Windows、Python3.11以上、Pillow和pywin32；本机构建Python3.14.5。日志在EXE同目录tef-next-mvp-data，按会话增量记录，单会话8MB，不保存截图或秘密原值。

其余命令仍支持interval、spell、pattern、status、auras。布局固定，不能拖动信号或改格宽。失焦、过期或校验失败清空旧状态。实验、启动及截图验证不能替代游戏实测。

详见[格式](docs/LAB_FORMAT.md)、[光环单元](docs/NATIVE_COLOR_SIGNAL.md)、[状态模型](docs/STATE_MODEL.md)、[验证记录](docs/FIELD_TEST_REPORT.md)。历史格式4与外部颜色条仅为旧记录。
