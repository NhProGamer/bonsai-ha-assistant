#!/usr/bin/env python3
"""Requantize the MTP (nextn) layer of a GGUF to another type (default Q4_0), keeping every other tensor.

The 9B MTP head ships in Q8_0 (247 MiB, ~13% of the PTQ1_0 model read per drafted token); the 27B head
ships in Q4_0. usage: requant_mtp.py IN.gguf OUT.gguf [Q4_0|Q5_0|Q8_0]
"""
import os, sys
import numpy as np
import gguf
from gguf import GGUFReader, GGUFWriter, GGUFValueType, GGMLQuantizationType as QT
from gguf.quants import quantize, dequantize

src, dst = sys.argv[1:3]
qt = QT[sys.argv[3]] if len(sys.argv) > 3 else QT.Q4_0
r = GGUFReader(src)
arch = r.fields["general.architecture"].contents()
nl = int(r.fields[f"{arch}.block_count"].contents())
prefix = f"blk.{nl - 1}."

w = GGUFWriter(dst, arch=arch, use_temp_file=False)
for key, f in r.fields.items():
    if key.startswith("GGUF.") or key == "general.architecture":
        continue
    vt = f.types[0]
    if vt == GGUFValueType.ARRAY:
        w.add_key_value(key, f.contents(), vt, sub_type=f.types[-1])
    else:
        w.add_key_value(key, f.contents(), vt)

out = []
for t in r.tensors:
    data, ttype = t.data, t.tensor_type
    if (t.name.startswith(prefix) or os.environ.get("REQUANT_ALL")) and ttype in (QT.Q8_0, QT.F16, QT.F32) and len(t.shape) == 2:
        f32 = dequantize(np.asarray(data), ttype).astype(np.float32)
        data, ttype = quantize(f32, qt), qt
        print(f"{t.name}: {t.tensor_type.name} -> {qt.name}")
    out.append((t.name, data, ttype))
for name, data, ttype in out:
    w.add_tensor_info(name, data.shape, data.dtype, data.nbytes, raw_dtype=ttype)
w.write_header_to_file(); w.write_kv_data_to_file(); w.write_ti_data_to_file()
for name, data, ttype in out:
    w.write_tensor_data(data)
w.close()
print("wrote", dst)
