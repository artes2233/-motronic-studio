"""Live maps for Siemens MS41 and MS41.3: our own addition to the factory program (build_zerocal.py puts it into zerocal.json, build_blocks.py takes the places in RAM from here).
What it does. At every start the main tables are copied from the flash into DC36-E31F, 1770 bytes of RAM that no instruction of either program names. The program hands the place of
a table to its look-up functions as a number in the instruction MOV R12, #place, and the same functions read RAM just as well, so for a copied table only that number changes.
The factory question of the workshop tester 07 00 (write to memory) takes DC20-DC35 alone; its limit is moved to E31F, and its loop writes whole words, so the engine never meets half
of a number. The read-back in the answer, the checks of the message and everything else are the factory's.
No image is needed here: the old bytes are a few instructions, and the checksum of the program follows from the changed bits alone, CRC being linear.
Speed. After an answer the line goes over to the speed in the byte E31E, if it is not 0: 12 MHz / 32 / (byte + 1), so 1 is 187500 baud and 38 the factory's 9600. A byte without its
stop bit, which is what a tester at 9600 looks like at 187500, clears it and brings 9600 back, so a broken connection can always be opened anew.
Stream. While the byte E31F is not 0 the program sends a frame by itself every 10 ms: 12, length, 5A, a counter, the cells of the map tracker (CELLS), the sum of all by XOR. It goes out by
the factory's own routine, byte after byte without the processor. A question of the workshop tester stops the stream and is answered as always.
Questions. The factory task looks at the line every 40 ms (MS41) and wants 30 ms of silence before and after a question. While the speed is raised it looks every 10 ms and wants none.
Addresses are those the program sees; in the file bit 14 is turned over."""
import json, pathlib, struct
ROOM, FIRST, LAST, SPEED, STREAM, COUNT = 0x3E000, 0xDC36, 0xE320, 0xE31E, 0xE31F, 0xE31C
CELLS = {id: json.load(open(pathlib.Path(__file__).resolve().parents[3]/'docs/blocks'/f'maps_{id}.json', encoding='utf-8'))['watch'] for id in ('ms41', 'ms41_3')}
w = lambda v: struct.pack('<H', v & 0xFFFF)
go = lambda a: b'\xFA' + bytes([a >> 16]) + w(a) # JMPS
# place in the calibration, bytes, the instructions that name it. Order: words first.
PROG = {
    'ms41': dict(mark='FOMS41-S1', limit=0x23816, sent=(0x2FEC6, 0xF18E), stray=(0x2FF3E,), task=(0x226DC, 0x227E4, 0xFB56), meter=(0x267A8, 0xFAFA), crc=(0x2050, 0x29D5), parts=((0x2100, 0x36AE), (0x4000, 0x5E80), (0x20000, 0x32816)), tables=(
        (0x2B4A, 512, ()), (0x9F8, 384, (0x2F9B4, 0x2FA5A)), (0xBCC, 384, (0x2F9C0, 0x2FA1A)), (0xE26, 192, (0x2FA6A,)), (0x11C8, 192, (0x2FA04,)), (0xD4E, 16, (0x2FA4A,)), (0x59C, 8, (0x25466, 0x2C908)),
        (0x17F4, 24, (0x2D4F4, 0x3031E)), (0x1D8A, 12, (0x2D424,)), (0x1F30, 16, (0x2F992,)), (0x1B42, 16, (0x2ED8E,)), (0x1EE4, 6, (0x2D3C8,)))),
    'ms41_3': dict(mark='FOMS413-S1', limit=0x247FE, sent=(0x3D3AC, 0xF732), stray=(0x3D428,), task=(0x2350C, 0x23614, 0xFCAC), meter=(0x29E34, 0xFC50), crc=None, parts=(), tables=( # the checksum of its program does not add up in the file as published, so it is not in force: left as it is
       
        (0x2AD6, 512, ()), (0x369E, 800, (0x3C95A, 0x3CA00)), (0x3CDE, 400, (0x3CA0C,)), (0x368A, 20, (0x3C9F0,)), (0x6C2, 8, (0x27168, 0x351A0)), (0x17BE, 24, (0x35F88, 0x3A640)))),
}
file = lambda a: a ^ 0x4000
def places(id):
    """(place in the calibration, bytes, place in RAM)"""
    ram, out = FIRST, []
    for at, n, _ in PROG[id]['tables']: out.append((at, n, ram)); ram += n
    assert ram <= COUNT and all(r % 2 == 0 for *_, r in out)
    return out
def chunks(id):
    """For blocks.json: from and to in the file, place in RAM."""
    return [[file(0x10000 + at), file(0x10000 + at) + n, ram] for at, n, ram in places(id)]
def stream(id):
    """The cells of a frame, place and bytes. MS41.3 keeps some of them elsewhere; the same list stands in ms41.inc (cell)."""
    moved = ((0xEC80, 0xED8F, 0x2C2), (0xED90, 0xEDC9, 0x334), (0xEDCA, 0xEF72, 0x3A6), (0xF082, 0xF0E0, 0x3DA), (0xF0E6, 0xF190, 0x5A4), (0xFACA, 0xFB56, 0x156)) if id == 'ms41_3' else ()
    out = []
    for a, n in CELLS[id]:
        for i in range(a, a + n):
            q = i + next((by for lo, hi, by in moved if lo <= i <= hi), 0)
            if out and out[-1][0] + out[-1][1] == q: out[-1][1] += 1
            else: out.append([q, 1])
    return out
def insert(id):
    """Mark, list of the copies, code. Returns the bytes and where in them the program is sent: copying, write loop, end of an answer, a broken byte, the end and the beginning of the task that answers."""
    P, L = PROG[id], places(id); hook, cell = P['meter']; back = P['limit'] + 0x7C # the end of the factory loop
    head = P['mark'].encode().ljust(16, b'\0') + w(len(L)) + b''.join(w(x) for t in L for x in t); base = (ROOM + len(head)) & 0xFFFF
    code, at, jumps, calls = bytearray(), {}, [], []
    def e(h, to=None):
        code.extend(bytes.fromhex(h))
        if to: jumps.append((len(code), to, len(bytes.fromhex(h))))
    for t, n, ram in L: code.extend(b'\xE6\xFC' + w(ram) + b'\xE6\xFD' + w(t) + b'\xE6\xFE' + w(n // 2) + b'\xCA\0\0\0'); calls.append(len(code) - 2) # R12 to, R13 from, R14 words, call
    code.extend(b'\xF6\x8E' + w(SPEED) + b'\xE6\xF4' + w(L[0][2]) + b'\xF6\xF4' + w(cell) + b'\xDB\0') # the place of the air meter curve, as the factory code told it here
    for q in calls: code[q:q + 2] = w(base + len(code))
    e('A758A7A7'); e('C8CD'); e('08D2'); e('08C2'); e('28E1'); e('3DFB'); e('CB00') # watchdog; word by word
    loop = len(code)
    e('E6F828E4'); e('E10C'); e('0D00', 'more')               # R8 the numbers of the message, RL6 how many are written, R9 the place
    at['next'] = len(code); e('8AF90000', 'byte'); e('F3F827E4'); e('218C'); e('4982'); e('8D00', 'byte') # an odd place or the last byte: one byte
    e('9988'); e('9998'); e('B849'); e('A859'); e('4054'); e('3D00', 'bad'); e('0892'); e('E024'); e('09C2'); e('0D00', 'count') # else a word, read back
    at['byte'] = len(code); e('9988'); e('B989'); e('A9A9'); e('41A8'); e('3D00', 'bad'); e('0891'); e('E014'); e('09C1')
    at['count'] = len(code); e('04F400EA'); e('E005'); e('14F502EA') # the address in the answer
    at['more'] = len(code); e('43FC27E4'); e('8D00', 'next'); e('E118'); e('0D00', 'done')
    at['bad'] = len(code); e('E128'); at['done'] = len(code); e('F7F828E5'); code.extend(b'\xFA\x02' + w(back))
    tail = [len(code)]; a, lock = P['sent']; task, send, quiet = P['task'] # the last byte of an answer has gone: the speed, then what stood here
    code.extend(b'\xC2\xF4' + w(SPEED) + b'\x2D\x06' + b'\xF6\xF4\xB4\xFE' + b'\xE6\xF4\x1E\0' + b'\xF6\xF4' + w(quiet) + b'\xF3\xF8' + w(lock) + go(a + 4))
    for a in P['stray']: tail.append(len(code)); code.extend(b'\xF2\xF4' + w(SPEED) + b'\x2D\x04' + b'\xE6\x5A\x26\x00' + b'\xF6\x8E' + w(SPEED) + bytes.fromhex('1AD80007') + go(a + 4))
    tail.append(len(code)); code.extend(b'\xC2\xF4' + w(SPEED) + b'\x2D\x03\xE0\x14\xF6\xF4\x4C\xE6\xF2\xF4\x4C\xE6' + go(task + 0xF0)) # how soon the task comes back
    tail.append(len(code)); mem = lambda a, b, n: (b'\xF2\xF4' + w(a) + b'\xF6\xF4' + w(b)) if n == 2 else (b'\xF3\xF8' + w(a) + b'\xF7\xF8' + w(b))
    code.extend(b'\xF3\xF8' + w(SPEED)); e('2D00', 'old'); e('9A6F0040', 'old'); e('8A6F00F0', 'old'); e('8A6F0080', 'old') # the factory's speed; nobody has opened the line; still sending
    e('8A6F0010', 'asked'); code.extend(b'\xF3\xF8' + w(STREAM)); e('2D00', 'old'); e('9A6F0020', 'frame')
    code.extend(b'\xF7\x8E' + w(STREAM)); at['old'] = len(code); code.extend(bytes.fromhex('8A6F02F0') + go(task + 8) + go(task + 4)) # a question is on its way
    at['asked'] = len(code); code.extend(b'\xF7\x8E' + w(STREAM) + go(task + 0x28)) # it is here: answer at once
    at['frame'] = len(code); e('E014'); code.extend(b'\x04\xF4' + w(COUNT) + mem(COUNT, 0xE523, 1)); to = 0xE524
    for a, n in stream(id):
        while n: k = 2 if n > 1 and a % 2 == 0 and to % 2 == 0 else 1; code.extend(mem(a, to, k)); a += k; to += k; n -= k
    code.extend(b'\xE7\xF8' + w(to + 1 - 0xE520) + b'\xF7\xF8\x21\xE5' + b'\xE7\xF8\x5A\0' + b'\xF7\xF8\x22\xE5' + b'\xDA' + go(send)[1:] + go(task + 0x66)) # and the line stays open
    for end, to, size in jumps:
        r = (at[to] - end) // 2; assert -128 <= r < 128; code[end - (2 if size == 4 else 1)] = r & 255
    return head + bytes(code), ROOM + len(head), ROOM + len(head) + loop, [ROOM + len(head) + t for t in tail]
def patch(id):
    """[(place the program sees, old bytes, new bytes)]"""
    P = PROG[id]; body, start, loop, tail = insert(id); hook, cell = P['meter']; lim = P['limit']; first = P['tables'][0][0]
    out = [(ROOM, b'\xFF' * len(body), body), (hook, b'\xE6\xF4' + w(first) + b'\xF6\xF4' + w(cell), go(start) + b'\xCC\0\xCC\0'), (lim, b'\x46\xF4' + w(FIRST), b'\x46\xF4' + w(LAST)), (lim + 0x3A, bytes.fromhex('E6F828E4'), go(loop))]
    task = P['task'][0]; out += [(P['sent'][0], b'\xF3\xF8' + w(P['sent'][1]), go(tail[0]))] + [(a, bytes.fromhex('1AD80007'), go(t)) for a, t in zip(P['stray'], tail[1:])] + [(task + 0xEC, bytes.fromhex('F2F44CE6'), go(tail[-2])), (task, bytes.fromhex('9A6F02F0'), go(tail[-1]))]
    for (at, n, ram), (_, _, refs) in zip(places(id), P['tables']): out += [(r, b'\xE6\xFC' + w(at), b'\xE6\xFC' + w(ram)) for r in refs]
    diff = {a + i: x ^ y for a, old, new in out for i, (x, y) in enumerate(zip(old, new))}; v = 0
    for a, b in P['parts']:
        for i in range(a, b):
            v ^= diff.get(i, 0)
            for _ in range(8): v = v >> 1 ^ 0xA001 if v & 1 else v >> 1
    if P['crc']: at, was = P['crc']; out.append((at, w(was), w(was ^ v)))
    return sorted((file(a), o, n) for a, o, n in out)
def kit(id): return dict(block=id, rev='S1', baud=187500, mark=PROG[id]['mark'], patch=[[a, o.hex(), n.hex()] for a, o, n in patch(id)])
