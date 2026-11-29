"""Tests on a synthetic ODX (no VW data needed): python -m unittest discover tests"""
import hashlib
import json
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import odx_patcher as op  # noqa: E402


def make_odx(blocks, flash_id='FL_TEST0001', method='00', newline='\n', crc='CRC32_ADLATUS'):
    fn = op.CRC_METHODS[crc]
    sec = ''.join(f'''
                <SECURITY>
                  <SECURITY-METHOD TYPE="A_ASCIISTRING">{crc}</SECURITY-METHOD>
                  <FW-CHECKSUM TYPE="A_BYTEFIELD">{fn(d):08X}</FW-CHECKSUM>
                  <VALIDITY-FOR TYPE="A_ASCIISTRING">{n}</VALIDITY-FOR>
                </SECURITY>''' for n, d in blocks.items())
    dbs = ''.join(f'''
            <DATABLOCK ID="EMEM.{n}" TYPE="DATA">
              <SHORT-NAME>{n}</SHORT-NAME>
              <FLASHDATA-REF ID-REF="EMEM.FD_{n[3:]}"/>
            </DATABLOCK>''' for n in blocks)
    fds = ''.join(f'''
            <FLASHDATA ID="EMEM.FD_{n[3:]}" xsi:type="INTERN-FLASHDATA">
              <SHORT-NAME>FD_{n[3:]}</SHORT-NAME>
              <ENCRYPT-COMPRESS-METHOD TYPE="A_BYTEFIELD">{method}</ENCRYPT-COMPRESS-METHOD>
              <DATA>{d.hex().upper()}</DATA>
            </FLASHDATA>''' for n, d in blocks.items())
    s = f'<?xml version="1.0"?>\n<ODX>\n  <FLASH ID="{flash_id}">{sec}{dbs}{fds}\n  </FLASH>\n</ODX>\n'
    return s.replace('\n', newline).encode()


class Ips(unittest.TestCase):
    def test_roundtrip(self):
        rnd = random.Random(1)
        old = bytes(rnd.randrange(256) for _ in range(0x20000))
        new = bytearray(old)
        for off in (0, 5, 7, 0x1FFFF, 0x3FFE, 0x3FFF, 0x10000):
            new[off] ^= 0xFF
        new[0x8000:0x18000] = b'\x00' * 0x10000                # > 0xFFFF bytes in one run
        ips = op.ips_make(old, bytes(new))
        self.assertEqual(op.ips_apply(old, ips), bytes(new))

    def test_rle_and_truncate_marker(self):
        ips = b'PATCH' + (2).to_bytes(3, 'big') + b'\x00\x00' + (3).to_bytes(2, 'big') + b'\xAA' + b'EOF' + b'\x00\x00\x08'
        self.assertEqual(op.ips_apply(bytes(8), ips), bytes([0, 0, 0xAA, 0xAA, 0xAA, 0, 0, 0]))

    def test_out_of_range(self):
        ips = b'PATCH' + (7).to_bytes(3, 'big') + (2).to_bytes(2, 'big') + b'\x01\x02' + b'EOF'
        with self.assertRaises(ValueError):
            op.ips_apply(bytes(8), ips)


def crc32_reference(data, crc=0):
    """Bitwise reflected CRC-32 (poly 0x04C11DB7 = 0xEDB88320 reflected), init 0, no final XOR."""
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xEDB88320 if crc & 1 else 0)
    return crc


class Checksum(unittest.TestCase):
    def test_adlatus(self):
        rnd = random.Random(4)
        for n in (0, 1, 9, 1000):
            d = bytes(rnd.randrange(256) for _ in range(n))
            self.assertEqual(op.crc32_adlatus(d), crc32_reference(d))


class OdxFile(unittest.TestCase):
    def setUp(self):
        rnd = random.Random(2)
        self.a = {'DB_50DATA': bytes(rnd.randrange(256) for _ in range(4096)),
                  'DB_51DATA': bytes(rnd.randrange(256) for _ in range(2048))}

    def test_read(self):
        odx = op.Odx(make_odx(self.a))
        self.assertEqual(odx.flash_id, 'FL_TEST0001')
        self.assertEqual(odx.block('DB_51DATA'), self.a['DB_51DATA'])

    def test_replace_touches_only_data_and_crc(self):
        for nl in ('\n', '\r\n'):
            for crc in ('CRC32', 'CRC32_ADLATUS'):
                raw = make_odx(self.a, newline=nl, crc=crc)
                b = bytearray(self.a['DB_50DATA'])
                b[10] ^= 1
                out = op.Odx(raw).replaced({'DB_50DATA': bytes(b)})
                self.assertEqual(out, make_odx({**self.a, 'DB_50DATA': bytes(b)}, newline=nl, crc=crc))

    def test_bad_crc_and_compressed(self):
        raw = make_odx(self.a).replace(f'{op.crc32_adlatus(self.a["DB_50DATA"]):08X}'.encode(), b'00000000')
        with self.assertRaises(op.OdxError):
            op.Odx(raw).block('DB_50DATA')
        with self.assertRaises(op.OdxError):
            op.Odx(make_odx(self.a, method='A0')).block('DB_50DATA')
        with self.assertRaises(op.OdxError):
            op.Odx(b'<xml/>')
        with self.assertRaises(op.OdxError):
            op.Odx(make_odx(self.a).replace(b'CRC32_ADLATUS', b'SHA256')).block('DB_50DATA')


class Apply(unittest.TestCase):
    def test_apply_and_refusals(self):
        rnd = random.Random(3)
        a = {'DB_50DATA': bytes(rnd.randrange(256) for _ in range(4096)), 'DB_51DATA': bytes(1024)}
        a2 = {**a, 'DB_51DATA': b'\x11' * 1024}                     # a second known original of DB_51
        b50 = bytearray(a['DB_50DATA'])
        b50[100:103] = b'\x01\x02\x03'
        b51 = {k: v['DB_51DATA'][:5] + b'\xEE' + v['DB_51DATA'][6:] for k, v in (('a', a), ('a2', a2))}
        sha = lambda d: hashlib.sha256(d).hexdigest()  # noqa: E731
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / 'r').mkdir()
            (t / 'r/DB_50DATA.ips').write_bytes(op.ips_make(a['DB_50DATA'], bytes(b50)))
            for k, src in (('a', a), ('a2', a2)):
                (t / f'r/DB_51DATA_{k}.ips').write_bytes(op.ips_make(src['DB_51DATA'], b51[k]))
            (t / 'recipes.json').write_text(json.dumps({'demo': {
                'title': 'demo', 'part': 'x', 'status': 'none', 'suffix': 'DEMO', 'doc': '', 'flash_id': 'FL_TEST0001',
                'blocks': {'DB_50DATA': {'in': sha(a['DB_50DATA']), 'out': sha(bytes(b50)), 'ips': 'r/DB_50DATA.ips'},
                           'DB_51DATA': [{'in': sha(src['DB_51DATA']), 'out': sha(b51[k]), 'ips': f'r/DB_51DATA_{k}.ips',
                                          'from': k} for k, src in (('a', a), ('a2', a2))]}}}))
            (t / 'in.odx').write_bytes(make_odx(a))
            (t / 'in2.odx').write_bytes(make_odx(a2))
            (t / 'odd.odx').write_bytes(make_odx({**a, 'DB_51DATA': b'\x22' * 1024}))
            (t / 'other.odx').write_bytes(make_odx(a, flash_id='FL_OTHER'))
            old = (op.HERE, op.RECIPES)
            op.HERE, op.RECIPES = t, t / 'recipes.json'
            try:
                op.main(['apply', str(t / 'in.odx'), 'demo'])
                self.assertEqual((t / 'in_DEMO.odx').read_bytes(),
                                 make_odx({**a, 'DB_50DATA': bytes(b50), 'DB_51DATA': b51['a']}))
                op.main(['apply', str(t / 'in2.odx'), 'demo'])
                self.assertEqual((t / 'in2_DEMO.odx').read_bytes(),
                                 make_odx({**a2, 'DB_50DATA': bytes(b50), 'DB_51DATA': b51['a2']}))
                for args in (['apply', str(t / 'in_DEMO.odx'), 'demo'],          # already patched
                             ['apply', str(t / 'other.odx'), 'demo'],            # wrong part
                             ['apply', str(t / 'odd.odx'), 'demo'],              # unknown DB_51 build
                             ['apply', str(t / 'in.odx'), 'demo'],               # output exists
                             ['apply', str(t / 'in.odx'), 'nope']):
                    with self.assertRaises(SystemExit):
                        op.main(args)
            finally:
                op.HERE, op.RECIPES = old


if __name__ == '__main__':
    unittest.main()
