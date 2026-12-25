"""固定布局契约，与插件PixelGeometry.Layout由跨语言测试校验。"""
MATRIX_X, MATRIX_Y, MATRIX_CELL = 16, 128, 3
COLOR_X, COLOR_Y, COLOR_CELL = 16, 140, 3
COLOR_COLUMNS = 11
# Format 10 独立观察帧格宽与左上角坐标：与格式4/格式9的 MATRIX_CELL 解耦，避免互相牵连。
FORMAT10_CELL = 1
FORMAT10_X, FORMAT10_Y = 20, 20


def apply_fixed_layout(args):
    args.x, args.y, args.size = MATRIX_X, MATRIX_Y, MATRIX_CELL
    args.color_x, args.color_y, args.color_size = None, 0, MATRIX_CELL
    args.visual_x = None
    return args
