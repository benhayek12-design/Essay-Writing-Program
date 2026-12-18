"""Lossless RGBA PNG with a 16 by 16 block per cell and no grid lines."""
import struct
import zlib

from ..shared.inventory import check_drawing
from .canvas_model import SIDE


def chunk(kind, data):
    return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))


def png_bytes(pixels):
    check_drawing(pixels)
    scale = 512 // SIDE
    blocks = {color: (bytes.fromhex(color[1:]) + b'\xff' if color else bytes(4)) * scale
              for color in set(pixels)}
    rows = bytearray()
    for start in range(0, len(pixels), SIDE):
        row = b'\0' + b''.join(blocks[color] for color in pixels[start:start + SIDE])
        rows.extend(row * scale)
    header = struct.pack('>IIBBBBB', 512, 512, 8, 6, 0, 0, 0)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header) +
            chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b''))
