from types import SimpleNamespace
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tek_lab"))
from layout import (MATRIX_X, MATRIX_Y, MATRIX_CELL, COLOR_X, COLOR_Y, COLOR_CELL, COLOR_COLUMNS,
                    FORMAT10_X, FORMAT10_Y, FORMAT10_CELL, apply_fixed_layout)
from test_pixel_geometry import runtime as geometry_runtime
from test_runtime import runtime


def test_lua_and_python_share_the_same_fixed_contract():
    layout = geometry_runtime().globals().lab.PixelGeometry.Layout
    assert (layout.matrixX,layout.matrixY,layout.matrixCell)==(MATRIX_X,MATRIX_Y,MATRIX_CELL)
    assert (layout.colorX,layout.colorY,layout.colorCell)==(COLOR_X,COLOR_Y,COLOR_CELL)
    assert layout.colorColumns==COLOR_COLUMNS==11


def test_format10_origin_is_top_left_and_independent_of_format9():
    assert (FORMAT10_X, FORMAT10_Y, FORMAT10_CELL) == (20, 20, 1)
    assert (MATRIX_X, MATRIX_Y, MATRIX_CELL) == (16, 128, 3)


def test_old_desktop_arguments_cannot_override_fixed_layout():
    args=SimpleNamespace(x=40,y=40,size=4,color_x=40,color_y=100,color_size=24)
    apply_fixed_layout(args)
    assert (args.x,args.y,args.size)==(16,128,3)
    assert (args.color_x,args.color_y,args.color_size)==(None,0,3)


def test_old_saved_drag_coordinates_and_scale_are_discarded():
    lua=runtime()
    lua.execute('TEF_StateLabDB.x=900; TEF_StateLabDB.y=-900; TEF_StateLabDB.scale=4; SlashCmdList.TEFSTATELAB("show")')
    g=lua.globals()
    assert (g.TEF_StateLabDB.x,g.TEF_StateLabDB.y,g.TEF_StateLabDB.scale)==(16,-128,3)
    assert g.frames[1].scripts.OnDragStart is None
    assert g.frames[1].scripts.OnDragStop is None
