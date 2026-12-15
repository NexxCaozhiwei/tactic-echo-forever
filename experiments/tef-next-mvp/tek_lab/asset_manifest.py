"""只解析实验资源清单所需的有限 Lua 字面量，不运行 SavedVariables。"""
from __future__ import annotations

import math
import re
from pathlib import Path

MAX_BYTES = 5_000_000
TOKEN = re.compile(
    r'\s+|--[^\r\n]*|(?P<string>"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\')'
    r'|(?P<number>-?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?)|(?P<name>[A-Za-z_][A-Za-z_0-9]*)|(?P<punct>[{}\[\]=,;])',
    re.DOTALL,
)


def _quoted(token: str) -> str:
    out = []
    i = 1
    while i < len(token) - 1:
        c = token[i]
        if c != "\\":
            out.append(c)
            i += 1
            continue
        i += 1
        if i >= len(token) - 1:
            raise ValueError("字符串转义不完整")
        c = token[i]
        mapping = {"n": "\n", "r": "\r", "t": "\t", "\\": "\\", '"': '"', "'": "'"}
        if c not in mapping:
            raise ValueError("不支持的字符串转义")
        out.append(mapping[c])
        i += 1
    return "".join(out)


class _Parser:
    def __init__(self, source: str):
        self.tokens = []
        pos = 0
        while pos < len(source):
            match = TOKEN.match(source, pos)
            if not match:
                raise ValueError("存在不支持的 Lua 语法")
            pos = match.end()
            if match.lastgroup:
                self.tokens.append((match.lastgroup, match.group()))
            if len(self.tokens) > 250_000:
                raise ValueError("条目数量超限")
        self.i = 0

    def peek(self, value=None):
        if self.i >= len(self.tokens):
            return False
        return self.tokens[self.i][1] == value if value is not None else self.tokens[self.i]

    def take(self, value=None):
        if self.i >= len(self.tokens) or (value is not None and not self.peek(value)):
            raise ValueError("配置语法不完整")
        token = self.tokens[self.i]
        self.i += 1
        return token

    def value(self, depth=0):
        if depth > 24:
            raise ValueError("配置嵌套超限")
        if self.peek("{"):
            return self.table(depth + 1)
        kind, token = self.take()
        if kind == "string":
            return _quoted(token)
        if kind == "number":
            value = float(token) if any(c in token for c in ".eE") else int(token)
            if not math.isfinite(value):
                raise ValueError("数字无效")
            return value
        if kind == "name" and token in ("true", "false", "nil"):
            return {"true": True, "false": False, "nil": None}[token]
        raise ValueError("只接受 Lua 字面量")

    def table(self, depth):
        self.take("{")
        result = {}
        index = 1
        while not self.peek("}"):
            if self.peek("["):
                self.take("[")
                key = self.value(depth)
                self.take("]")
                self.take("=")
                value = self.value(depth)
            elif (self.i + 1 < len(self.tokens) and self.tokens[self.i][0] == "name"
                  and self.tokens[self.i + 1][1] == "="):
                key = self.take()[1]
                self.take("=")
                value = self.value(depth)
            else:
                key = index
                index += 1
                value = self.value(depth)
            if type(key) not in (str, int) or key in result:
                raise ValueError("配置键无效或重复")
            result[key] = value
            if self.peek(",") or self.peek(";"):
                self.take()
            elif not self.peek("}"):
                raise ValueError("表分隔符无效")
        self.take("}")
        return result


def read_manifest(path: str | Path) -> dict:
    path = Path(path)
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("文件超出大小限制")
    parser = _Parser(path.read_text(encoding="utf-8-sig"))
    variable = parser.take()
    if variable not in (("name", "TEF_StateLabDB"), ("name", "TEF10DB")):
        raise ValueError("不是实验插件配置")
    parser.take("=")
    root = parser.value()
    if parser.peek() or not isinstance(root, dict):
        raise ValueError("配置包含额外内容")
    manifest = root.get("assetManifest")
    if not isinstance(manifest, dict) or type(manifest.get("schemaVersion")) is not int or manifest["schemaVersion"] not in (1, 2, 3):
        raise ValueError("资源清单缺失或版本不支持")
    schema_version = manifest["schemaVersion"]
    if set(manifest) - {"schemaVersion", "entries", "partial", "client"}:
        raise ValueError("资源清单包含未知字段")
    client = manifest.get("client")
    if client is not None:
        if schema_version < 2 or not isinstance(client, dict) or set(client) - {"product", "build", "version"}:
            raise ValueError("客户端身份无效")
        product, build, version = client.get("product"), client.get("build"), client.get("version")
        if (not isinstance(product, str) or not re.fullmatch(r"[A-Za-z0-9._-]{1,32}", product)
                or type(build) is not int or not 1 <= build <= 2_147_483_647
                or (version is not None and (not isinstance(version, str) or len(version) > 64 or re.search(r"[\x00-\x1f]", version)))):
            raise ValueError("客户端产品或 Build 无效")
    entries = manifest.get("entries")
    if not isinstance(entries, dict) or len(entries) > 4096:
        raise ValueError("资源条目无效")
    if set(entries) != set(range(1, len(entries) + 1)):
        raise ValueError("资源条目不连续")
    allowed = {"category", "objectID", "fileDataID", "source", "quality", "cdmCategory", "spellID"}
    sources = {"ActionCatalog", "CDMCatalog", "SpellbookCatalog", "AuraObservationConfig", "ConfigCatalog"}
    clean = []
    for i in range(1, len(entries) + 1):
        entry = entries[i]
        if not isinstance(entry, dict) or set(entry) - allowed:
            raise ValueError("资源条目字段无效")
        if entry.get("category") not in ("spell", "item", "cdm", "aura") or entry.get("source") not in sources:
            raise ValueError("资源来源或类别无效")
        if entry["category"] == "cdm":
            if entry["source"] != "CDMCatalog" or "cdmCategory" not in entry or "spellID" not in entry:
                raise ValueError("CDM 资源身份不完整")
        elif entry["category"] == "aura":
            if entry["source"] != "AuraObservationConfig" or "cdmCategory" in entry or "spellID" in entry:
                raise ValueError("光环资源身份无效")
        elif entry["category"] == "item":
            if entry["source"] not in ("ActionCatalog", "ConfigCatalog") or "cdmCategory" in entry or "spellID" in entry:
                raise ValueError("物品资源身份无效")
        elif entry["source"] not in ("ActionCatalog", "SpellbookCatalog", "ConfigCatalog") or "cdmCategory" in entry or "spellID" in entry:
            raise ValueError("动作资源身份无效")
        if entry.get("quality") not in ("PUBLIC", "UNKNOWN"):
            raise ValueError("资源质量无效")
        for key in ("objectID", "fileDataID", "spellID"):
            if key in entry and (type(entry[key]) is not int or not 1 <= entry[key] <= 2_147_483_647):
                raise ValueError("资源 ID 无效")
        if "objectID" not in entry or ("cdmCategory" in entry and (type(entry["cdmCategory"]) is not int or entry["cdmCategory"] not in (0, 1, 2, 3))):
            raise ValueError("资源身份无效")
        if entry["quality"] == "PUBLIC" and "fileDataID" not in entry:
            raise ValueError("公开图标缺少 FileDataID")
        clean.append(dict(entry))
    if type(manifest.get("partial")) is not bool:
        raise ValueError("资源目录状态无效")
    return {"schemaVersion": schema_version, "partial": manifest["partial"], "entries": clean,
            "client": dict(client) if client is not None else None}


def _valid_display_text(value: object, *, maximum: int = 240) -> bool:
    return isinstance(value, str) and 0 < len(value) <= maximum and not re.search(r"[\x00-\x1f]", value)


def read_spellbook_snapshot(path: str | Path) -> dict:
    """只解析本插件的角色法术书快照，不执行 SavedVariables 内容。"""
    path = Path(path)
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("法术书快照超出大小限制")
    parser = _Parser(path.read_text(encoding="utf-8-sig"))
    root = None
    assignments = 0
    seen_variables = set()
    while parser.peek():
        variable = parser.take()
        if variable[0] != "name" or not re.fullmatch(r"TEF10[A-Za-z0-9_]{1,80}", variable[1]):
            raise ValueError("角色 SavedVariables 包含非本插件字段")
        if variable[1] in seen_variables:
            raise ValueError("角色 SavedVariables 变量重复")
        seen_variables.add(variable[1])
        parser.take("=")
        value = parser.value()
        assignments += 1
        if assignments > 64:
            raise ValueError("角色 SavedVariables 变量数量超限")
        if parser.peek(";"):
            parser.take(";")
        if variable[1] == "TEF10SpellbookCharacterDB":
            root = value
    if not isinstance(root, dict) or set(root) - {"schemaVersion", "catalog"}:
        raise ValueError("法术书快照结构无效")
    if type(root.get("schemaVersion")) is not int or root["schemaVersion"] != 1:
        raise ValueError("法术书快照版本不支持")
    catalog = root.get("catalog")
    fields = {"schemaVersion", "class", "status", "reason", "source", "capturedAt", "client", "character", "rows"}
    if not isinstance(catalog, dict) or set(catalog) - fields:
        raise ValueError("法术书目录字段无效")
    class_token = catalog.get("class")
    if type(catalog.get("schemaVersion")) is not int or catalog["schemaVersion"] != 1:
        raise ValueError("法术书目录版本无效")
    if not isinstance(class_token, str) or not re.fullmatch(r"[A-Z_]{2,24}", class_token):
        raise ValueError("法术书职业身份无效")
    if catalog.get("status") not in ("PUBLIC", "PARTIAL", "UNKNOWN", "UNSUPPORTED") or catalog.get("source") != "C_SpellBook":
        raise ValueError("法术书来源或质量无效")
    if not _valid_display_text(catalog.get("reason"), maximum=300):
        raise ValueError("法术书诊断文本无效")
    captured_at = catalog.get("capturedAt")
    if captured_at is not None and (type(captured_at) not in (int, float) or not math.isfinite(captured_at) or captured_at <= 0):
        raise ValueError("法术书采集时间无效")
    client = catalog.get("client")
    if client is not None:
        if (not isinstance(client, dict) or set(client) - {"product", "build", "version"}
                or client.get("product") != "wowf" or type(client.get("build")) is not int
                or not 1 <= client["build"] <= 2_147_483_647):
            raise ValueError("法术书客户端身份无效")
        if client.get("version") is not None and not _valid_display_text(client["version"], maximum=64):
            raise ValueError("法术书客户端版本无效")
    character = catalog.get("character")
    if character is not None:
        if (not isinstance(character, dict) or set(character) - {"name", "realm"}
                or not _valid_display_text(character.get("name"), maximum=96)
                or (character.get("realm") is not None and not _valid_display_text(character["realm"], maximum=96))):
            raise ValueError("法术书角色显示身份无效")
    rows = catalog.get("rows")
    if not isinstance(rows, dict) or len(rows) > 2048 or set(rows) != set(range(1, len(rows) + 1)):
        raise ValueError("法术书条目无效或超限")
    allowed_row = {"spellID", "actionID", "name", "skillLine", "slot", "learned", "passive", "lowRank", "itemType", "source", "quality",
                   "iconID", "originalIconID",
                   "minRange", "maxRange", "harmful", "helpful", "selfBuff", "hasRange",
                   "targetProfile", "targetProfileQuality", "targetProfileSource"}
    clean_rows = []
    seen_slots = set()
    for index in range(1, len(rows) + 1):
        row = rows[index]
        if not isinstance(row, dict) or set(row) - allowed_row:
            raise ValueError("法术书条目字段无效")
        for key in ("spellID", "actionID"):
            if key in row and (type(row[key]) is not int or not 1 <= row[key] <= 2_147_483_647):
                raise ValueError("法术书 SpellID 无效")
        for key in ("iconID", "originalIconID"):
            if key in row and (type(row[key]) is not int or not 1 <= row[key] <= 2_147_483_647):
                raise ValueError("法术书图标 FileDataID 无效")
        if "spellID" not in row or type(row.get("slot")) is not int or not 1 <= row["slot"] <= 4096 or row["slot"] in seen_slots:
            raise ValueError("法术书条目身份重复或无效")
        seen_slots.add(row["slot"])
        for key in ("name", "skillLine"):
            if key in row and not _valid_display_text(row[key]):
                raise ValueError("法术书显示文本无效")
        for key in ("learned", "passive", "lowRank"):
            if key in row and type(row[key]) is not bool:
                raise ValueError("法术书状态字段无效")
        for key in ("harmful", "helpful", "selfBuff", "hasRange"):
            if key in row and type(row[key]) is not bool:
                raise ValueError("法术目标属性无效")
        for key in ("minRange", "maxRange"):
            if key in row and (type(row[key]) not in (int, float) or not math.isfinite(row[key]) or not 0 <= row[key] <= 10_000):
                raise ValueError("法术公开范围元数据无效")
        if "targetProfile" in row and row["targetProfile"] not in ("self", "enemy", "friendly", "unknown"):
            raise ValueError("法术目标属性分类无效")
        if "targetProfileQuality" in row and row["targetProfileQuality"] not in ("PUBLIC", "UNKNOWN"):
            raise ValueError("法术目标属性质量无效")
        if "targetProfileSource" in row and row["targetProfileSource"] != "C_Spell.GetSpellInfo+C_Spell.IsSpellHarmful+C_Spell.IsSpellHelpful+C_Spell.SpellHasRange":
            raise ValueError("法术目标属性来源无效")
        if row.get("targetProfileQuality") == "PUBLIC":
            if (row.get("targetProfileSource") != "C_Spell.GetSpellInfo+C_Spell.IsSpellHarmful+C_Spell.IsSpellHelpful+C_Spell.SpellHasRange"
                    or any(key not in row for key in ("minRange", "maxRange", "harmful"))):
                raise ValueError("公开法术目标属性缺少精确来源或字段")
            minimum,maximum=row["minRange"],row["maxRange"]
            harmful,helpful=row["harmful"],row.get("helpful")
            if row.get("hasRange") is not None and row["hasRange"]!=(minimum>0 or maximum>0):
                raise ValueError("公开法术目标范围属性互相冲突")
            derived=("self" if minimum==0 and maximum==0 and harmful is False
                     else "enemy" if harmful is True
                     else "friendly" if helpful is True and harmful is False
                     else "unknown")
            if derived=="unknown" or row.get("targetProfile")!=derived:
                raise ValueError("公开法术目标分类与公开 API 元数据不一致")
        if row.get("source") != "C_SpellBook" or row.get("quality") not in ("PUBLIC", "UNKNOWN"):
            raise ValueError("法术书条目来源或质量无效")
        if row.get("itemType", "SPELL") not in ("SPELL", "FUTURE_SPELL"):
            raise ValueError("法术书条目类型无效")
        if row["quality"] == "PUBLIC" and ("name" not in row or "skillLine" not in row):
            raise ValueError("公开法术书条目缺少名称或技能行")
        clean_rows.append(dict(row))
    return {"schemaVersion": 1, "class": class_token, "status": catalog["status"], "reason": catalog["reason"],
            "source": "C_SpellBook", "capturedAt": captured_at, "client": dict(client) if client is not None else None,
            "character": dict(character) if character is not None else None, "rows": clean_rows}


def read_performance_snapshot(path: str | Path) -> dict | None:
    """从本插件 TEF10DB 安全读取最近一次用户显式保存的性能摘要。"""
    path = Path(path)
    if path.stat().st_size > MAX_BYTES:
        raise ValueError("性能快照超出大小限制")
    parser = _Parser(path.read_text(encoding="utf-8-sig"))
    variable = parser.take()
    if variable != ("name", "TEF10DB"):
        raise ValueError("不是本插件账号级 SavedVariables")
    parser.take("=")
    root = parser.value()
    if parser.peek() or not isinstance(root, dict):
        raise ValueError("本插件 SavedVariables 结构无效")
    value = root.get("performanceSnapshot")
    if value is None:
        return None
    allowed = {"schemaVersion", "source", "product", "version", "build", "mode", "elapsedSeconds", "metrics", "counters",
               "measuredCpuMilliseconds", "measuredCpuPercentSingleCore", "memoryKB"}
    if not isinstance(value, dict) or set(value) - allowed:
        raise ValueError("性能快照字段无效")
    if (type(value.get("schemaVersion")) is not int or value["schemaVersion"] != 1
            or value.get("source") != "PUBLIC_READONLY_PROBE" or value.get("product") != "wowf"
            or value.get("mode") not in ("PUBLIC_READONLY", "SIMULATED")):
        raise ValueError("性能快照来源、协议模式或客户端无效")
    for key in ("version", "build"):
        if value.get(key) is not None and (not isinstance(value[key], str) or not _valid_display_text(value[key], maximum=64)):
            raise ValueError("性能快照版本无效")
    elapsed = value.get("elapsedSeconds")
    if elapsed is not None and (type(elapsed) not in (int, float) or not math.isfinite(elapsed) or not 0 <= elapsed <= 31_536_000):
        raise ValueError("性能快照采样时长无效")
    for field in ("measuredCpuMilliseconds", "measuredCpuPercentSingleCore", "memoryKB"):
        number = value.get(field)
        if number is not None and (type(number) not in (int, float) or not math.isfinite(number) or number < 0 or number > 1_000_000_000):
            raise ValueError("性能快照进程指标无效")
    metrics = value.get("metrics")
    if not isinstance(metrics, dict) or len(metrics) > 128:
        raise ValueError("性能指标目录无效")
    clean_metrics = {}
    for name, metric in metrics.items():
        if not _valid_display_text(name, maximum=80) or not isinstance(metric, dict):
            raise ValueError("性能指标身份无效")
        if set(metric) - {"count", "average", "minimum", "maximum", "p95", "sampleCount"}:
            raise ValueError("性能指标包含未知字段")
        count = metric.get("count"); samples = metric.get("sampleCount")
        if type(count) is not int or not 0 <= count <= 100_000_000 or type(samples) is not int or not 0 <= samples <= 512:
            raise ValueError("性能样本计数无效")
        for field in ("average", "minimum", "maximum", "p95"):
            number = metric.get(field)
            if number is not None and (type(number) not in (int, float) or not math.isfinite(number) or number < 0 or number > 1_000_000):
                raise ValueError("性能耗时指标无效")
        clean_metrics[name] = dict(metric)
    counters = value.get("counters")
    if not isinstance(counters, dict) or len(counters) > 128:
        raise ValueError("性能计数目录无效")
    clean_counters = {}
    for name, number in counters.items():
        if (not _valid_display_text(name, maximum=80) or type(number) not in (int, float)
                or not math.isfinite(number) or number < 0 or number > 1_000_000_000):
            raise ValueError("性能计数值无效")
        clean_counters[name] = number
    return {"schemaVersion": 1, "source": "PUBLIC_READONLY_PROBE", "product": "wowf",
            "version": value.get("version"), "build": value.get("build"), "mode": value["mode"],
            "elapsedSeconds": elapsed, "metrics": clean_metrics, "counters": clean_counters,
            "measuredCpuMilliseconds":value.get("measuredCpuMilliseconds"),
            "measuredCpuPercentSingleCore":value.get("measuredCpuPercentSingleCore"),"memoryKB":value.get("memoryKB")}


def discover_spellbook_snapshots(game_root: str | Path, *, limit: int = 128) -> list[dict]:
    """只查找本插件固定文件名的角色快照；不会扫描其他插件 SavedVariables。"""
    root = Path(game_root)
    if not root.exists() or not root.is_dir():
        return []
    roots = _probe_wtf_roots(root)
    paths = []
    seen_paths = set()
    for wtf in roots:
        if not wtf.is_dir():
            continue
        try:
            for candidate in wtf.rglob("TEF_Format10_Probe.lua"):
                identity = str(candidate.resolve()).casefold()
                if identity not in seen_paths:
                    seen_paths.add(identity)
                    paths.append(candidate)
        except OSError:
            continue
    paths.sort(key=lambda item: item.stat().st_mtime if item.exists() else 0, reverse=True)
    paths = paths[:limit]
    found = []
    for path in paths:
        try:
            snapshot = read_spellbook_snapshot(path)
            found.append({"snapshot": snapshot, "modified": path.stat().st_mtime})
        except (OSError, ValueError, TypeError, RecursionError):
            continue
    return found


def discover_probe_data(game_root: str | Path, *, limit: int = 128) -> list[dict]:
    """一次遍历本插件 SavedVariables，同时查找法术书、资源和性能数据。"""
    root = Path(game_root)
    roots = _probe_wtf_roots(root)
    paths = []
    seen_paths = set()
    for wtf in roots:
        if not wtf.is_dir():
            continue
        try:
            for candidate in wtf.rglob("TEF_Format10_Probe.lua"):
                identity = str(candidate.resolve()).casefold()
                if identity not in seen_paths:
                    seen_paths.add(identity)
                    paths.append(candidate)
        except OSError:
            continue
    try:
        paths.sort(key=lambda item: item.stat().st_mtime if item.exists() else 0, reverse=True)
    except OSError:
        paths = [path for path in paths if path.exists()]
    found = []
    for path in paths[:limit]:
        entry = {"path": str(path), "modified": 0, "snapshot": None, "manifest": None, "performance": None}
        try:
            entry["modified"] = path.stat().st_mtime
            try:
                entry["snapshot"] = read_spellbook_snapshot(path)
            except (OSError, ValueError, TypeError, RecursionError):
                pass
            try:
                entry["manifest"] = read_manifest(path)
            except (OSError, ValueError, TypeError, RecursionError):
                pass
            if entry["manifest"] is not None:
                try:
                    entry["performance"] = read_performance_snapshot(path)
                except (OSError, ValueError, TypeError, RecursionError):
                    pass
            if any(entry[key] is not None for key in ("snapshot", "manifest", "performance")):
                found.append(entry)
        except OSError:
            continue
    return found


def _probe_wtf_roots(root: Path) -> tuple[Path, ...]:
    """只搜索所选产品目录及其 Forever 子目录，不跨到父目录的其他产品。"""
    if root.name.casefold() == "_forever_":
        return (root / "WTF",)
    return (root / "_forever_" / "WTF", root / "WTF")


def discover_probe_manifests(game_root: str | Path, *, limit: int = 128) -> list[dict]:
    """只检查 TEF_Format10_Probe.lua 中的账号级资源清单。"""
    root = Path(game_root)
    roots = _probe_wtf_roots(root)
    paths = []
    seen_paths = set()
    for wtf in roots:
        if not wtf.is_dir():
            continue
        try:
            for candidate in wtf.rglob("TEF_Format10_Probe.lua"):
                identity = str(candidate.resolve()).casefold()
                if identity not in seen_paths:
                    seen_paths.add(identity)
                    paths.append(candidate)
        except OSError:
            continue
    try:
        paths.sort(key=lambda item: item.stat().st_mtime if item.exists() else 0, reverse=True)
    except OSError:
        paths = [path for path in paths if path.exists()]
    found = []
    for path in paths[:limit]:
        try:
            manifest = read_manifest(path)
            try:
                performance = read_performance_snapshot(path)
            except (OSError, ValueError, TypeError, RecursionError):
                performance = None
            found.append({"path": str(path), "modified": path.stat().st_mtime, "manifest": manifest,
                          "performance": performance})
        except (OSError, ValueError, TypeError, RecursionError):
            continue
    return found
