"""Length-prefixed UTF-8 JSON followed by individually aligned binary arrays."""

import json
from struct import Struct

import numpy as np

_LENGTH = Struct('<I')


def _native(value):
    if isinstance(value, (np.ndarray, np.generic)):
        return value.tolist()
    raise TypeError(f'Cannot encode {type(value).__name__}')


def pack_binary_frame(header: dict, blobs: list[tuple[str, bytes]]) -> bytes:
    directory = {}
    chunks = []
    end = 0
    for name, raw in blobs:
        if name in directory:
            raise ValueError(f'Duplicate blob: {name}')
        pad = -end % 4
        directory[name] = [end + pad, len(raw)]
        chunks.extend((bytes(pad), raw))
        end += pad + len(raw)
    header['_blobs'] = directory
    encoded = json.dumps(header, ensure_ascii=False, allow_nan=False, default=_native,
                         separators=(',', ':')).encode('utf-8')
    return b''.join((_LENGTH.pack(len(encoded)), encoded, bytes(-len(encoded) % 4), *chunks))


def unpack_binary_frame(raw: bytes) -> tuple[dict, dict[str, bytes]]:
    if len(raw) < 4:
        raise ValueError('Missing frame length')
    end = 4 + _LENGTH.unpack_from(raw)[0]
    body = end + (-end % 4)
    if body > len(raw):
        raise ValueError('Truncated frame header')
    header = json.loads(raw[4:end].decode('utf-8'))
    if not isinstance(header, dict) or not isinstance(header.get('_blobs'), dict):
        raise ValueError('Missing blob directory')
    blobs = {}
    for name, span in header['_blobs'].items():
        if not isinstance(span, list) or len(span) != 2 or not all(type(n) is int for n in span):
            raise ValueError(f'Invalid span: {name}')
        offset, size = span
        if offset % 4 or min(offset, size) < 0 or body + offset + size > len(raw):
            raise ValueError(f'Invalid bounds: {name}')
        blobs[name] = raw[body + offset:body + offset + size]
    return header, blobs
