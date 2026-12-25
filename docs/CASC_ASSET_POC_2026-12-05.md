# CASC 本地图标资源 POC（2026-12-05）

## 目标与客户端

验证本机 Forever 客户端的公开 FileDataID 是否可经 CASC 提取、转换为 PNG，再由 TEK Next 现有 `AssetService` 读取及缓存。

- 产品标识：`wowf`；客户端版本：`1.60.1.71309`。
- CASC 根目录：`E:\World of Warcraft`；产品目录：`Data\wowf`。
- 工具：CASCExplorer 项目的 `CASCConsole` 1.0.240；程序内部版本 `1.0.0+351c140b79fce9c510ea4cf88735eec585d2e2ac`。
- [工具发布页](https://github.com/WoW-Tools/CASCExplorer/releases/tag/CASCExplorer-v1.0.240)。
- 本机发布压缩包 SHA-256：`005f18ddb4a90d92cc619262e67b217905144bd997ba5b0269babad29a62c439`；解压后的 `CASCConsole.exe` SHA-256：`ebe3e3f8c880424c10cba82b9d1527d16128ef2df2cc84c9a8583db25143021e`。

## 过程与结果

1. 从本机 `wowf` 数据打开 CASC，工具识别到版本 `1.60.1.71309`。
2. 单ID试提取 `135735`，得到 BLP。
3. 扫描 `135700–135899` 共200个 FileDataID；200个均成功提取为 BLP。
4. 使用实验已有转换器处理200个 BLP；200个 PNG 转换成功。
5. 人工查看20张图；将20张 PNG 放入 `resource-cache/wowf/71309`，由现有 `AssetService` 加载，20成功、0缺失。
6. 文件和联系表保存在 `build/casc-poc-scan`，未加入 Git 或发布包。

## 已知限制

- 200个 ID 是连续数值样本，不是法术或物品目录。人工核对和缓存加载验证的是图像管线，不证明 FileDataID 与 SpellID／物品ID语义映射正确。
- AssetService 使用临时测试映射验证读取，不代表已建成完整的技能／物品图标目录。
- 只验证本机当前 Build，尚未验证升级后的版本迁移、完整索引、所有资源格式或其他设备。
- 原始游戏资源继续只保存在本机；后续接入仍须使用公开目录并按产品及 Build 隔离缓存。
