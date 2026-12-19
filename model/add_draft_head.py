#!/usr/bin/env python3
"""Add a trimmed MTP draft head (FR-Spec style) to a Bonsai MTP GGUF.

blk.{L}.nextn.draft_head.weight = rows of output.weight for the K most frequent tokens (corpus counts, then the
lowest BPE ids), blk.{L}.nextn.draft_head_ids = those token ids (I32). The rows are copied as stored (PTQ1_0,
Hadamard-folded like output.weight), so the name is appended to prism.hadamard.weight_names. The target model still
verifies every draft: this only limits which tokens the head can propose.
usage: add_draft_head.py IN.gguf counts.json K OUT.gguf
"""
import json, sys
import numpy as np
from gguf import GGUFReader, GGUFWriter, GGUFValueType, GGMLQuantizationType as QT

src, counts_p, K, dst = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
r = GGUFReader(src)
arch = r.fields["general.architecture"].contents()
L = int(r.fields[f"{arch}.block_count"].contents()) - 1
out_t = next(t for t in r.tensors if t.name == "output.weight")
n_vocab = int(out_t.shape[1])

counts = json.load(open(counts_p))["counts"]
ids, seen = [], set()
for tid, _ in counts:
    if tid < n_vocab and tid not in seen and len(ids) < K:
        ids.append(tid); seen.add(tid)
for tid in range(n_vocab):
    if len(ids) >= K: break
    if tid not in seen:
        ids.append(tid); seen.add(tid)
ids = np.array(sorted(ids), dtype=np.int32)
rows = np.asarray(out_t.data)[ids]           # [K, bytes per row]
print(f"draft head: {K} of {n_vocab} rows, {rows.nbytes/2**20:.1f} MiB vs {np.asarray(out_t.data).nbytes/2**20:.1f} MiB")

dh_name, id_name = f"blk.{L}.nextn.draft_head.weight", f"blk.{L}.nextn.draft_head_ids.weight"
w = GGUFWriter(dst, arch=arch, use_temp_file=False)
for key, f in r.fields.items():
    if key.startswith("GGUF.") or key == "general.architecture":
        continue
    vt = f.types[0]
    val = f.contents()
    if key == "prism.hadamard.weight_names":
        val = list(val) + [dh_name]
    if vt == GGUFValueType.ARRAY:
        w.add_key_value(key, val, vt, sub_type=f.types[-1])
    else:
        w.add_key_value(key, val, vt)
tensors = [(t.name, np.asarray(t.data), t.tensor_type) for t in r.tensors]
tensors += [(dh_name, rows, out_t.tensor_type), (id_name, ids, QT.I32)]
for name, data, tt in tensors:
    w.add_tensor_info(name, data.shape, data.dtype, data.nbytes, raw_dtype=tt)
w.write_header_to_file(); w.write_kv_data_to_file(); w.write_ti_data_to_file()
for name, data, tt in tensors:
    w.write_tensor_data(data)
w.close()
print("wrote", dst)
