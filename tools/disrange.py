import sys, pefile, capstone
pe = pefile.PE(sys.argv[1], fast_load=True); base = pe.OPTIONAL_HEADER.ImageBase; data = pe.__data__
start, length = int(sys.argv[2], 16), int(sys.argv[3])
text = next(s for s in pe.sections if s.Name.startswith(b'.text')); code = text.get_data(); tva = text.VirtualAddress
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64); md.detail = True
def s_at(r):
    try:
        o = pe.get_offset_from_rva(r); t = data[o:data.find(b'\0', o)]
        return t.decode() if 3 < len(t) < 100 and all(32 <= b < 127 or b in (9, 10) for b in t) else None
    except Exception: return None
for ins in md.disasm(code[start - tva:start - tva + length], base + start):
    note = ''
    for op in ins.operands:
        if op.type == capstone.x86.X86_OP_MEM and op.mem.base == capstone.x86.X86_REG_RIP:
            t = ins.address + ins.size + op.mem.disp - base; st = s_at(t)
            note = f'   ; {st!r}' if st else f'   ; rva {t:#x}'
    print(f'{ins.address - base:#x}  {ins.mnemonic} {ins.op_str}{note}')
