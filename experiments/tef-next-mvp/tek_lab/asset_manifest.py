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
    if not isinstance(manifest, dict) or type(manifest.get("schemaVersion")) is not int or manifest["schemaVersion"] not in (1, 2):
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
    if not isinstance(entries, dict) or len(entries) > 608:
        raise ValueError("资源条目无效")
    if set(entries) != set(range(1, len(entries) + 1)):
        raise ValueError("资源条目不连续")
    allowed = {"category", "objectID", "fileDataID", "source", "quality", "cdmCategory", "spellID"}
    clean = []
    for i in range(1, len(entries) + 1):
        entry = entries[i]
        if not isinstance(entry, dict) or set(entry) - allowed:
            raise ValueError("资源条目字段无效")
        if entry.get("category") not in ("spell", "item", "cdm") or entry.get("source") not in ("ActionCatalog", "CDMCatalog"):
            raise ValueError("资源来源或类别无效")
        if entry["category"] == "cdm":
            if entry["source"] != "CDMCatalog" or "cdmCategory" not in entry or "spellID" not in entry:
                raise ValueError("CDM 资源身份不完整")
        elif entry["source"] != "ActionCatalog" or "cdmCategory" in entry or "spellID" in entry:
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
