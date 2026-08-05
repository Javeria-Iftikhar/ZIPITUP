#!/usr/bin/env python3
"""
ZIPITUP - Pure-Python DEFLATE (LZ77 + fixed Huffman) compressor + decompressor.

Custom compressed file format: .dcmp
  - Magic header: b'DCMP' (4 bytes)
  - Format version: 1 byte (currently 0x01)
  - Original filename length: 2 bytes, big-endian unsigned short
  - Original filename (UTF-8 encoded, no null terminator)
  - Original extension length: 1 byte
  - Original extension (UTF-8 encoded, e.g. ".csv")
  - Original file size: 8 bytes, big-endian unsigned 64-bit int
  - CRC32 checksum of original data: 4 bytes, big-endian unsigned int
  - Compressed data length: 8 bytes, big-endian unsigned 64-bit int
  - Compressed DEFLATE data (raw bytes)

This format carries everything needed to perfectly reconstruct the original file.
"""

import struct
import zlib
import os
import sys
from collections import defaultdict

# ─────────────────────────────────────────────────────────────────────────────
# Format constants
# ─────────────────────────────────────────────────────────────────────────────
DCMP_MAGIC   = b'DCMP'
DCMP_VERSION = 0x01
DCMP_EXT     = '.dcmp'

# ─────────────────────────────────────────────────────────────────────────────
# Parameters
# ─────────────────────────────────────────────────────────────────────────────
MAX_WINDOW = 32768
MAX_MATCH  = 258
MIN_MATCH  = 3


# ─────────────────────────────────────────────────────────────────────────────
# Bit writer / reader
# ─────────────────────────────────────────────────────────────────────────────
class BitWriter:
    def __init__(self):
        self.buf      = bytearray()
        self.bitbuf   = 0
        self.bitcount = 0

    def write_bits(self, value, n):
        v = value & ((1 << n) - 1)
        self.bitbuf  |= (v << self.bitcount)
        self.bitcount += n
        while self.bitcount >= 8:
            self.buf.append(self.bitbuf & 0xFF)
            self.bitbuf  >>= 8
            self.bitcount -= 8

    def get_bytes(self):
        if self.bitcount > 0:
            self.buf.append(self.bitbuf & 0xFF)
            self.bitbuf   = 0
            self.bitcount = 0
        return bytes(self.buf)


class BitReader:
    def __init__(self, data):
        self.data     = data
        self.pos      = 0
        self.bitbuf   = 0
        self.bitcount = 0

    def read_bits(self, n):
        while self.bitcount < n:
            if self.pos >= len(self.data):
                raise EOFError("Not enough bits in stream")
            self.bitbuf  |= (self.data[self.pos] << self.bitcount)
            self.bitcount += 8
            self.pos      += 1
        v            = self.bitbuf & ((1 << n) - 1)
        self.bitbuf >>= n
        self.bitcount -= n
        return v

    def byte_align(self):
        self.bitbuf   = 0
        self.bitcount = 0


# ─────────────────────────────────────────────────────────────────────────────
# LZ77 (hash-accelerated)
# ─────────────────────────────────────────────────────────────────────────────
def lz77_compress_stream(data):
    """
    Produce a list of LZ77 tokens:
      ("lit", byte_value)
      ("match", length, distance)
    Uses a 3-byte hash table to find back-references quickly.
    """
    i        = 0
    n        = len(data)
    out      = []
    HASH_LEN = 3
    hash_table: dict = {}

    while i < n:
        best_len  = 0
        best_dist = 0

        if i + HASH_LEN <= n:
            key        = bytes(data[i : i + HASH_LEN])
            candidates = hash_table.get(key, [])
        else:
            candidates = []

        for j in reversed(candidates):
            if i - j > MAX_WINDOW:
                break
            length = 0
            while (length < MAX_MATCH
                   and i + length < n
                   and data[j + length] == data[i + length]):
                length += 1
            if length > best_len:
                best_len  = length
                best_dist = i - j
                if best_len == MAX_MATCH:
                    break

        if best_len >= MIN_MATCH:
            out.append(("match", best_len, best_dist))
            for k in range(best_len):
                if i + k + HASH_LEN <= n:
                    subkey = bytes(data[i + k : i + k + HASH_LEN])
                    lst    = hash_table.setdefault(subkey, [])
                    lst.append(i + k)
                    if len(lst) > 4:
                        lst.pop(0)
            i += best_len
        else:
            out.append(("lit", data[i]))
            if i + HASH_LEN <= n:
                subkey = bytes(data[i : i + HASH_LEN])
                lst    = hash_table.setdefault(subkey, [])
                lst.append(i)
                if len(lst) > 4:
                    lst.pop(0)
            i += 1

    return out


# ─────────────────────────────────────────────────────────────────────────────
# Fixed Huffman canonical codes
# ─────────────────────────────────────────────────────────────────────────────
def bit_reverse(value, bits):
    r = 0
    for _ in range(bits):
        r     = (r << 1) | (value & 1)
        value >>= 1
    return r


def canonical_codes_from_lengths_reversed(lengths):
    maxlen   = max(lengths.values()) if lengths else 0
    bl_count = [0] * (maxlen + 1)
    for l in lengths.values():
        bl_count[l] += 1
    code      = 0
    next_code = {}
    for bits in range(1, maxlen + 1):
        code           = (code + bl_count[bits - 1]) << 1
        next_code[bits] = code
    codes = {}
    for sym in sorted(lengths.keys(), key=lambda s: (lengths[s], s)):
        l      = lengths[sym]
        c      = next_code[l]
        rev    = bit_reverse(c, l)
        codes[sym] = (rev, l)
        next_code[l] += 1
    return codes


def build_fixed_literal_codes():
    lengths = {}
    for i in range(288):
        if   0   <= i <= 143: lengths[i] = 8
        elif 144 <= i <= 255: lengths[i] = 9
        elif 256 <= i <= 279: lengths[i] = 7
        else:                  lengths[i] = 8   # 280-287
    return canonical_codes_from_lengths_reversed(lengths)


def build_fixed_distance_codes():
    return canonical_codes_from_lengths_reversed({i: 5 for i in range(32)})


FIXED_LIT_CODES  = build_fixed_literal_codes()
FIXED_DIST_CODES = build_fixed_distance_codes()


def build_decode_table_from_canonical(codes):
    return {(code, length): sym for sym, (code, length) in codes.items()}


LIT_DECODE_TABLE  = build_decode_table_from_canonical(FIXED_LIT_CODES)
DIST_DECODE_TABLE = build_decode_table_from_canonical(FIXED_DIST_CODES)


# ─────────────────────────────────────────────────────────────────────────────
# Length / distance base tables  (RFC 1951)
# ─────────────────────────────────────────────────────────────────────────────
LENGTH_BASE  = [3,4,5,6,7,8,9,10,
                11,13,15,17,19,23,27,31,
                35,43,51,59,67,83,99,115,
                131,163,195,227,258]
LENGTH_EXTRA = [0,0,0,0,0,0,0,0,
                1,1,1,1,2,2,2,2,
                3,3,3,3,4,4,4,4,
                5,5,5,5,0]

DIST_BASE  = [1,2,3,4,5,7,9,13,
              17,25,33,49,65,97,129,193,
              257,385,513,769,1025,1537,2049,3073,
              4097,6145,8193,12289,16385,24577]
DIST_EXTRA = [0,0,0,0,1,1,2,2,
              3,3,4,4,5,5,6,6,
              7,7,8,8,9,9,10,10,
              11,11,12,12,13,13]


def length_to_code(length):
    if length == 258:
        return 285, 0, 0
    for i, base in enumerate(LENGTH_BASE):
        if length >= base and (i == len(LENGTH_BASE) - 1 or length < LENGTH_BASE[i + 1]):
            return 257 + i, LENGTH_EXTRA[i], length - base
    raise ValueError(f"Invalid length value: {length}")


def dist_to_code(distance):
    for i, base in enumerate(DIST_BASE):
        if distance >= base and (i == len(DIST_BASE) - 1 or distance < DIST_BASE[i + 1]):
            return i, DIST_EXTRA[i], distance - base
    raise ValueError(f"Invalid distance value: {distance}")


# ─────────────────────────────────────────────────────────────────────────────
# DEFLATE encoder  (original implementation, fully preserved)
# ─────────────────────────────────────────────────────────────────────────────
def encode_deflate_fixed(data):
    """
    Compress *data* (bytes/bytearray) using pure-Python LZ77 + fixed Huffman
    (RFC 1951 fixed block, BFINAL=1, BTYPE=01).

    Returns raw DEFLATE compressed bytes (no zlib/gzip wrapper).
    This is the original student implementation - unchanged.
    """
    tokens     = lz77_compress_stream(data)
    bw         = BitWriter()
    lit_codes  = FIXED_LIT_CODES
    dist_codes = FIXED_DIST_CODES

    bw.write_bits(1, 1)   # BFINAL = 1
    bw.write_bits(1, 2)   # BTYPE  = 01 (fixed Huffman)

    def write_lit_sym(sym):
        c, l = lit_codes[sym]
        bw.write_bits(c, l)

    def write_dist_sym(sym):
        c, l = dist_codes[sym]
        bw.write_bits(c, l)

    for t in tokens:
        if t[0] == "lit":
            write_lit_sym(t[1])
        else:
            length, distance = t[1], t[2]
            code, extra_bits, extra_val = length_to_code(length)
            write_lit_sym(code)
            if extra_bits:
                bw.write_bits(extra_val, extra_bits)
            dist_code, dist_extra_bits, dist_extra_val = dist_to_code(distance)
            write_dist_sym(dist_code)
            if dist_extra_bits:
                bw.write_bits(dist_extra_val, dist_extra_bits)

    write_lit_sym(256)   # end-of-block symbol
    return bw.get_bytes()


# ─────────────────────────────────────────────────────────────────────────────
# DEFLATE decoder  (original implementation, fully preserved)
# ─────────────────────────────────────────────────────────────────────────────
def decode_symbol_fixed(reader):
    code = 0
    for length in range(1, 10):
        bit  = reader.read_bits(1)
        code |= (bit << (length - 1))
        key  = (code, length)
        if key in LIT_DECODE_TABLE:
            return LIT_DECODE_TABLE[key]
    raise ValueError("Invalid literal/length code encountered during decode")


def decode_dist_symbol_fixed(reader):
    code = 0
    for length in range(1, 6):
        bit  = reader.read_bits(1)
        code |= (bit << (length - 1))
        key  = (code, length)
        if key in DIST_DECODE_TABLE:
            return DIST_DECODE_TABLE[key]
    raise ValueError("Invalid distance code encountered during decode")


def decode_deflate_fixed(stream_bytes):
    """
    Decompress raw DEFLATE data produced by encode_deflate_fixed().
    Raises ValueError / NotImplementedError on corrupt / unsupported data.
    """
    br     = BitReader(stream_bytes)
    bfinal = br.read_bits(1)
    btype  = br.read_bits(2)
    if btype != 1:
        raise NotImplementedError(
            f"Only fixed-Huffman DEFLATE blocks (BTYPE=01) are supported; got BTYPE={btype}"
        )

    out = bytearray()
    while True:
        sym = decode_symbol_fixed(br)
        if sym < 256:
            out.append(sym)
        elif sym == 256:
            break   # end-of-block
        else:
            idx        = sym - 257
            base       = LENGTH_BASE[idx]
            extra_bits = LENGTH_EXTRA[idx]
            extra_val  = br.read_bits(extra_bits) if extra_bits else 0
            length     = base + extra_val

            dist_sym        = decode_dist_symbol_fixed(br)
            dist_base       = DIST_BASE[dist_sym]
            dist_extra_bits = DIST_EXTRA[dist_sym]
            dist_extra_val  = br.read_bits(dist_extra_bits) if dist_extra_bits else 0
            distance        = dist_base + dist_extra_val

            if distance > len(out):
                raise ValueError(
                    f"Back-reference distance {distance} exceeds output buffer size {len(out)}"
                )
            for _ in range(length):
                out.append(out[-distance])

    return bytes(out)


# ─────────────────────────────────────────────────────────────────────────────
# .dcmp  custom file format  –  pack / unpack
# ─────────────────────────────────────────────────────────────────────────────
def pack_dcmp(original_filename: str, original_data: bytes) -> bytes:
    """
    Compress *original_data* and wrap it in the .dcmp container.

    Layout (all integers big-endian):
      [0:4]   Magic          b'DCMP'
      [4]     Version        0x01
      [5:7]   fname_len      uint16  – byte length of filename string
      [7:]    fname          UTF-8
      [+1]    ext_len        uint8   – byte length of extension string
      [+n]    ext            UTF-8   (e.g. ".csv")
      [+8]    orig_size      uint64
      [+4]    crc32          uint32
      [+8]    cdata_len      uint64
      [+n]    cdata          raw DEFLATE bytes
    """
    fname_bytes = os.path.basename(original_filename).encode("utf-8")
    ext_bytes   = os.path.splitext(original_filename)[1].encode("utf-8")

    if len(fname_bytes) > 65535:
        raise ValueError("Filename too long for .dcmp format (>65535 bytes)")
    if len(ext_bytes) > 255:
        raise ValueError("Extension too long for .dcmp format (>255 bytes)")

    compressed  = encode_deflate_fixed(original_data)
    orig_size   = len(original_data)
    crc         = zlib.crc32(original_data) & 0xFFFFFFFF
    cdata_len   = len(compressed)

    header = (
        DCMP_MAGIC
        + struct.pack(">B", DCMP_VERSION)
        + struct.pack(">H", len(fname_bytes))
        + fname_bytes
        + struct.pack(">B", len(ext_bytes))
        + ext_bytes
        + struct.pack(">Q", orig_size)
        + struct.pack(">I", crc)
        + struct.pack(">Q", cdata_len)
    )
    return header + compressed


def unpack_dcmp(dcmp_bytes: bytes) -> tuple:
    """
    Parse a .dcmp file and decompress its content.

    Returns:
        (original_filename, original_extension, decompressed_data)

    Raises:
        ValueError  – if the file is corrupt, has wrong magic, wrong version,
                      or the CRC32 check fails.
    """
    pos = 0

    # ── magic ────────────────────────────────────────────────────────────────
    if len(dcmp_bytes) < 4 or dcmp_bytes[0:4] != DCMP_MAGIC:
        raise ValueError(
            "Not a valid .dcmp file: magic bytes missing or incorrect.\n"
            "This file may be corrupted or was not created by ZIPITUP."
        )
    pos += 4

    # ── version ──────────────────────────────────────────────────────────────
    version = dcmp_bytes[pos]
    if version != DCMP_VERSION:
        raise ValueError(
            f"Unsupported .dcmp version: {version}. "
            f"This build supports version {DCMP_VERSION}."
        )
    pos += 1

    # ── original filename ────────────────────────────────────────────────────
    fname_len       = struct.unpack_from(">H", dcmp_bytes, pos)[0];  pos += 2
    fname_bytes     = dcmp_bytes[pos : pos + fname_len];              pos += fname_len
    original_fname  = fname_bytes.decode("utf-8")

    # ── original extension ───────────────────────────────────────────────────
    ext_len         = dcmp_bytes[pos];                                pos += 1
    ext_bytes       = dcmp_bytes[pos : pos + ext_len];                pos += ext_len
    original_ext    = ext_bytes.decode("utf-8")

    # ── metadata ─────────────────────────────────────────────────────────────
    orig_size       = struct.unpack_from(">Q", dcmp_bytes, pos)[0];  pos += 8
    stored_crc      = struct.unpack_from(">I", dcmp_bytes, pos)[0];  pos += 4
    cdata_len       = struct.unpack_from(">Q", dcmp_bytes, pos)[0];  pos += 8

    # ── compressed payload ───────────────────────────────────────────────────
    if pos + cdata_len > len(dcmp_bytes):
        raise ValueError(
            "Compressed data is truncated. The .dcmp file appears to be incomplete or corrupt."
        )
    cdata = dcmp_bytes[pos : pos + cdata_len]

    # ── decompress ───────────────────────────────────────────────────────────
    try:
        decompressed = decode_deflate_fixed(cdata)
    except (ValueError, EOFError, NotImplementedError) as exc:
        raise ValueError(f"DEFLATE decompression failed: {exc}") from exc

    # ── size check ───────────────────────────────────────────────────────────
    if len(decompressed) != orig_size:
        raise ValueError(
            f"Size mismatch after decompression: expected {orig_size} bytes, "
            f"got {len(decompressed)} bytes. File may be corrupt."
        )

    # ── integrity check ──────────────────────────────────────────────────────
    computed_crc = zlib.crc32(decompressed) & 0xFFFFFFFF
    if computed_crc != stored_crc:
        raise ValueError(
            f"CRC32 integrity check failed (stored={stored_crc:#010x}, "
            f"computed={computed_crc:#010x}). File content is corrupt."
        )

    return original_fname, original_ext, decompressed


# ─────────────────────────────────────────────────────────────────────────────
# Utility
# ─────────────────────────────────────────────────────────────────────────────
def format_size(num_bytes: int) -> str:
    """Convert a byte count into a human-readable string (KB, MB, GB …)."""
    for unit in ["bytes", "KB", "MB", "GB", "TB"]:
        if num_bytes < 1024.0:
            return f"{num_bytes:.2f} {unit}"
        num_bytes /= 1024.0
    return f"{num_bytes:.2f} PB"


# ─────────────────────────────────────────────────────────────────────────────
# CLI entry-point  –  used by the file-association handler
# ─────────────────────────────────────────────────────────────────────────────
def open_dcmp_file(dcmp_path: str) -> None:
    """
    Decompress *dcmp_path*, write the original file next to it (or in %TEMP%),
    and open it with the default Windows application.

    This is called automatically when the user double-clicks a .dcmp file.
    """
    import tempfile
    import subprocess
    import platform

    if not os.path.isfile(dcmp_path):
        raise FileNotFoundError(f"File not found: {dcmp_path}")

    with open(dcmp_path, "rb") as fh:
        dcmp_bytes = fh.read()

    original_fname, original_ext, data = unpack_dcmp(dcmp_bytes)

    # Write restored file to a temp directory so we never pollute the user's
    # folder with a duplicate and the temp file is cleaned up on reboot.
    tmp_dir     = tempfile.mkdtemp(prefix="zipitup_")
    out_path    = os.path.join(tmp_dir, original_fname)

    with open(out_path, "wb") as fh:
        fh.write(data)

    # Open the restored file with whatever app Windows associates with its
    # extension (e.g. Excel for .xlsx, Notepad for .txt, …).
    system = platform.system()
    if system == "Windows":
        os.startfile(out_path)          # pylint: disable=no-member
    elif system == "Darwin":
        subprocess.Popen(["open", out_path])
    else:
        subprocess.Popen(["xdg-open", out_path])


# ─────────────────────────────────────────────────────────────────────────────
# Automatic first-run file association  (Windows only)
# ─────────────────────────────────────────────────────────────────────────────

def _get_association_paths() -> tuple:
    """
    Return (pythonw_exe, frontend_py) as absolute paths.

    pythonw.exe is the windowless Python launcher — it opens no console
    window when invoked by Windows from a file-association double-click.
    It lives alongside python.exe in the same installation directory.
    """
    python_dir  = os.path.dirname(sys.executable)
    pythonw_exe = os.path.join(python_dir, "pythonw.exe")

    # Minimal Python installs may omit pythonw.exe; fall back gracefully.
    if not os.path.isfile(pythonw_exe):
        pythonw_exe = sys.executable

    # Frontend.py is expected to sit in the same folder as this file.
    script_dir  = os.path.dirname(os.path.abspath(__file__))
    frontend_py = os.path.join(script_dir, "Frontend.py")

    return pythonw_exe, frontend_py


def _read_current_open_command() -> str:
    """
    Read the currently registered shell\\open\\command for ZIPITUPFile from
    HKCU, or return an empty string if the key does not exist.
    """
    try:
        import winreg  # type: ignore
        key_path = r"Software\Classes\ZIPITUPFile\shell\open\command"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            value, _ = winreg.QueryValueEx(key, "")
            return value or ""
    except Exception:
        return ""


def _write_association(pythonw_exe: str, frontend_py: str) -> None:
    """
    Write the two HKCU registry keys that associate .dcmp with ZIPITUP.

    Key 1 – HKCU\\Software\\Classes\\.dcmp
               (Default) = "ZIPITUPFile"

    Key 2 – HKCU\\Software\\Classes\\ZIPITUPFile
               (Default)                      = "ZIPITUP Compressed File"
               DefaultIcon\\(Default)          = "<pythonw_exe>,0"
               shell\\open\\command\\(Default)  = '"<pythonw_exe>" "<frontend_py>" "%1"'

    %1 is substituted by Windows with the full path of the double-clicked file.
    """
    import winreg  # type: ignore

    open_cmd = f'"{pythonw_exe}" "{frontend_py}" "%1"'

    # ── .dcmp → ProgID ──────────────────────────────────────────────────────
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                          r"Software\Classes\.dcmp") as key:
        winreg.SetValue(key, "", winreg.REG_SZ, "ZIPITUPFile")
        winreg.SetValueEx(key, "Content Type", 0, winreg.REG_SZ,
                          "application/x-zipitup")

    # ── ProgID → description / icon / open command ──────────────────────────
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,
                          r"Software\Classes\ZIPITUPFile") as prog:
        winreg.SetValue(prog, "", winreg.REG_SZ, "ZIPITUP Compressed File")

        with winreg.CreateKey(prog, "DefaultIcon") as icon:
            winreg.SetValue(icon, "", winreg.REG_SZ, f"{pythonw_exe},0")

        with winreg.CreateKey(prog, r"shell\open\command") as cmd:
            winreg.SetValue(cmd, "", winreg.REG_SZ, open_cmd)

    # ── Tell Explorer to refresh its icon/extension cache ───────────────────
    try:
        import ctypes
        ctypes.windll.shell32.SHChangeNotify(  # type: ignore[attr-defined]
            0x08000000,   # SHCNE_ASSOCCHANGED
            0x0000,       # SHCNF_IDLIST
            None, None
        )
    except Exception:
        pass   # Non-critical — Explorer will refresh on next login anyway


def ensure_file_association() -> None:
    """
    Silently ensure that the .dcmp file extension is associated with ZIPITUP.

    This function is designed to be called once at application startup on a
    background thread.  It is entirely silent — no dialogs, no prompts, no
    visible feedback to the user under any circumstance.

    Logic
    -----
    1.  Non-Windows platforms: return immediately (nothing to do).
    2.  Read the currently registered open command (if any) from HKCU.
    3.  Build the expected open command for the current installation path.
    4.  If the stored command already matches, return immediately (no-op).
    5.  Otherwise write / update the registry keys.

    Step 4 means the registry is touched only when strictly necessary:
      • First launch ever    → keys are missing → write them.
      • Project folder moved → paths differ    → update them.
      • All subsequent runs  → paths match     → do nothing.

    Errors are silently swallowed so a permissions problem or an unexpected
    winreg issue can never crash the application.
    """
    import platform
    if platform.system() != "Windows":
        return   # File associations work differently on macOS / Linux

    try:
        pythonw_exe, frontend_py = _get_association_paths()

        if not os.path.isfile(frontend_py):
            return   # Frontend.py not found — skip silently

        expected_cmd = f'"{pythonw_exe}" "{frontend_py}" "%1"'
        current_cmd  = _read_current_open_command()

        if current_cmd.strip() == expected_cmd.strip():
            return   # Association is already correct — nothing to do

        _write_association(pythonw_exe, frontend_py)

    except Exception:
        # Never let a registry error surface to the user or crash the app.
        pass


# ─────────────────────────────────────────────────────────────────────────────
# When Backend.py is invoked directly  (file-association handler)
#
#   python Backend.py  path\to\file.dcmp
#
# Windows will call this when the user double-clicks a .dcmp file after the
# registry entries created by install_file_association.py are in place.
# ─────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    if len(sys.argv) >= 2:
        target = sys.argv[1]
        if target.lower().endswith(DCMP_EXT):
            try:
                open_dcmp_file(target)
            except Exception as exc:
                # Show a Windows error dialog so the user is not left confused.
                try:
                    import ctypes
                    ctypes.windll.user32.MessageBoxW(      # type: ignore[attr-defined]
                        0,
                        f"Could not open the compressed file:\n\n{exc}",
                        "ZIPITUP – Error",
                        0x10   # MB_ICONERROR
                    )
                except Exception:
                    print(f"Error: {exc}", file=sys.stderr)
                sys.exit(1)
        else:
            print(f"Usage: python Backend.py <file{DCMP_EXT}>", file=sys.stderr)
            sys.exit(1)
