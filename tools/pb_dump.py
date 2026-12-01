"""Şemasız protobuf dökümü (IS2 içindeki .gpbenc dosyaları için)."""
import struct
import sys
import zipfile


def varint(b, i):
    r = s = 0
    while True:
        c = b[i]; i += 1
        r |= (c & 0x7f) << s; s += 7
        if c < 0x80:
            return r, i


def parse(b, depth=0, maxdepth=4):
    i, out = 0, []
    while i < len(b):
        key, i = varint(b, i)
        f, wt = key >> 3, key & 7
        if wt == 0:
            v, i = varint(b, i); out.append((f, 'v', v))
        elif wt == 1:
            out.append((f, 'f64', struct.unpack('<d', b[i:i + 8])[0])); i += 8
        elif wt == 5:
            out.append((f, 'f32', struct.unpack('<f', b[i:i + 4])[0])); i += 4
        elif wt == 2:
            n, i = varint(b, i); s = b[i:i + n]; i += n
            sub = None
            if depth < maxdepth and n < 5000:
                try:
                    sub = parse(s, depth + 1)
                except Exception:
                    sub = None
            out.append((f, 'sub', sub) if sub else (f, 'bytes', s[:60] if n > 60 else s, n))
        else:
            raise ValueError(wt)
        if i > len(b):
            raise ValueError('taşma')
    return out


def show(t, ind=0):
    for e in t:
        if e[1] == 'sub':
            print(' ' * ind + f'{e[0]}:'); show(e[2], ind + 2)
        else:
            print(' ' * ind + f'{e[0]} {e[1]} {e[2:]}')


if __name__ == '__main__':
    z = zipfile.ZipFile(sys.argv[1])
    for n in sys.argv[2:]:
        print('==', n)
        b = z.read(n)
        if n.endswith('.gpbenc'):
            show(parse(b))
        else:
            print(b.decode('utf-8', 'replace'))
