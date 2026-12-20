"""在后台批量调用本地 CASCConsole 并维护按内容去重的图标缓存。"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
import threading
from pathlib import Path

from PIL import Image
from PySide6.QtCore import QObject, QRunnable, Signal

from blp_poc import convert_blp


def _positive_id(value: object) -> bool:
    return type(value) is int and 1 <= value <= 2_147_483_647


def cache_png_path(cache: Path, file_data_id: int, file_hashes: dict[int, str] | None = None) -> Path:
    digest = (file_hashes or {}).get(file_data_id)
    if isinstance(digest, str) and len(digest) == 64:
        return cache / "objects" / f"{digest}.png"
    return cache / f"{file_data_id}.png"


def read_resource_index(cache: Path, identity: tuple[str, str] | None) -> dict[int, str]:
    return read_resource_index_report(cache, identity)[0]


def read_resource_index_report(cache: Path, identity: tuple[str, str] | None) -> tuple[dict[int, str], str]:
    """返回(索引, 状态)。状态区分“本来就没有缓存”和“有映射但索引坏了”，后者是图标永久未知的根因。"""
    path = cache / "resource-index.json"
    if not identity:
        return {}, "missing"
    if not path.is_file():
        return {}, "missing"
    if path.stat().st_size > 5_000_000:
        return {}, "corrupt"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.get("schemaVersion") != 1:
            return {}, "corrupt"
        if data.get("product") != identity[0] or data.get("build") != identity[1]:
            return {}, "mismatch"
        if not isinstance(data.get("fileHashes"), dict) or len(data["fileHashes"]) > 100_000:
            return {}, "corrupt"
        result = {}
        for key, digest in data["fileHashes"].items():
            if (isinstance(key, str) and key.isdecimal() and _positive_id(int(key))
                    and isinstance(digest, str) and len(digest) == 64
                    and all(char in "0123456789abcdef" for char in digest)):
                result[int(key)] = digest
        return result, "ok"
    except (OSError, ValueError, TypeError, RecursionError):
        return {}, "corrupt"


def _write_resource_index(cache: Path, identity: tuple[str, str], file_hashes: dict[int, str]) -> None:
    cache.mkdir(parents=True, exist_ok=True)
    value = {"schemaVersion": 1, "product": identity[0], "build": identity[1],
             "fileHashes": {str(key): value for key, value in sorted(file_hashes.items())}}
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=cache,
                                         prefix=".resource-index-", suffix=".json", delete=False) as output:
            temporary = Path(output.name)
            json.dump(value, output, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, cache / "resource-index.json")
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _icon_entry_key(entry):
    return (entry.get("category"), entry.get("objectID"), entry.get("cdmCategory"), entry.get("spellID"))


def read_icon_mappings(cache: Path, identity: tuple[str, str] | None) -> list[dict]:
    """读取当前 build 的图标映射；身份不符或内容损坏时返回空列表。"""
    path = cache / "icon-mappings.json"
    if not identity or not path.is_file() or path.stat().st_size > 20_000_000:
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, RecursionError):
        return []
    if not isinstance(data, dict) or data.get("client") != [identity[0], identity[1]]:
        return []
    entries = data.get("entries")
    if not isinstance(entries, list):
        return []
    return [entry for entry in entries if isinstance(entry, dict)]


def write_icon_mappings(cache: Path, identity: tuple[str, str], entries: list[dict]) -> None:
    """以当前 build 身份原子写入图标映射，避免半截文件被当作有效缓存。"""
    cache.mkdir(parents=True, exist_ok=True)
    value = {"client": [identity[0], identity[1]], "entries": entries}
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=cache,
                                         prefix=".icon-mappings-", suffix=".json", delete=False) as output:
            temporary = Path(output.name)
            json.dump(value, output, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, cache / "icon-mappings.json")
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def inherit_icon_mappings_from_sibling_builds(cache: Path, identity: tuple[str, str],
                                               inherited_hashes: dict[int, str],
                                               extra_sources: list[Path] | None = None) -> list[dict]:
    """新 build 首次使用时继承旧 build（含内置包）中仍有效的图标映射。

    只保留 fileDataID 已在当前 build 缓存中真实存在 PNG 的 PUBLIC 条目；同一映射键
    只取首次出现的条目；写入时 client 重写为当前 build，绝不把旧 build 当成新 build。
    """
    product, build = identity
    if product != "wowf" or not cache.is_dir() or not inherited_hashes:
        return []
    if (cache / "icon-mappings.json").is_file():
        return []
    base = cache.parent
    siblings = [p for p in (sorted(base.iterdir()) if base.is_dir() else []) if p.is_dir()]
    for extra in extra_sources or []:
        if extra.is_dir():
            siblings.extend(p for p in sorted(extra.iterdir()) if p.is_dir())
    merged: dict[tuple, dict] = {}
    for sibling in siblings:
        if not sibling.is_dir() or sibling.resolve() == cache.resolve():
            continue
        for entry in read_icon_mappings(sibling, (product, sibling.name)):
            if entry.get("quality") != "PUBLIC":
                continue
            file_id = entry.get("fileDataID")
            if type(file_id) is not int or file_id not in inherited_hashes:
                continue
            merged.setdefault(_icon_entry_key(entry), entry)
    if not merged:
        return []
    result = list(merged.values())
    write_icon_mappings(cache, identity, result)
    return result


def write_file_id_list(path: Path, file_ids: list[int]) -> list[int]:
    """生成 CASCConsole Listfile 模式的精确 FileDataID 请求清单。"""
    unique = sorted({value for value in file_ids if _positive_id(value)})
    path.write_text("".join(f"{value};blp/{value}.blp\n" for value in unique), encoding="ascii")
    return unique


def _inherit_from_build_dirs(cache: Path, product: str, build_dirs: list[Path],
                             inherited: dict[int, str]) -> None:
    """从若干 build 目录回收真实 PNG 到当前 cache 的 objects。就地累加 inherited。"""
    objects = cache / "objects"
    for sibling in build_dirs:
        if not sibling.is_dir() or sibling.resolve() == cache.resolve():
            continue
        sibling_index, status = read_resource_index_report(sibling, (product, sibling.name))
        if status != "ok":
            continue
        sibling_objects = sibling / "objects"
        for file_id, digest in sibling_index.items():
            if file_id in inherited:
                continue
            source = sibling_objects / f"{digest}.png"
            if not _valid_png(source):
                continue
            target = objects / f"{digest}.png"
            try:
                if not target.exists():
                    objects.mkdir(parents=True, exist_ok=True)
                    temporary = objects / f".inherit-{digest}.png"
                    temporary.write_bytes(source.read_bytes())
                    os.replace(temporary, target)
                inherited[file_id] = digest
            except OSError:
                continue


def inherit_hashes_from_sibling_builds(cache: Path, identity: tuple[str, str],
                                       extra_sources: list[Path] | None = None) -> dict[int, str]:
    """新 build 首次使用时，复用同产品其他 build（含随构建内置的图标包）已缓存的真实 PNG。

    PNG 按内容 SHA256 去重存于 objects/<digest>.png；同一 FileDataID 的图标在不同
    build 间内容常常相同，可直接把旧 PNG 复制进当前 build 的 objects 并复用其哈希，
    使新 build 免于全量重新提取。只复制真实存在的 PNG，绝不伪造索引或把旧 build 当成
    新 build；当前 build 已有可用索引时不继承。extra_sources 为内置图标包的 build 目录。
    """
    product, build = identity
    if product != "wowf" or not cache.is_dir():
        return {}
    # 当前 build 已有可用索引时不做继承，避免覆盖本 build 的真实映射。
    current, _ = read_resource_index_report(cache, identity)
    if current:
        return {}
    base = cache.parent
    siblings = [p for p in (sorted(base.iterdir()) if base.is_dir() else []) if p.is_dir()]
    for extra in extra_sources or []:
        if extra.is_dir():
            siblings.extend(p for p in sorted(extra.iterdir()) if p.is_dir())
    inherited: dict[int, str] = {}
    _inherit_from_build_dirs(cache, product, siblings, inherited)
    if inherited:
        _write_resource_index(cache, identity, inherited)
    return inherited


def _valid_png(path: Path) -> bool:
    if not path.is_file() or path.stat().st_size < 32:
        return False
    try:
        with Image.open(path) as image:
            if image.format != "PNG" or not (1 <= image.width <= 4096 and 1 <= image.height <= 4096):
                return False
            image.verify()
        return True
    except (OSError, ValueError, SyntaxError):
        return False


def _convert_deduplicated(source: Path, cache: Path, file_data_id: int) -> str:
    """转换单个 BLP，按 PNG 内容摘要复用现有文件。"""
    temporary_id = cache / f".convert-{file_data_id}.png"
    try:
        convert_blp(source, cache, file_data_id)
        temporary_id = cache / f"{file_data_id}.png"
        digest = hashlib.sha256(temporary_id.read_bytes()).hexdigest()
        objects = cache / "objects"
        objects.mkdir(parents=True, exist_ok=True)
        target = objects / f"{digest}.png"
        if target.exists() and not _valid_png(target):
            target.unlink()
        if not target.exists():
            os.replace(temporary_id, target)
        else:
            temporary_id.unlink(missing_ok=True)
        return digest
    finally:
        temporary_id.unlink(missing_ok=True)


class CascSyncSignals(QObject):
    progress = Signal(str, int, int, str)
    finished = Signal(object)
    failed = Signal(str)


class _CascSyncJob(QRunnable):
    def __init__(self, tool: Path, storage: Path, identity: tuple[str, str], cache: Path,
                 entries: list[dict], file_hashes: dict[int, str], signals: CascSyncSignals):
        super().__init__()
        self.tool, self.storage, self.identity, self.cache = tool, storage, identity, cache
        self.entries, self.file_hashes, self.signals = entries, dict(file_hashes), signals
        self._cancel = threading.Event()
        self._process_lock = threading.Lock()
        self._process: subprocess.Popen | None = None

    def cancel(self) -> None:
        self._cancel.set()
        with self._process_lock:
            process = self._process
        if process and process.poll() is None:
            try:
                process.terminate()
            except OSError:
                pass

    def _emit(self, phase: str, done: int, total: int, message: str) -> None:
        self.signals.progress.emit(phase, done, total, message)

    def run(self) -> None:
        try:
            result = dict(self._run(),identity=list(self.identity),cache=str(self.cache.resolve()))
            self.signals.finished.emit(result)
        except Exception as exc:
            self.cancel()
            self.signals.failed.emit(f"{type(exc).__name__}: {exc}")

    def _run(self) -> dict:
        product, build = self.identity
        if product != "wowf" or not self.tool.is_file() or not self.storage.is_dir():
            raise ValueError("CASC 工具、Forever 产品或本地游戏目录无效")
        self.cache.mkdir(parents=True, exist_ok=True)
        file_ids = sorted({entry["fileDataID"] for entry in self.entries
                           if isinstance(entry, dict) and entry.get("quality") == "PUBLIC"
                           and _positive_id(entry.get("fileDataID"))})
        failed: dict[int, str] = {}
        cached = []
        pending = []
        for file_id in file_ids:
            if self._cancel.is_set():
                return {"cancelled": True, "requested": len(file_ids), "cached": len(cached),
                        "converted": 0, "failed": failed, "fileHashes": self.file_hashes}
            png = cache_png_path(self.cache, file_id, self.file_hashes)
            if _valid_png(png):
                cached.append(file_id)
            else:
                pending.append(file_id)
        if not pending:
            return {"cancelled": False, "requested": len(file_ids), "cached": len(cached),
                    "converted": 0, "failed": failed, "deduplicated": 0, "fileHashes": self.file_hashes}

        self._emit("提取", 0, len(pending), f"待提取 {len(pending)} 个 FileDataID")
        blp_root = self.cache / "blp"
        blp_root.mkdir(parents=True, exist_ok=True)
        absent = [file_id for file_id in pending if not (blp_root / f"{file_id}.blp").is_file()]
        if absent:
            with tempfile.TemporaryDirectory(prefix="casc-list-", dir=self.cache) as temporary:
                work = Path(temporary)
                request_file = work / "requested.csv"
                write_file_id_list(request_file, absent)
                # CASCConsole 在当前目录读取内置名称表；FileDataID 映射通过本地索引精确取得。
                (work / "listfile.csv").write_text("", encoding="ascii")
                command = [str(self.tool), "--mode", "Listfile", "--eparam", str(request_file),
                           "--dest", str(self.cache), "--locale", "All", "--product", product,
                           "--storage", str(self.storage)]
                flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                process = subprocess.Popen(command, cwd=work, stdout=subprocess.PIPE,
                                           stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                                           errors="replace", bufsize=1, creationflags=flags)
                with self._process_lock:
                    self._process = process
                if self._cancel.is_set():
                    self.cancel()
                extracted_lines = 0
                if process.stdout:
                    for line in process.stdout:
                        if line.startswith("Extracting "):
                            extracted_lines += 1
                            self._emit("提取", min(extracted_lines, len(absent)), len(absent), line.strip()[:240])
                        if self._cancel.is_set() and process.poll() is None:
                            self.cancel()
                try:
                    return_code = process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    return_code = process.wait(timeout=5)
                with self._process_lock:
                    self._process = None
                if return_code != 0 and not self._cancel.is_set():
                    failed[-1] = f"CASCConsole 退出码 {return_code}"
        if self._cancel.is_set():
            return {"cancelled": True, "requested": len(file_ids), "cached": len(cached),
                    "converted": 0, "failed": failed, "fileHashes": self.file_hashes}

        converted = 0
        deduplicated = 0
        for index, file_id in enumerate(pending, 1):
            if self._cancel.is_set():
                break
            png = cache_png_path(self.cache, file_id, self.file_hashes)
            if _valid_png(png):
                cached.append(file_id)
                self._emit("转换", index, len(pending), f"缓存命中 {file_id}")
                continue
            blp = blp_root / f"{file_id}.blp"
            try:
                if not blp.is_file() or blp.stat().st_size == 0:
                    failed[file_id] = "CASC 未输出该 FileDataID 的 BLP"
                else:
                    old_hash = {value for key, value in self.file_hashes.items() if key != file_id}
                    digest = _convert_deduplicated(blp, self.cache, file_id)
                    self.file_hashes[file_id] = digest
                    converted += 1
                    if digest in old_hash:
                        deduplicated += 1
            except (OSError, ValueError, SyntaxError) as exc:
                failed[file_id] = f"BLP 转换失败：{type(exc).__name__}"
            self._emit("转换", index, len(pending), f"处理 FileDataID {file_id}")
        if self._cancel.is_set():
            if self.file_hashes:
                _write_resource_index(self.cache, self.identity, self.file_hashes)
            return {"cancelled": True, "requested": len(file_ids), "cached": len(cached),
                    "converted": converted, "failed": failed, "fileHashes": self.file_hashes}
        _write_resource_index(self.cache, self.identity, self.file_hashes)
        return {"cancelled": False, "requested": len(file_ids), "cached": len(cached),
                "converted": converted, "failed": failed, "deduplicated": deduplicated,
                "fileHashes": self.file_hashes}


class CascResourceService(QObject):
    """只暴露本地工具批量提取与转换状态，不阻塞 Qt 主线程。"""
    progress = Signal(str, int, int, str)
    finished = Signal(object)
    failed = Signal(str)

    def __init__(self, pool, parent=None):
        super().__init__(parent)
        self.pool = pool
        self.signals = CascSyncSignals(self)
        self.signals.progress.connect(self.progress)
        self.signals.finished.connect(self._finished)
        self.signals.failed.connect(self._failed)
        self.job: _CascSyncJob | None = None

    def start(self, tool: str | Path, storage: str | Path, identity: tuple[str, str],
              cache: str | Path, entries: list[dict], file_hashes: dict[int, str]) -> None:
        if self.job is not None:
            raise RuntimeError("已有资源同步任务正在运行")
        self.job = _CascSyncJob(Path(tool), Path(storage), identity, Path(cache), entries, file_hashes, self.signals)
        try:
            self.pool.start(self.job)
        except (RuntimeError, TypeError, ValueError) as exc:
            # 线程池拒绝启动时必须释放占位，否则后续同步永久被“已有任务”阻断。
            self.job = None
            raise RuntimeError(f"无法启动资源同步任务：{exc}") from exc

    def cancel(self) -> None:
        if self.job:
            self.job.cancel()

    def _finished(self, result: object) -> None:
        self.job = None
        self.finished.emit(result)

    def _failed(self,reason):
        self.job=None
        self.failed.emit(reason)
