#!/usr/bin/env python3
"""Soundaktor_PQ ODX patcher: apply a tested patch recipe to your own VW Soundaktor flash file (ODX).

    python odx_patcher.py list
    python odx_patcher.py check FL_1S0907159___0003.odx
    python odx_patcher.py apply FL_1S0907159___0003.odx pq-dcc-3profile [-o out.odx]

Each recipe names the ODX it fits. The tool hashes the firmware blocks in your file, refuses anything that is not
one of the known originals, applies the recipe's IPS patches, checks that the result is byte-for-byte what was
tested, then writes a new ODX with only those blocks' data and checksum changed. Python 3.8+, no extra packages.
"""
import argparse
import hashlib
import json
import re
import sys
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
RECIPES = HERE / 'recipes.json'


# ---------------------------------------------------------------- IPS

def ips_apply(data, ips):
    """Apply an IPS patch (records and RLE records) to bytes; the result may not grow past the input."""
    if ips[:5] != b'PATCH':
        raise ValueError('not an IPS file')
    out, i = bytearray(data), 5
    while True:
        if ips[i:i + 3] == b'EOF' and i + 3 >= len(ips) - 3:      # EOF, optionally followed by a truncate length
            break
        off = int.from_bytes(ips[i:i + 3], 'big')
        size = int.from_bytes(ips[i + 3:i + 5], 'big')
        i += 5
        if size:
            chunk = ips[i:i + size]
            i += size
        else:
            chunk = ips[i + 2:i + 3] * int.from_bytes(ips[i:i + 2], 'big')
            i += 3
        if len(chunk) == 0 or off + len(chunk) > len(out):
            raise ValueError(f'IPS record at 0x{off:X} runs past the block')
        out[off:off + len(chunk)] = chunk
    return bytes(out)


def ips_make(old, new, merge_gap=5):
    """IPS from two equal-length blocks; runs closer than merge_gap bytes are merged into one record."""
    assert len(old) == len(new) and len(old) < 0x454F46
    runs, i = [], 0
    while i < len(old):
        if old[i] == new[i]:
            i += 1
            continue
        j = i
        while j < len(old) and old[j] != new[j]:
            j += 1
        if runs and i - runs[-1][1] <= merge_gap:
            runs[-1][1] = j
        else:
            runs.append([i, j])
        i = j
    out = bytearray(b'PATCH')
    for a, b in runs:
        while a < b:
            n = min(b - a, 0xFFFF)
            out += a.to_bytes(3, 'big') + n.to_bytes(2, 'big') + new[a:a + n]
            a += n
    return bytes(out + b'EOF')


# ---------------------------------------------------------------- ODX

class OdxError(Exception):
    pass


def crc32_adlatus(data):
    """CRC-32 as VW's ADLATUS flash containers store it: reflected poly 0x04C11DB7, init 0, no final XOR."""
    return zlib.crc32(data, 0xFFFFFFFF) ^ 0xFFFFFFFF


CRC_METHODS = {'CRC32': zlib.crc32, 'CRC32_ADLATUS': crc32_adlatus, 'CRC32ADLATUS': crc32_adlatus}


class Odx:
    """Just enough of a VW ODX flash container: the FLASH ID, and per data block its payload and CRC32 field.

    The file is edited as bytes, so everything not patched (formatting, line endings, other blocks) stays as it was.
    """

    def __init__(self, raw):
        self.raw = raw
        m = re.search(rb'<FLASH\s+ID="([^"]+)"', raw)
        if not m:
            raise OdxError('no <FLASH ID=...>: not a VW ODX flash file (.frf containers are not supported)')
        self.flash_id = m.group(1).decode()

    def _datablock(self, name):
        for m in re.finditer(rb'<DATABLOCK\b[^>]*>(.*?)</DATABLOCK>', self.raw, re.S):
            body = m.group(1)
            if re.search(rb'<SHORT-NAME>\s*' + re.escape(name.encode()) + rb'\s*</SHORT-NAME>', body):
                ref = re.search(rb'<FLASHDATA-REF\s+ID-REF="([^"]+)"', body)
                if not ref:
                    raise OdxError(f'{name}: no FLASHDATA-REF')
                return ref.group(1)
        raise OdxError(f'block {name} not found')

    def _flashdata(self, name):
        ref = self._datablock(name)
        m = re.search(rb'<FLASHDATA\s+ID="' + re.escape(ref) + rb'"[^>]*>(.*?)</FLASHDATA>', self.raw, re.S)
        if not m:
            raise OdxError(f'{name}: FLASHDATA {ref.decode()} not found')
        body, base = m.group(1), m.start(1)
        method = re.search(rb'<ENCRYPT-COMPRESS-METHOD[^>]*>\s*([0-9A-Fa-f]+)\s*<', body)
        if method and int(method.group(1), 16) != 0:
            raise OdxError(f'{name} is compressed or encrypted (method {method.group(1).decode()}), not supported')
        d = re.search(rb'<DATA>\s*([0-9A-Fa-f]*)\s*</DATA>', body)
        if not d:
            raise OdxError(f'{name}: no <DATA>')
        return base + d.start(1), base + d.end(1)

    def _checksum(self, name):
        for m in re.finditer(rb'<SECURITY>(.*?)</SECURITY>', self.raw, re.S):
            body = m.group(1)
            if re.search(rb'<VALIDITY-FOR[^>]*>\s*' + re.escape(name.encode()) + rb'\s*<', body):
                meth = re.search(rb'<SECURITY-METHOD[^>]*>\s*([^<]*?)\s*<', body)
                method = meth.group(1).decode() if meth else '?'
                if method not in CRC_METHODS:
                    raise OdxError(f'{name}: checksum method {method} not supported')
                c = re.search(rb'<FW-CHECKSUM[^>]*>\s*([0-9A-Fa-f]{8})\s*<', body)
                if not c:
                    raise OdxError(f'{name}: no FW-CHECKSUM')
                return m.start(1) + c.start(1), m.start(1) + c.end(1), CRC_METHODS[method]
        raise OdxError(f'{name}: no CRC32 entry')

    def block(self, name):
        a, b = self._flashdata(name)
        data = bytes.fromhex(self.raw[a:b].decode())
        ca, cb, crc = self._checksum(name)
        if int(self.raw[ca:cb], 16) != crc(data):
            raise OdxError(f'{name}: stored checksum does not match its data (damaged file?)')
        return data

    def checksum(self, name):
        ca, cb, _ = self._checksum(name)
        return self.raw[ca:cb].decode().upper()

    def replaced(self, blocks):
        """A new file with these blocks' payloads (same length) and checksums swapped in; edits applied back to front."""
        edits = []
        for name, data in blocks.items():
            a, b = self._flashdata(name)
            if len(data) * 2 != b - a:
                raise OdxError(f'{name}: patched size differs from the original')
            upper = not re.search(rb'[a-f]', self.raw[a:min(b, a + 4096)])
            hx = data.hex().upper() if upper else data.hex()
            edits.append((a, b, hx.encode()))
            ca, cb, crc = self._checksum(name)
            c = f'{crc(data):08X}' if self.raw[ca:cb].isupper() or self.raw[ca:cb].isdigit() else f'{crc(data):08x}'
            edits.append((ca, cb, c.encode()))
        raw = self.raw
        for a, b, new in sorted(edits, reverse=True):
            raw = raw[:a] + new + raw[b:]
        return raw


# ---------------------------------------------------------------- recipes

def sha256(b):
    return hashlib.sha256(b).hexdigest()


def load_recipes():
    return json.loads(RECIPES.read_text(encoding='utf-8'))


def variants(blk):
    """A block entry is one {in, out, ips} or a list of them, one for each accepted original."""
    return blk if isinstance(blk, list) else [blk]


def match(odx, recipe):
    """(None, {block: variant}) if the file is one of the recipe's known originals, else (reason, None)."""
    if odx.flash_id != recipe['flash_id']:
        return f'needs {recipe["flash_id"]}, this file is {odx.flash_id}', None
    picked = {}
    for name, blk in recipe['blocks'].items():
        h = sha256(odx.block(name))
        vs = variants(blk)
        if any(h == v['out'] for v in vs):
            return f'{name} is already patched with this recipe', None
        v = next((v for v in vs if h == v['in']), None)
        if v is None:
            return f'{name} is not a known original {recipe["flash_id"]} block (modified or another build)', None
        picked[name] = v
    return None, picked


UNTESTED = 'WARNING: this recipe is NOT TESTED in a car (emulator only). Read {doc} before you flash it.'


def cmd_list(args):
    for key, r in load_recipes().items():
        print(f'{key}\n    {r["title"]}\n    needs {r["flash_id"]} ({r["part"]})   tested: {r["status"]}')
        if r.get('untested'):
            print('    ' + UNTESTED.format(doc=r['doc']))
        if r.get('notice'):
            print('    NOTE: ' + r['notice'])
        print()
    return 0


def cmd_check(args):
    odx = Odx(Path(args.odx).read_bytes())
    print(f'{args.odx}: {odx.flash_id}')
    fits = 0
    for key, r in load_recipes().items():
        if r['flash_id'] != odx.flash_id:
            continue
        why, picked = match(odx, r)
        src = ', '.join(sorted({v['from'] for v in picked.values() if 'from' in v})) if picked else ''
        print(f'  {key}: {"OK, can be applied" + (f" ({src})" if src else "") if why is None else why}')
        fits += why is None
    if not any(r['flash_id'] == odx.flash_id for r in load_recipes().values()):
        print('  no recipe for this file; see "list"')
    return 0 if fits else 1


def cmd_apply(args):
    recipes = load_recipes()
    if args.recipe not in recipes:
        sys.exit(f'unknown recipe {args.recipe!r}; see "list"')
    r = recipes[args.recipe]
    src = Path(args.odx)
    odx = Odx(src.read_bytes())
    why, picked = match(odx, r)
    if why:
        sys.exit(f'refused: {why}')
    new = {}
    for name, blk in picked.items():
        data = ips_apply(odx.block(name), (HERE / blk['ips']).read_bytes())
        if sha256(data) != blk['out']:
            sys.exit(f'refused: {name} did not come out as tested (recipe files damaged?)')
        new[name] = data
    raw = odx.replaced(new)
    check = Odx(raw)                                        # re-read what we are about to write
    for name, data in new.items():
        assert check.block(name) == data
    out = Path(args.output) if args.output else src.with_name(f'{src.stem}_{r["suffix"]}{src.suffix}')
    if out.exists() and not args.force:
        sys.exit(f'{out} exists (use --force to overwrite)')
    out.write_bytes(raw)
    print(f'{out}\n  {r["title"]}')
    for name, data in new.items():
        print(f'  {name}: checksum {check.checksum(name)}')
    print('Keep your original ODX: flashing it back undoes the patch.')
    if r.get('untested'):
        print(UNTESTED.format(doc=r['doc']))
    if r.get('notice'):
        print('NOTE: ' + r['notice'])
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    sub = p.add_subparsers(dest='cmd', required=True)
    sub.add_parser('list', help='show the recipes')
    c = sub.add_parser('check', help='identify an ODX and show which recipes fit it')
    c.add_argument('odx')
    a = sub.add_parser('apply', help='patch an ODX with a recipe')
    a.add_argument('odx')
    a.add_argument('recipe')
    a.add_argument('-o', '--output')
    a.add_argument('--force', action='store_true', help='overwrite the output file')
    args = p.parse_args(argv)
    try:
        return {'list': cmd_list, 'check': cmd_check, 'apply': cmd_apply}[args.cmd](args)
    except (OdxError, ValueError) as e:
        sys.exit(f'error: {e}')


if __name__ == '__main__':
    sys.exit(main())
