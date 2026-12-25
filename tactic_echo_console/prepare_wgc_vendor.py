"""构建期生成精简版 windows_capture 供应目录（不参与产品运行逻辑）。

windows-capture 2.0.1 在 __init__.py 顶层导入 cv2，导致 PyInstaller 把 125 MB 的
OpenCV 整包拖入产物；但本项目只读取 frame.frame_buffer（numpy）与 windows_capture.pyd，
从未调用依赖 cv2.imwrite 的 save_as_image()。本脚本把已安装的包复制到隔离临时目录，
仅将顶层 ``import cv2`` 改为两个 save_as_image() 内的局部导入，业务调用链不变。

若上游包结构或导入语句变化，脚本会直接失败，避免静默生成不可靠的供应副本。
"""
import argparse
import importlib.util
import shutil
import sys
from pathlib import Path

_TARGET_LINES = (
    ('import cv2', '', 1),
    ('        cv2.imwrite(path, self.frame_buffer)',
     '        import cv2\n        cv2.imwrite(path, self.frame_buffer)', 1),
    ('        cv2.imwrite(path, self.to_bgr())',
     '        import cv2\n        cv2.imwrite(path, self.to_bgr())', 1),
)


def prepare(source, target):
    source = Path(source).resolve()
    target = Path(target).resolve()
    init_src = source / '__init__.py'
    pyd_src = source / 'windows_capture.pyd'
    if not init_src.is_file() or not pyd_src.is_file():
        raise FileNotFoundError(f'windows_capture 供应源不完整：{source}')

    if target.exists():
        shutil.rmtree(target)
    # 必须保留 windows_capture/ 包目录：若把 pyd 直接放在供应根，PyInstaller
    # 会把它收集为顶层 windows_capture 扩展模块，遮蔽包 __init__.py 中的
    # WindowsCapture 类，运行时 import 成功但 from ... import WindowsCapture 失败。
    package = target / 'windows_capture'
    package.mkdir(parents=True)
    shutil.copy2(init_src, package / '__init__.py')
    shutil.copy2(pyd_src, package / 'windows_capture.pyd')

    text = (package / '__init__.py').read_text(encoding='utf-8')
    normalized = text.replace('\r\n', '\n')
    for old, new, expected in _TARGET_LINES:
        count = normalized.count(old)
        if count != expected:
            raise ValueError(f'windows_capture 补丁点数量异常：{old!r}，期望 {expected}，实际 {count}')
        normalized = normalized.replace(old, new, expected)
    (package / '__init__.py').write_bytes(normalized.replace('\n', '\r\n').encode('utf-8'))
    return target


def main():
    parser = argparse.ArgumentParser(description='生成延迟导入 cv2 的 windows_capture 供应目录')
    parser.add_argument('--source', default='', help='已安装 windows_capture 包目录，默认自动定位')
    parser.add_argument('--target', required=True, help='隔离临时目录中的输出路径')
    args = parser.parse_args()
    if args.source:
        source = Path(args.source)
    else:
        spec = importlib.util.find_spec('windows_capture')
        if spec is None or not spec.origin:
            raise RuntimeError('未找到已安装的 windows_capture；请先安装 requirements-wgc.txt')
        source = Path(spec.origin).parent
    out = prepare(source, args.target)
    print(f'WGC 供应目录已就绪：{out}')


if __name__ == '__main__':
    sys.exit(main())
