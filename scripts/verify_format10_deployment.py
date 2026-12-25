"""校验 Tactic Echo Forever 游戏端部署与源码清单的一致性（只读）。

游戏端 TOC 必须与源码 TOC 内容一致，且 TOC 声明的每一个文件都必须在游戏端
存在且内容哈希一致；否则退出码非 0，并逐项列出缺失或不一致的文件。
用于防止新增/重命名 Lua 后只部署部分文件或漏部署 TOC，导致新模块根本不被
客户端加载、标记页永不写入矩阵的静默失效。

用法：
    py scripts/verify_format10_deployment.py [--game-root 路径] [--source 路径]
    py scripts/verify_format10_deployment.py --addons-dir 路径

游戏端默认：D:\\Games\\World of Warcraft\\_forever_\\Interface\\AddOns
源码默认：Tactic Echo Forever
"""
import argparse
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
DEFAULT_SOURCE = HERE / 'Tactic Echo Forever'
DEFAULT_ADDONS = Path(r'D:\Games\World of Warcraft\_forever_\Interface\AddOns')
DEFAULT_GAME_ROOT = Path(r'D:\Games\World of Warcraft\_forever_')
ADDON_NAME = 'Tactic Echo Forever'
TOC_NAME = 'Tactic Echo Forever.toc'
SOURCE_TOC_NAME = 'Tactic Echo Forever.toc'


def sha256(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for chunk in iter(lambda: stream.read(65536), b''):
            digest.update(chunk)
    return digest.hexdigest()


def toc_files(toc_path):
    """返回 TOC 声明的文件名（跳过注释与空行）。"""
    names = []
    with open(toc_path, encoding='utf-8-sig') as stream:
        for raw in stream:
            line = raw.strip()
            if not line or line.startswith('#'):
                continue
            names.append(line.replace('\\', '/'))
    return names


def resolve_addons(args):
    if args.addons_dir:
        return Path(args.addons_dir)
    if args.game_root:
        return Path(args.game_root) / 'Interface' / 'AddOns'
    return DEFAULT_ADDONS


def verify(source, addon):
    """返回 (是否一致, 缺失, 哈希不一致, 校验文件数, 错误信息)。"""
    toc = source / SOURCE_TOC_NAME
    if not addon.is_dir():
        return False, [], [], 0, '游戏端 AddOns 目录不存在：' + str(addon)
    target = addon / ADDON_NAME
    if not target.is_dir():
        return False, [], [], 0, '游戏端插件目录不存在：' + str(target)
    if not toc.is_file():
        return False, [], [], 0, '源码 TOC 不存在：' + str(toc)
    declared = toc_files(toc)
    missing = []
    mismatch = []
    deployed_toc = target / TOC_NAME
    if not deployed_toc.is_file():
        missing.append(TOC_NAME)
    elif sha256(deployed_toc) != sha256(toc):
        # 游戏端 TOC 落后时，即使新模块文件已复制到位，客户端也不会加载它们。
        mismatch.append(TOC_NAME + '（游戏端 TOC 与源码不一致，新增模块未被声明）')
    for name in declared:
        base = Path(name).name
        src = source / base
        dst = target / base
        if not dst.is_file():
            missing.append(name)
            continue
        if not src.is_file():
            mismatch.append(name + '（源码缺失）')
            continue
        if sha256(src) != sha256(dst):
            mismatch.append(name)
    ok = not missing and not mismatch
    return ok, missing, mismatch, len(declared), None


def main():
    parser = argparse.ArgumentParser(description='校验游戏端 Format10 插件部署完整性（只读）')
    parser.add_argument('--game-root', default=None, help='游戏客户端根目录')
    parser.add_argument('--addons-dir', default=None, help='直接指定 AddOns 目录')
    parser.add_argument('--source', default=str(DEFAULT_SOURCE), help='源码 Tactic Echo Forever 目录')
    args = parser.parse_args()
    source = Path(args.source)
    addons = resolve_addons(args)
    ok, missing, mismatch, count, error = verify(source, addons)
    print('源码目录：' + str(source))
    print('游戏端插件：' + str(addons / ADDON_NAME))
    if error:
        print('校验错误：' + error)
        return 2
    print('TOC 声明文件数：' + str(count))
    print('游戏端缺失：' + ('、'.join(missing) if missing else '无'))
    print('内容不一致：' + ('、'.join(mismatch) if mismatch else '无'))
    print('结论：' + ('一致' if ok else '不一致，禁止视为部署完成'))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
