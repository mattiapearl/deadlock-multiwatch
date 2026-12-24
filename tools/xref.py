"""xref.py <dll> <string|hex rva> : list code sites with a RIP-relative reference to the string / rva."""
import sys, struct, pefile
pe = pefile.PE(sys.argv[1], fast_load=True); d = pe.__data__
a = sys.argv[2]
if a.startswith('0x'): target = int(a, 16)
else:
    o = d.find(b'\0' + a.encode() + b'\0') + 1; target = pe.get_rva_from_offset(o)
print('target rva', hex(target))
text = next(s for s in pe.sections if s.Name.startswith(b'.text')); code = text.get_data(); tva = text.VirtualAddress
import numpy as np
arr = np.frombuffer(code, dtype=np.uint8)
n = len(code) - 4
disp = (arr[:n].astype(np.int64) | (arr[1:n+1].astype(np.int64) << 8) | (arr[2:n+2].astype(np.int64) << 16) | (arr[3:n+3].astype(np.int64) << 24))
disp = np.where(disp >= 2**31, disp - 2**32, disp)
pos = np.arange(n, dtype=np.int64) + tva
for extra in (4, 5, 8):   # disp32 at end of instruction, or followed by imm8 / imm32
    hits = np.nonzero(pos + extra + disp == target)[0]
    for h in hits[:40]: print(f'  disp at rva {h + tva:#x} (+{extra})  prev bytes {code[max(0,h-3):h].hex()}')
