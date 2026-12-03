"""把用户提供的本地 BLP 转成实验缓存，不修改游戏文件。"""
from pathlib import Path
import os
import tempfile
from PIL import Image


def convert_blp(source: str | Path, cache_dir: str | Path, file_data_id: int) -> Path:
    if type(file_data_id) is not int or not 1 <= file_data_id <= 2_147_483_647:
        raise ValueError("FileDataID 无效")
    source = Path(source).resolve(strict=True)
    cache = Path(cache_dir).resolve()
    target = cache / f"{file_data_id}.png"
    if source == target or source.parent == cache:
        raise ValueError("来源不能位于输出缓存目录")
    cache.mkdir(parents=True, exist_ok=True)
    with Image.open(source) as image:
        if image.format != "BLP":
            raise ValueError("输入不是 BLP 图像")
        if image.width < 1 or image.height < 1 or image.width > 4096 or image.height > 4096:
            raise ValueError("图像尺寸超限")
        converted = image.convert("RGBA")
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=cache, prefix=".blp-", suffix=".png", delete=False) as out:
                temporary = Path(out.name)
                converted.save(out, format="PNG")
            os.replace(temporary, target)
        finally:
            converted.close()
            if temporary is not None:
                temporary.unlink(missing_ok=True)
    return target
