"""TEK Next 本地诊断摘要、日志保留及脱敏压缩包。"""
from datetime import datetime, timezone, timedelta
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from build_info import build_info

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_BUNDLE_BYTES = 20 * 1024 * 1024
LOG_DIRS = ("logs", "maintenance-audit", "priority-audit", "list-audit", "resource-audit")
LOG_SUFFIXES = {".jsonl", ".log"}


def _repo_info():
    """构建期写入的只读版本信息（OBS-03）；冻结 EXE 也能绑定源码 commit 与产物。"""
    info = build_info()
    return {
        "产品": info.get("product"), "版本": info.get("version"),
        "commit": info.get("commit"), "构建时间UTC": info.get("build_time_utc"),
        "产物路径": info.get("artifact_path"), "产物SHA256": info.get("artifact_sha256"),
        "协议": info.get("protocol"), "Schema": info.get("schema"),
        "采集后端": info.get("capture_backend"), "游戏Build": info.get("game_build"),
        "版本信息来源": info.get("source"),
    }


def _quality_summary(fields):
    if not isinstance(fields, dict):
        return {"公开字段": 0, "PUBLIC": 0, "UNKNOWN": 0, "NATIVE_VISUAL": 0}
    qualities = [item.get("quality") for item in (fields.get("字段质量诊断") or {}).values()
                 if isinstance(item, dict)]
    return {"公开字段": len(qualities), "PUBLIC": qualities.count("PUBLIC"),
            "UNKNOWN": qualities.count("UNKNOWN"), "NATIVE_VISUAL": qualities.count("NATIVE_VISUAL"),
            "动作目录条目数": len(fields.get("动作目录")) if isinstance(fields.get("动作目录"), list) else None,
            "配置观察质量": fields.get("配置观察质量")}


def runtime_diagnostic_snapshot(workbench):
    observer = getattr(workbench, "observer", None)
    fields = getattr(workbench, "latest_fields", None)
    performance = getattr(workbench, "performance", None)
    try:
        performance_snapshot = performance.snapshot() if performance else {}
    except Exception:
        performance_snapshot = {}
    environment = performance_snapshot.get("environment", {}) if isinstance(performance_snapshot, dict) else {}
    status = getattr(workbench, "state", None)
    protection = getattr(workbench, "protection", None)
    try:
        protection_state = protection.diagnostics() if protection else {"status": "未启动"}
    except Exception as exc:
        protection_state = {"status": "读取失败", "error_type": type(exc).__name__}
    try:
        from PySide6 import __version__ as pyside_version
    except Exception:
        pyside_version = "未知"
    assets = getattr(workbench, "assets", None)
    try:
        icon_health = assets.icon_health() if assets is not None and hasattr(assets, "icon_health") else None
    except Exception as exc:
        icon_health = {"error": type(exc).__name__}
    return {
        "组件": "Tactic Echo Console",
        "协议": "Format 10",
        "生成时间UTC": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "构建": _repo_info(),
        "图标资源自检": icon_health,
        "运行环境": {"Python": platform.python_version(), "PySide6": pyside_version,
                    "Windows": platform.platform(), "进程位数": 64 if sys.maxsize > 2**32 else 32},
        "观察": {"状态": status.text() if hasattr(status, "text") else "未知",
                 "线程运行": bool(observer and observer.thread and observer.thread.is_alive()),
                 "采集后端配置": getattr(observer, "capture_backend", "未知"),
                 "活动采集后端": environment.get("截图后端", "未知") if isinstance(environment, dict) else "未知",
                 "字段质量": _quality_summary(fields),
                 "会话": (fields.get("采集帧身份", {}).get("session")
                           if isinstance(fields, dict) and isinstance(fields.get("采集帧身份"), dict) else None),
                 "帧序号": (fields.get("采集帧身份", {}).get("tick")
                           if isinstance(fields, dict) and isinstance(fields.get("采集帧身份"), dict) else None)},
        "未确认输入记录": unconfirmed_input_snapshot(workbench),
        "问题收集": workbench.issue_collector.snapshot() if hasattr(workbench,"issue_collector") else {},
        "输入保护": protection_state,
        "待处理尝试阶段": getattr(getattr(workbench, "maintenance_journal", None), "state", lambda: "未知")(),
        "方案身份": {"职业": getattr(workbench, "current_class", None),
                    "类型": workbench.selected[0] if getattr(workbench, "selected", None) else None,
                    "场景": workbench.selected[2] if getattr(workbench, "selected", None) else None},
        "排除": ["workspace.json及策略内容", "原始截图", "游戏SavedVariables", "宏正文", "按键绑定"],
    }


def _tail_bytes(path, limit=MAX_FILE_BYTES):
    with path.open("rb") as stream:
        stream.seek(0, os.SEEK_END)
        size = stream.tell()
        stream.seek(max(0, size - limit), os.SEEK_SET)
        data = stream.read(limit)
    if size > limit:
        newline = data.find(b"\n")
        if newline >= 0:
            data = data[newline + 1:]
    return data


def export_diagnostic_bundle(root, settings, snapshot, destination):
    root = Path(root).resolve()
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    files = []
    for relative in LOG_DIRS:
        directory = root / relative
        if not directory.is_dir():
            continue
        for path in directory.rglob("*"):
            if path.is_symlink() or not path.is_file() or path.suffix.lower() not in LOG_SUFFIXES | {".json"}:
                continue
            if path.name.endswith(".tmp") or not (path.suffix.lower() in LOG_SUFFIXES or path.name.startswith("tek-next-performance-")):
                continue
            try:
                resolved = path.resolve()
                resolved.relative_to(root)
                files.append((path, resolved.relative_to(root).as_posix()))
            except (OSError, ValueError):
                continue
    issue_snapshot=snapshot.get('问题收集',{})
    references={ref.replace('\\','/') for issue in issue_snapshot.get('issues',[]) for ref in issue.get('log_refs',[])}
    def related(name):
        return name in references or any(name.startswith(ref[:-6]+'.') and name.endswith('.jsonl') for ref in references if ref.endswith('.jsonl'))
    files.sort(key=lambda item: (related(item[1]),item[0].stat().st_mtime,item[1]),reverse=True)
    included = []
    total = 0
    manifest = {"格式版本": 1, "仅含TEK Next实验日志": True, "不含截图": True,
                "不含策略工作区": True, "日志文件": included,
                "未纳入原因": "优先关联问题日志，再按新近程度；超过单文件或总上限时只保留有界内容",
                "关联日志未找到": sorted(ref for ref in references if not any(related(name) and (name==ref or name.startswith(ref[:-6]+'.')) for _,name in files))}
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        archive.writestr("settings.json", json.dumps(settings, ensure_ascii=False, indent=2).encode("utf-8"))
        archive.writestr("issues.json",json.dumps(issue_snapshot,ensure_ascii=False,indent=2).encode("utf-8"))
        archive.writestr("status.json", json.dumps(snapshot, ensure_ascii=False, indent=2).encode("utf-8"))
        for path, name in files:
            if total >= MAX_BUNDLE_BYTES:
                break
            try:
                content = _tail_bytes(path, min(MAX_FILE_BYTES, MAX_BUNDLE_BYTES - total))
            except OSError:
                continue
            if total + len(content) > MAX_BUNDLE_BYTES:
                continue
            archive.writestr("logs/" + name, content)
            included.append(name)
            total += len(content)
        archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8"))
    return destination, manifest


def expired_log_paths(root, retention_days, now=None):
    root = Path(root).resolve()
    cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=max(1, int(retention_days)))
    expired = []
    for relative in LOG_DIRS:
        directory = root / relative
        if not directory.is_dir():
            continue
        for path in directory.rglob("*"):
            if path.is_symlink() or not path.is_file():
                continue
            if path.suffix.lower() not in LOG_SUFFIXES and not path.name.startswith("tek-next-performance-"):
                continue
            try:
                path.resolve().relative_to(root)
                if path.stat().st_mtime < cutoff.timestamp():
                    expired.append(path)
            except (OSError, ValueError):
                continue
    return expired


def cleanup_old_logs(root, retention_days, now=None):
    removed = []
    errors = []
    for path in expired_log_paths(root, retention_days, now):
        try:
            path.unlink()
            removed.append(path)
        except OSError:
            errors.append(path)
    return removed, errors


def unconfirmed_input_snapshot(workbench):
    try:
        reader=getattr(getattr(workbench,'maintenance_journal',None),'unconfirmed',None)
        return reader() if callable(reader) else []
    except (ValueError,OSError):return {'state':'UNREADABLE'}
