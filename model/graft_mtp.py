#!/usr/bin/env python3
"""Graft the MTP (nextn) layer of one GGUF onto another GGUF of the same model.

Bonsai ships the 9B MTP head only inside the PQ2_0 file. The base weights of
PTQ1_0 and PQ2_0 are the same ternary values, so the MTP layer (stored in Q8_0,
outside the Hadamard-folded set) can be appended to the faster PTQ1_0 pack.

usage: graft_mtp.py BASE.gguf MTP_DONOR.gguf OUT.gguf
"""
import sys
import gguf
from gguf import GGUFReader, GGUFWriter, GGUFValueType

base_p, donor_p, out_p = sys.argv[1:4]
base, donor = GGUFReader(base_p), GGUFReader(donor_p)
arch = base.fields["general.architecture"].contents()

donor_kv = {k: f for k, f in donor.fields.items()}
base_names = {t.name for t in base.tensors}
extra = [t for t in donor.tensors if t.name not in base_names]
print(f"grafting {len(extra)} tensors: {sorted({t.name.split('.')[1] for t in extra})} blocks")

w = GGUFWriter(out_p, arch=arch, use_temp_file=False)
override = {
    f"{arch}.block_count": donor_kv[f"{arch}.block_count"],
    f"{arch}.nextn_predict_layers": donor_kv[f"{arch}.nextn_predict_layers"],
}


def copy_field(key, field):
    vt = field.types[0]
    if vt == GGUFValueType.ARRAY:
        sub = field.types[-1]
        w.add_key_value(key, field.contents(), vt, sub_type=sub)
    else:
        w.add_key_value(key, field.contents(), vt)


for key, field in base.fields.items():
    if key.startswith("GGUF.") or key == "general.architecture":
        continue
    copy_field(key, override.pop(key, field))
for key, field in override.items():  # keys absent from base
    copy_field(key, field)

for t in list(base.tensors) + extra:
    w.add_tensor_info(t.name, t.data.shape,
                      t.data.dtype, t.data.nbytes, raw_dtype=t.tensor_type)
w.write_header_to_file()
w.write_kv_data_to_file()
w.write_ti_data_to_file()
for t in list(base.tensors) + extra:
    w.write_tensor_data(t.data)
w.close()
print("wrote", out_p)
