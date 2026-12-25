"""使用 GDI 只拷贝实验矩阵矩形；失败抛错供调用方回退。"""
import ctypes
from ctypes import wintypes
from PIL import Image

class BitmapHeader(ctypes.Structure):
    _fields_=[('size',ctypes.c_uint32),('width',ctypes.c_int32),('height',ctypes.c_int32),('planes',ctypes.c_uint16),('bits',ctypes.c_uint16),('compression',ctypes.c_uint32),('image_size',ctypes.c_uint32),('xppm',ctypes.c_int32),('yppm',ctypes.c_int32),('used',ctypes.c_uint32),('important',ctypes.c_uint32)]

class BitmapInfo(ctypes.Structure):
    _fields_=[('header',BitmapHeader),('colors',ctypes.c_uint32)]

class GDIMatrixCapture:
    def __init__(self):
        self.user=ctypes.windll.user32; self.gdi=ctypes.windll.gdi32
        handle=wintypes.HANDLE; integer=ctypes.c_int
        for library,name,args,result in (
            (self.user,'GetDC',[wintypes.HWND],handle),(self.user,'ReleaseDC',[wintypes.HWND,handle],integer),
            (self.gdi,'CreateCompatibleDC',[handle],handle),(self.gdi,'DeleteDC',[handle],wintypes.BOOL),
            (self.gdi,'CreateCompatibleBitmap',[handle,integer,integer],handle),(self.gdi,'SelectObject',[handle,handle],handle),
            (self.gdi,'DeleteObject',[handle],wintypes.BOOL),
            (self.gdi,'BitBlt',[handle,integer,integer,integer,integer,handle,integer,integer,wintypes.DWORD],wintypes.BOOL),
            (self.gdi,'GetDIBits',[handle,handle,wintypes.UINT,wintypes.UINT,ctypes.c_void_p,ctypes.POINTER(BitmapInfo),wintypes.UINT],integer)):
            fn=getattr(library,name); fn.argtypes=args; fn.restype=result

    def capture(self,bounds):
        left,top,right,bottom=bounds; width=right-left; height=bottom-top
        if width<=0 or height<=0 or width*height>1024*1024: raise ValueError('截图范围无效')
        desktop=self.user.GetDC(None)
        if not desktop: raise OSError('GetDC 失败')
        memory=bitmap=previous=None
        try:
            memory=self.gdi.CreateCompatibleDC(desktop)
            if not memory: raise OSError('创建内存设备失败')
            bitmap=self.gdi.CreateCompatibleBitmap(desktop,width,height)
            if not bitmap: raise OSError('创建位图失败')
            previous=self.gdi.SelectObject(memory,bitmap)
            if not previous or previous==ctypes.c_void_p(-1).value: raise OSError('选择位图失败')
            if not self.gdi.BitBlt(memory,0,0,width,height,desktop,left,top,0x00CC0020): raise OSError('BitBlt 失败')
            self.gdi.SelectObject(memory,previous); previous=None
            info=BitmapInfo(); info.header.size=ctypes.sizeof(BitmapHeader); info.header.width=width; info.header.height=-height; info.header.planes=1; info.header.bits=32
            raw=(ctypes.c_ubyte*(width*height*4))()
            if self.gdi.GetDIBits(memory,bitmap,0,height,raw,ctypes.byref(info),0)!=height: raise OSError('读取位图失败')
            return Image.frombytes('RGB',(width,height),bytes(raw),'raw','BGRX')
        finally:
            if memory and previous: self.gdi.SelectObject(memory,previous)
            if bitmap: self.gdi.DeleteObject(bitmap)
            if memory: self.gdi.DeleteDC(memory)
            self.user.ReleaseDC(None,desktop)
