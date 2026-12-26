"""Read and write files in the 8 MB disk images of the Agon CP/M ports.

Layout: 8 KB blocks, 2048 directory entries, no reserved tracks.
"""
BLOCK, DIRENT = 8192, 2048


def _name(f):
    base, _, ext = f.upper().rpartition('/')[2].partition('.')
    return (base.ljust(8) + ext.ljust(3)).encode()


def _entries(d):
    for i in range(DIRENT):
        e = d[i * 32:i * 32 + 32]
        if e[0] < 32:
            yield i, e, bytes(c & 127 for c in e[1:12])


def _blocks(e):
    return [b for b in (e[k] | e[k + 1] << 8 for k in range(16, 32, 2)) if b]


def new():
    d = bytearray(BLOCK * 1024)
    d[:DIRENT * 32] = b'\xe5' * (DIRENT * 32)
    return d


def read(d, name):
    """Contents of a file (whole records), or None."""
    ents = sorted((e[14] * 32 + e[12], e) for _, e, n in _entries(d) if n == _name(name))
    if not ents:
        return None
    out = b''
    for x, e in ents:
        data = b''.join(bytes(d[b * BLOCK:(b + 1) * BLOCK]) for b in _blocks(e))
        out += data[:((e[12] & 3) * 128 + e[15]) * 128]
    return out


def write(d, name, data):
    n = _name(name)
    assert not any(m == n for _, _, m in _entries(d)), name
    data += b'\x1a' * (-len(data) % 128)
    used = set(range(DIRENT * 32 // BLOCK)) | {b for _, e, _ in _entries(d) for b in _blocks(e)}
    free = (b for b in range(1024) if b not in used)
    for x in range(max(1, -(-len(data) // 65536))):
        part = data[x * 65536:(x + 1) * 65536]
        slot = next(i for i in range(DIRENT) if d[i * 32] == 0xE5)
        recs = len(part) // 128
        low = max(0, (recs - 1) // 128)
        num = x * 4 + low
        e = bytearray(32)
        e[1:12] = n
        e[12], e[14], e[15] = num & 31, num >> 5, recs - low * 128
        for j in range(0, len(part), BLOCK):
            b = next(free)
            d[b * BLOCK:b * BLOCK + len(part[j:j + BLOCK])] = part[j:j + BLOCK]
            e[16 + j // BLOCK * 2:18 + j // BLOCK * 2] = b.to_bytes(2, 'little')
        d[slot * 32:slot * 32 + 32] = e
