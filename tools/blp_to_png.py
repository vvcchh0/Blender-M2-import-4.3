#!/usr/bin/env python3
"""Standalone BLP -> PNG converter (no Blender required).

Usage: python blp_to_png.py path/to/malygos1.blp [out.png] [--mip N]

Reuses the add-on's pure-Python blp.py decoder and writes a PNG with the
standard library only.  Run it from anywhere; it locates blp.py relative to
this script.
"""

import argparse
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from blp import decode_blp_file  # noqa: E402


def write_png(path, w, h, rgba):
    def chunk(tag, payload):
        c = struct.pack('>I', len(payload)) + tag + payload
        return c + struct.pack('>I', zlib.crc32(tag + payload) & 0xFFFFFFFF)

    raw = b''.join(b'\x00' + rgba[(y * w) * 4:(y * w + w) * 4] for y in range(h))
    ihdr = struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)
    png = (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) +
           chunk(b'IDAT', zlib.compress(raw, 9)) + chunk(b'IEND', b''))
    with open(path, 'wb') as f:
        f.write(png)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('blp')
    ap.add_argument('out', nargs='?', default=None)
    ap.add_argument('--mip', type=int, default=0)
    args = ap.parse_args()

    w, h, rgba = decode_blp_file(args.blp, mip=args.mip)
    print('decoded %s: %dx%d mip=%d rgba=%d bytes' % (args.blp, w, h, args.mip, len(rgba)))
    out = args.out or os.path.splitext(args.blp)[0] + ('' if args.mip == 0 else '_mip%d' % args.mip) + '.png'
    write_png(out, w, h, rgba)
    print('wrote %s (%d bytes)' % (out, os.path.getsize(out)))


if __name__ == '__main__':
    main()
