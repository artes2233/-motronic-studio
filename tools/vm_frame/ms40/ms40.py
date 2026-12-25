import ctypes as C,os,struct
H=os.path.dirname(os.path.abspath(__file__))
L=C.CDLL(os.path.join(H,'emu196.so'));P=C.c_void_p
for n,r,a in [('new',P,[]),('free',None,[P]),('mem',C.POINTER(C.c_ubyte),[P]),('kind',C.POINTER(C.c_ubyte),[P]),('cov',C.POINTER(C.c_ubyte),[P]),('rd',C.POINTER(C.c_ubyte),[P]),('wr',C.POINTER(C.c_ubyte),[P]),
 ('reset',None,[P]),('run',C.c_int,[P,C.c_uint64,C.c_int]),('now',C.c_uint64,[P]),('pc',C.c_int,[P]),('setpc',None,[P,C.c_int]),('stop_pc',C.c_int,[P]),
 ('adc',None,[P,C.c_int,C.c_int]),('port2',None,[P,C.c_int]),('port0',None,[P,C.c_int]),('port1',None,[P,C.c_int]),('rx',C.c_int,[P,C.c_ubyte]),('hsi',None,[P,C.c_ubyte]),('extint',None,[P]),
 ('txn',C.c_int,[P]),('txb',C.c_int,[P,C.c_int]),('txt',C.c_uint64,[P,C.c_int]),('txclr',None,[P]),('txbusy',C.c_int,[P]),
 ('log',None,[P,C.c_int,C.c_int,C.c_int]),('logn',C.c_uint32,[P]),('logclr',None,[P]),('la',C.POINTER(C.c_uint16),[P]),('lv',C.POINTER(C.c_ubyte),[P]),('lt',C.POINTER(C.c_uint64),[P]),('lp',C.POINTER(C.c_uint16),[P]),
 ('wdt',C.c_uint64,[P]),('wdtpc',C.c_int,[P]),('minsp',C.c_int,[P]),('badr',C.c_uint32,[P]),('badw',C.c_uint32,[P]),('badra',C.c_int,[P,C.c_int]),('badwa',C.c_int,[P,C.c_int]),('badclr',None,[P]),
 ('ints',C.c_uint64,[P,C.c_int]),('spcon',C.c_int,[P]),('instrs',C.c_uint64,[P]),('hn',C.c_uint32,[P]),('hv',C.POINTER(C.c_ubyte),[P]),('ht',C.POINTER(C.c_uint64),[P]),('hclr',None,[P]),('psw',C.c_int,[P]),('alias',None,[P,C.c_int]),('rxd',C.c_int,[P,C.c_ubyte,C.c_int,C.c_int]),('echo',None,[P,C.c_int]),('baud',C.c_int,[P]),('txend',C.c_uint64,[P]),('slow',None,[P,C.c_int]),('rxov',C.c_uint64,[P]),('mask1',C.c_int,[P])]:
    f=getattr(L,'emu_'+n);f.restype=r;f.argtypes=a
MS=6000  # тактов состояния в 1 мс при 12 МГц
class ECU:
    """rom: 64 КБ; ram: диапазоны внешнего ОЗУ"""
    def __init__(s,rom,ram=((0x200,0x1fff),),rom_lo=0x2000):
        s.e=L.emu_new();s.m=L.emu_mem(s.e);s.k=L.emu_kind(s.e);s.rom=rom
        for a in range(rom_lo,65536):s.m[a]=rom[a];s.k[a]=2
        for lo,hi in ram:
            for a in range(lo,hi+1):s.k[a]=1;s.m[a]=(a*37+11)&255
        for a in range(0x100,0x200):s.k[a]=3
        s.rpm=0;s.next_seg=None;s.seg=0
        L.emu_port2(s.e,0xff);L.emu_port1(s.e,0xff);L.emu_port0(s.e,0xff)
        L.emu_reset(s.e);L.emu_slow(s.e,int(os.environ.get('SLOW','0')))
    def __del__(s):
        try:L.emu_free(s.e)
        except Exception:pass
    def w(s,a):return s.m[a]|s.m[a+1]<<8
    def sw(s,a,v):s.m[a]=v&255;s.m[a+1]=v>>8
    now=property(lambda s:L.emu_now(s.e))
    def run(s,ms=0,states=None,bp=0):
        end=s.now+(int(ms*MS) if states is None else states)
        while s.now<end:
            t=end
            if s.next_seg is not None:t=min(t,s.next_seg)
            r=L.emu_run(s.e,t,bp)
            if r:return r
            if s.next_seg is not None and s.now>=s.next_seg:s.segment()
        return 0
    def segment(s):s.next_seg=None
