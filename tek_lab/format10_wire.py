"""Format 10 矩阵帧编解码；桌面只读观察使用解码器，不处理策略或输入。"""
from dataclasses import dataclass
from PIL import Image
from format10_palette import HEADER, base_color, decode_pixels, VISUAL

WIDTH, HEIGHT, CELLS = 160, 16, 2560
CHECKSUM = range(156,160)
VISUAL_INDICES = frozenset(
    [160+8*i+j for i in range(96) for j in range(4,8)]
    + [960+16*i+15 for i in range(32)]
    + list(range(1600,1690)) + list(range(1760,1792)) + [1807]
    + [2240+16*i+15 for i in range(16)]
)
PUBLIC_INDICES=tuple(i for i in range(CELLS) if i not in VISUAL_INDICES and i not in CHECKSUM)

def _integer(value,maximum,name,minimum=0):
    if type(value) is not int or not minimum<=value<=maximum: raise ValueError(name+'无效')
    return value

def _u32(value): return value.to_bytes(4,'big')

def checksum(data):
    a,b=1,0
    for value in data: a=(a+value)%65521; b=(b+a)%65521
    return ((b<<16)|a).to_bytes(4,'big')

@dataclass(frozen=True)
class Frame:
    session:int
    sequence:int
    revision:int
    mode:int
    public:bytes
    visual:tuple

def encode_frame(public,session,sequence,revision,mode=1,visual=None,size=3):
    if not isinstance(public,(bytes,bytearray)) or len(public)!=CELLS: raise ValueError('公开数据长度无效')
    _integer(session,0xffffffff,'会话',1); _integer(sequence,0xffffffff,'序号'); _integer(revision,65535,'代次',1)
    _integer(mode,1,'模式'); _integer(size,4,'格宽',1)
    values=bytearray(public)
    values[:4]=bytes(HEADER); values[4:6]=bytes((WIDTH,HEIGHT)); values[6:10]=_u32(session); values[10:14]=_u32(sequence); values[14:16]=revision.to_bytes(2,'big'); values[16]=mode; values[17]=size
    for i in VISUAL_INDICES: values[i]=0
    values[156:160]=checksum(values[i] for i in PUBLIC_INDICES)
    visual=visual or {}
    if not isinstance(visual,dict) or any(i not in VISUAL_INDICES for i in visual): raise ValueError('视觉格索引无效')
    img=Image.new('RGB',(WIDTH*size,HEIGHT*size)); pixels=img.load()
    for i in range(CELLS):
        color=visual.get(i,VISUAL['unknown']) if i in VISUAL_INDICES else base_color(values[i])
        if not isinstance(color,(tuple,list)) or len(color)!=3 or any(type(c) is not int or not 0<=c<=255 for c in color): raise ValueError('视觉颜色无效')
        x,y=(i%WIDTH)*size,(i//WIDTH)*size
        for dy in range(size):
            for dx in range(size): pixels[x+dx,y+dy]=tuple(color)
    return img

def decode_frame(image,size=3):
    _integer(size,4,'格宽',1)
    if image.size!=(WIDTH*size,HEIGHT*size): raise ValueError('格式10矩阵尺寸无效')
    rgb=image.convert('RGB')
    def pixel(i): return rgb.getpixel(((i%WIDTH)*size+size//2,(i//WIDTH)*size+size//2))
    indices=PUBLIC_INDICES+tuple(CHECKSUM)
    decoded=decode_pixels([pixel(i) for i in indices])
    values=bytearray(CELLS)
    for i,value in zip(indices,decoded): values[i]=value
    if values[:4]!=bytes(HEADER) or tuple(values[4:6])!=(WIDTH,HEIGHT) or values[17]!=size or values[16] not in (0,1): raise ValueError('格式10身份无效')
    if values[156:160]!=checksum(values[i] for i in PUBLIC_INDICES): raise ValueError('格式10公开帧校验失败')
    session=int.from_bytes(values[6:10],'big'); sequence=int.from_bytes(values[10:14],'big'); revision=int.from_bytes(values[14:16],'big')
    if not session or not revision: raise ValueError('格式10会话或代次未知')
    return Frame(session,sequence,revision,values[16],bytes(values),tuple((i,pixel(i)) for i in sorted(VISUAL_INDICES)))
