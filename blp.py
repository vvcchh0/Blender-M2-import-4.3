"""Minimal BLP1/BLP2 texture decoder for the M2 importer.

Supports the formats produced by wow.export RAW exports:
  - BLP2 encoding 1 (palette + separate alpha plane), 2 (DXT1/3/5), 3 (BGRA)
  - BLP1 encoding 1 (palette + alpha plane) and 5 (BGRA)
Only mip level 0 is decoded.
"""

import struct


def _expand_rgb565(v):
    r = (v >> 11) & 0x1F
    g = (v >> 5) & 0x3F
    b = v & 0x1F
    return (r << 3 | r >> 2, g << 2 | g >> 4, b << 3 | b >> 2)


def _decode_dxt1(data, w, h):
    out = bytearray(w * h * 4)
    blocks_x = (w + 3) // 4
    blocks_y = (h + 3) // 4
    for by in range(blocks_y):
        for bx in range(blocks_x):
            off = (by * blocks_x + bx) * 8
            c0, c1 = struct.unpack_from('<HH', data, off)
            bits = struct.unpack_from('<I', data, off + 4)[0]
            p0 = _expand_rgb565(c0)
            p1 = _expand_rgb565(c1)
            if c0 > c1:
                pal = [p0, p1,
                       ((2 * p0[0] + p1[0]) // 3, (2 * p0[1] + p1[1]) // 3, (2 * p0[2] + p1[2]) // 3),
                       ((p0[0] + 2 * p1[0]) // 3, (p0[1] + 2 * p1[1]) // 3, (p0[2] + 2 * p1[2]) // 3)]
            else:
                pal = [p0, p1,
                       ((p0[0] + p1[0]) // 2, (p0[1] + p1[1]) // 2, (p0[2] + p1[2]) // 2),
                       (0, 0, 0)]
            for py in range(4):
                for px in range(4):
                    idx = (bits >> (2 * (py * 4 + px))) & 3
                    x, y = bx * 4 + px, by * 4 + py
                    if x < w and y < h:
                        r, g, b = pal[idx]
                        a = 255 if not (c0 <= c1 and idx == 3) else 0
                        out[(y * w + x) * 4:(y * w + x) * 4 + 4] = bytes((r, g, b, a))
    return bytes(out)


def _decode_dxt3(data, w, h):
    out = bytearray(w * h * 4)
    blocks_x = (w + 3) // 4
    blocks_y = (h + 3) // 4
    for by in range(blocks_y):
        for bx in range(blocks_x):
            off = (by * blocks_x + bx) * 16
            alpha = struct.unpack_from('<Q', data, off)[0]
            c0, c1 = struct.unpack_from('<HH', data, off + 8)
            bits = struct.unpack_from('<I', data, off + 12)[0]
            p0 = _expand_rgb565(c0)
            p1 = _expand_rgb565(c1)
            if c0 > c1:
                pal = [p0, p1,
                       ((2 * p0[0] + p1[0]) // 3, (2 * p0[1] + p1[1]) // 3, (2 * p0[2] + p1[2]) // 3),
                       ((p0[0] + 2 * p1[0]) // 3, (p0[1] + 2 * p1[1]) // 3, (p0[2] + 2 * p1[2]) // 3)]
            else:
                pal = [p0, p1,
                       ((p0[0] + p1[0]) // 2, (p0[1] + p1[1]) // 2, (p0[2] + p1[2]) // 2),
                       (0, 0, 0)]
            for py in range(4):
                for px in range(4):
                    idx = (bits >> (2 * (py * 4 + px))) & 3
                    a = ((alpha >> (4 * (py * 4 + px))) & 0xF) * 17
                    x, y = bx * 4 + px, by * 4 + py
                    if x < w and y < h:
                        r, g, b = pal[idx]
                        out[(y * w + x) * 4:(y * w + x) * 4 + 4] = bytes((r, g, b, a))
    return bytes(out)


def _decode_dxt5(data, w, h):
    out = bytearray(w * h * 4)
    blocks_x = (w + 3) // 4
    blocks_y = (h + 3) // 4
    for by in range(blocks_y):
        for bx in range(blocks_x):
            off = (by * blocks_x + bx) * 16
            a0, a1 = data[off], data[off + 1]
            abits = struct.unpack_from('<Q', data, off + 2)[0]
            c0, c1 = struct.unpack_from('<HH', data, off + 8)
            bits = struct.unpack_from('<I', data, off + 12)[0]
            apal = [a0, a1]
            if a0 > a1:
                for i in range(1, 7):
                    apal.append(((7 - i) * a0 + i * a1) // 7)
            else:
                for i in range(1, 5):
                    apal.append(((5 - i) * a0 + i * a1) // 5)
                apal += [0, 255]
            p0 = _expand_rgb565(c0)
            p1 = _expand_rgb565(c1)
            if c0 > c1:
                pal = [p0, p1,
                       ((2 * p0[0] + p1[0]) // 3, (2 * p0[1] + p1[1]) // 3, (2 * p0[2] + p1[2]) // 3),
                       ((p0[0] + 2 * p1[0]) // 3, (p0[1] + 2 * p1[1]) // 3, (p0[2] + 2 * p1[2]) // 3)]
            else:
                pal = [p0, p1,
                       ((p0[0] + p1[0]) // 2, (p0[1] + p1[1]) // 2, (p0[2] + p1[2]) // 2),
                       (0, 0, 0)]
            for py in range(4):
                for px in range(4):
                    idx = (bits >> (2 * (py * 4 + px))) & 3
                    ai = (abits >> (3 * (py * 4 + px))) & 7
                    x, y = bx * 4 + px, by * 4 + py
                    if x < w and y < h:
                        r, g, b = pal[idx]
                        out[(y * w + x) * 4:(y * w + x) * 4 + 4] = bytes((r, g, b, apal[ai]))
    return bytes(out)


def _decode_palette(data, w, h, alpha_bits, palette, alpha_plane):
    out = bytearray(w * h * 4)
    for i in range(w * h):
        idx = data[i]
        b, g, r, a = palette[idx]
        if alpha_bits == 1:
            byte = alpha_plane[i // 8]
            a = 255 if (byte & (1 << (i % 8))) else 0
        elif alpha_bits == 4:
            byte = alpha_plane[i // 2]
            a = (byte & 0x0F) << 4 if i % 2 == 0 else byte & 0xF0
        elif alpha_bits == 8:
            a = alpha_plane[i]
        else:
            a = 255
        out[i * 4:i * 4 + 4] = bytes((r, g, b, a))
    return bytes(out)


def decode_blp(data, mip=0):
    """Decode BLP1/BLP2 data; returns (width, height, rgba_bytes).

    Only mip level `mip` is decoded (default: level 0, the full resolution).
    """
    magic = data[:4]
    if magic == b'BLP2':
        version, packed, width, height = struct.unpack_from('<IIII', data, 4)
        if version != 1:
            raise ValueError('Unsupported BLP2 version %d' % version)
        encoding = packed & 0xFF
        alpha_bits = (packed >> 8) & 0xFF
        alpha_encoding = (packed >> 16) & 0xFF
        offsets = struct.unpack_from('<16I', data, 0x14)
        sizes = struct.unpack_from('<16I', data, 0x54)
        if mip >= len(offsets) or offsets[mip] == 0:
            raise ValueError('BLP2 mip level %d not present' % mip)
        w = max(1, width >> mip)
        h = max(1, height >> mip)
        raw = data[offsets[mip]:offsets[mip] + sizes[mip]]
        if encoding == 2:
            if alpha_bits > 1 and alpha_encoding == 7:
                return w, h, _decode_dxt5(raw, w, h)
            if alpha_bits > 1:
                return w, h, _decode_dxt3(raw, w, h)
            return w, h, _decode_dxt1(raw, w, h)
        if encoding == 1:
            palette = struct.unpack_from('<256B', data, 0x94)
            pal = [tuple(palette[i*4:i*4+4]) for i in range(256)]
            alpha_size = (w * h * alpha_bits + 7) // 8 if alpha_bits else 0
            return w, h, _decode_palette(raw, w, h, alpha_bits, pal, raw[len(raw)-alpha_size:])
        if encoding == 3:
            n = w * h
            out = bytearray(n * 4)
            for i in range(n):
                b, g, r, a = raw[i*4:i*4+4]
                out[i*4:i*4+4] = bytes((r, g, b, a))
            return w, h, bytes(out)
        raise ValueError('Unsupported BLP2 encoding %d' % encoding)

    if magic == b'BLP1':
        encoding, alpha_bits, alpha_type, has_mips, width, height = struct.unpack_from('<6I', data, 8)
        offsets = struct.unpack_from('<16I', data, 0x20)
        sizes = struct.unpack_from('<16I', data, 0x60)
        if mip >= len(offsets) or offsets[mip] == 0:
            raise ValueError('BLP1 mip level %d not present' % mip)
        w = max(1, width >> mip)
        h = max(1, height >> mip)
        palette = struct.unpack_from('<1024B', data, 0x200)
        pal = [tuple(palette[i*4:i*4+4]) for i in range(256)]
        raw = data[offsets[mip]:offsets[mip] + sizes[mip]]
        if encoding == 1:
            alpha_size = (w * h * alpha_bits + 7) // 8 if alpha_bits else 0
            return w, h, _decode_palette(raw, w, h, alpha_bits, pal, raw[len(raw)-alpha_size:])
        if encoding == 5:
            n = w * h
            out = bytearray(n * 4)
            for i in range(n):
                b, g, r, a = raw[i*4:i*4+4]
                out[i*4:i*4+4] = bytes((r, g, b, a))
            return w, h, bytes(out)
        raise ValueError('Unsupported BLP1 encoding %d' % encoding)

    raise ValueError('Not a BLP file: %r' % magic)


def decode_blp_file(path, mip=0):
    with open(path, 'rb') as f:
        return decode_blp(f.read(), mip)
