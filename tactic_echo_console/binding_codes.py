"""实验动作按键编码。"""
KEY_CODES={1:'Q',2:'E',3:'R',4:'F',5:'1',6:'2',7:'3',8:'4',9:'5',10:'Z',11:'X',12:'C',13:'V',14:'T',15:'G',16:'F1',17:'F2',18:'F3',19:'F4',20:'`',24:'6',25:'7',26:'8',27:'9',28:'0',29:'-',30:'='}

def binding_from_token(token):
    if type(token) is not int or not 0<token<256: return None
    base=KEY_CODES.get(token%64)
    if not base: return None
    modifier=('', 'ALT', 'CTRL', 'SHIFT')[token//64]
    return modifier+'+'+base if modifier else base

KEY_CODES.update({21:'MOUSEWHEELUP',22:'MOUSEWHEELDOWN',23:'BUTTON3'})
