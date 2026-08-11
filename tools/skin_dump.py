#!/usr/bin/env python3
"""Standalone .skin parser for study / debugging (no Blender required).

Usage: python skin_dump.py path/to/malygos00.skin [--raw]

The .skin file describes how the M2 vertex array is split into submeshes:
  - indices:    vertex indices into the parent M2 vertex array
  - triangles:  triangle corner indices into the `indices` array
  - properties: 1-byte per-vertex properties (v272)
  - submeshes:  M2SkinSection records (48 bytes each)
  - texture_units: M2Batch records (24 bytes each)
  - bone_count: number of bones referenced by this skin
"""

import argparse
import struct


def parse_skin(path):
    with open(path, 'rb') as f:
        d = f.read()
    if d[:4] != b'SKIN':
        raise ValueError('Not a SKIN file: %r' % d[:4])
    pos = 4

    def arr():
        nonlocal pos
        c, o = struct.unpack_from('<ii', d, pos)
        pos += 8
        return c, o

    idx_cnt, idx_ofs = arr()
    tri_cnt, tri_ofs = arr()
    prop_cnt, prop_ofs = arr()
    sub_cnt, sub_ofs = arr()
    unit_cnt, unit_ofs = arr()
    bone_count = struct.unpack_from('<I', d, pos)[0]
    pos += 4
    header_end = pos

    indices = struct.unpack_from('<%dH' % idx_cnt, d, idx_ofs)
    triangles = struct.unpack_from('<%dH' % tri_cnt, d, tri_ofs)
    properties = struct.unpack_from('<%dB' % prop_cnt, d, prop_ofs)

    submeshes = []
    for i in range(sub_cnt):
        o = sub_ofs + i * 48
        (submesh_id, level, vertex_start, vertex_count,
         triangle_start, triangle_count, bone_count_s,
         bone_start, bone_influences, center_bone) = struct.unpack_from('<10H', d, o)
        center = struct.unpack_from('<3f', d, o + 20)
        sort_center = struct.unpack_from('<3f', d, o + 32)
        sort_radius = struct.unpack_from('<f', d, o + 44)[0]
        submeshes.append(dict(
            submesh_id=submesh_id, level=level,
            vertex_start=vertex_start, vertex_count=vertex_count,
            triangle_start=triangle_start, triangle_count=triangle_count,
            bone_count=bone_count_s, bone_start=bone_start,
            bone_influences=bone_influences, center_bone=center_bone,
            center=center, sort_center=sort_center, sort_radius=sort_radius,
        ))

    units = []
    for i in range(unit_cnt):
        o = unit_ofs + i * 24
        (flags, priority, shader_id, skin_section, flags2, color_index,
         material_index, material_layer, texture_count, texture_combo,
         coord_combo, weight_combo, transform_combo) = struct.unpack_from(
             '<BbHHHHHHHHHHH', d, o)
        units.append(dict(
            flags=flags, priority=priority, shader_id=shader_id,
            skin_section=skin_section, flags2=flags2, color_index=color_index,
            material_index=material_index, material_layer=material_layer,
            texture_count=texture_count, texture_combo=texture_combo,
            coord_combo=coord_combo, weight_combo=weight_combo,
            transform_combo=transform_combo,
        ))

    return dict(
        path=path, size=len(d), header_end=header_end,
        indices=indices, triangles=triangles, properties=properties,
        bone_count=bone_count, submeshes=submeshes, units=units,
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('skin')
    ap.add_argument('--raw', action='store_true', help='print raw arrays too')
    args = ap.parse_args()

    s = parse_skin(args.skin)
    print('file : %s (%d bytes)' % (s['path'], s['size']))
    print('indices  : %d @ header' % len(s['indices']))
    print('triangles: %d (3 per face -> %d faces)' % (len(s['triangles']), len(s['triangles']) // 3))
    print('props    : %d (1 byte/vertex)' % len(s['properties']))
    print('bones    : %d' % s['bone_count'])
    print('submeshes: %d' % len(s['submeshes']))
    for i, sm in enumerate(s['submeshes']):
        print('  [%d] id=%d level=%d verts=%d..%d tris=%d..%d bones=%d@%d influence=%d center=%s' % (
            i, sm['submesh_id'], sm['level'],
            sm['vertex_start'], sm['vertex_start'] + sm['vertex_count'],
            sm['triangle_start'], sm['triangle_start'] + sm['triangle_count'],
            sm['bone_count'], sm['bone_start'], sm['bone_influences'],
            tuple(round(x, 3) for x in sm['center'])))
    print('texture units: %d' % len(s['units']))
    for i, u in enumerate(s['units']):
        print('  [%d] shader=%d section=%d mat=%d texCount=%d combo=%d coord=%d weight=%d transform=%d flags=%d/%d' % (
            i, u['shader_id'], u['skin_section'], u['material_index'],
            u['texture_count'], u['texture_combo'], u['coord_combo'],
            u['weight_combo'], u['transform_combo'], u['flags'], u['flags2']))
    if args.raw:
        print('indices[:32]   :', s['indices'][:32])
        print('triangles[:32] :', s['triangles'][:32])
        print('properties[:32]:', s['properties'][:32])


if __name__ == '__main__':
    main()
