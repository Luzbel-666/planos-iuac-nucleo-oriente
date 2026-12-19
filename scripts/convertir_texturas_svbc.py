"""
scripts/convertir_texturas_svbc.py

Convierte las 343 texturas .DDS y las texturas FSX Extended BMP (FS70 DXT3/DXT5)
del escenario SVBC - Barcelona a .PNG derechos (ImageOps.flip) y descarga un mosaico
satelital georreferenciado de la zona completa de SVBC (Esri World Imagery z=16).
"""
from __future__ import annotations

import io
import json
import math
import os
import struct
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from PIL import Image, ImageOps

PROJECT_ROOT = Path(__file__).resolve().parent.parent
RAW_APP = PROJECT_ROOT / "assets" / "aeropuerto_svbc_fsx" / "raw" / "app"
RAW_TEX_DIRS = [
    RAW_APP / "Addon Scenery" / "SVBC - Barcelona" / "Texture",
    RAW_APP / "Effects" / "texture",
]
CONV_DIR = PROJECT_ROOT / "assets" / "aeropuerto_svbc_fsx" / "converted"
OUT_TEX_DIR = CONV_DIR / "textures"


def build_dds_header(width: int, height: int, fourcc: bytes, linear_size: int) -> bytes:
    """Construye una cabecera DDS estándar de 128 bytes para bloques DXT1/DXT3/DXT5."""
    # DDS_HEADER (124 bytes) + magic 'DDS ' (4 bytes)
    dwSize = 124
    dwFlags = 0x1 | 0x2 | 0x4 | 0x1000 | 0x80000  # CAPS | HEIGHT | WIDTH | PIXELFORMAT | LINEARSIZE
    dwHeight = abs(height)
    dwWidth = width
    dwPitchOrLinearSize = linear_size
    dwDepth = 0
    dwMipMapCount = 1
    dwReserved1 = (0,) * 11

    # DDS_PIXELFORMAT (32 bytes)
    pfSize = 32
    pfFlags = 0x4  # DDPF_FOURCC
    pfRGBBitCount = 0
    pfRMask = pfGMask = pfBMask = pfAMask = 0

    dwCaps = 0x1000  # DDSCAPS_TEXTURE
    dwCaps2 = dwCaps3 = dwCaps4 = dwReserved2 = 0

    hdr = bytearray(b"DDS ")
    hdr += struct.pack("<7I", dwSize, dwFlags, dwHeight, dwWidth, dwPitchOrLinearSize, dwDepth, dwMipMapCount)
    hdr += struct.pack("<11I", *dwReserved1)
    hdr += struct.pack("<2I4s5I", pfSize, pfFlags, fourcc, pfRGBBitCount, pfRMask, pfGMask, pfBMask, pfAMask)
    hdr += struct.pack("<5I", dwCaps, dwCaps2, dwCaps3, dwCaps4, dwReserved2)
    assert len(hdr) == 128
    return bytes(hdr)


def convert_fs70_bmp(fp: Path) -> Image.Image:
    data = fp.read_bytes()
    if data[:2] != b"BM":
        return Image.open(fp)
    if len(data) >= 74 and data[54:58] == b"FS70":
        data_off = struct.unpack_from("<I", data, 10)[0]
        width, height = struct.unpack_from("<2i", data, 18)
        fourcc = data[30:34]
        height_abs = abs(height)
        block_sz = 8 if fourcc == b"DXT1" else 16
        mip0_sz = max(1, (width + 3) // 4) * max(1, (height_abs + 3) // 4) * block_sz
        payload = data[data_off : data_off + mip0_sz]
        if len(payload) < mip0_sz:
            payload = payload + b"\x00" * (mip0_sz - len(payload))
        dds_bytes = build_dds_header(width, height_abs, fourcc, mip0_sz) + payload
        return Image.open(io.BytesIO(dds_bytes))
    return Image.open(fp)


def convert_all_textures() -> tuple[int, int, list[str]]:
    OUT_TEX_DIR.mkdir(parents=True, exist_ok=True)
    ok_dds = 0
    ok_bmp = 0
    errors: list[str] = []

    for tdir in RAW_TEX_DIRS:
        if not tdir.exists():
            continue
        for fp in sorted(tdir.iterdir()):
            if not fp.is_file():
                continue
            ext = fp.suffix.lower()
            if ext not in (".dds", ".bmp"):
                continue
            out_name = fp.stem.upper() + ".png"
            out_path = OUT_TEX_DIR / out_name
            try:
                if ext == ".dds":
                    im = Image.open(fp)
                    im.load()
                    im = ImageOps.flip(im)
                    if im.mode not in ("RGB", "RGBA"):
                        im = im.convert("RGBA")
                    im.save(out_path, "PNG", compress_level=3)
                    ok_dds += 1
                else:
                    im = convert_fs70_bmp(fp)
                    im.load()
                    im = ImageOps.flip(im)
                    if im.mode not in ("RGB", "RGBA"):
                        im = im.convert("RGBA")
                    im.save(out_path, "PNG", compress_level=3)
                    ok_bmp += 1
            except Exception as e:
                errors.append(f"{fp.name}: {e}")

    return ok_dds, ok_bmp, errors


def deg2tile(lat: float, lon: float, z: int) -> tuple[int, int]:
    lat_rad = math.radians(lat)
    n = 2.0 ** z
    xtile = int((lon + 180.0) / 360.0 * n)
    ytile = int((1.0 - math.asinh(math.tan(lat_rad)) / math.pi) / 2.0 * n)
    return xtile, ytile


def tile2deg(x: int, y: int, z: int) -> tuple[float, float]:
    n = 2.0 ** z
    lon = x / n * 360.0 - 180.0
    lat_rad = math.atan(math.sinh(math.pi * (1.0 - 2.0 * y / n)))
    lat = math.degrees(lat_rad)
    return lat, lon


def download_satellite_ortho() -> dict | None:
    """Descarga teselas públicas Esri World Imagery z=16 cubriendo todo SVBC Barcelona."""
    z = 16
    min_lat, max_lat = 10.083, 10.130
    min_lon, max_lon = -64.710, -64.668

    x0, y0 = deg2tile(max_lat, min_lon, z)  # NW corner
    x1, y1 = deg2tile(min_lat, max_lon, z)  # SE corner
    nx = x1 - x0 + 1
    ny = y1 - y0 + 1
    print(f"[ORTHO] Descargando mosaico satelital z={z}: x={x0}..{x1} ({nx}), y={y0}..{y1} ({ny}) -> {nx*ny} teselas ({nx*256}x{ny*256}px)")

    def fetch_one(tx: int, ty: int):
        url = f"https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{ty}/{tx}"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) IUAC-SVBC-Ortho/1.0"},
        )
        with urllib.request.urlopen(req, timeout=12) as resp:
            raw = resp.read()
        im = Image.open(io.BytesIO(raw)).convert("RGB")
        return tx, ty, im

    canvas = Image.new("RGB", (nx * 256, ny * 256), (48, 62, 42))
    fetched = 0
    failed = 0

    with ThreadPoolExecutor(max_workers=12) as ex:
        futs = [ex.submit(fetch_one, tx, ty) for ty in range(y0, y1 + 1) for tx in range(x0, x1 + 1)]
        for fut in as_completed(futs):
            try:
                tx, ty, tile_im = fut.result()
                canvas.paste(tile_im, ((tx - x0) * 256, (ty - y0) * 256))
                fetched += 1
            except Exception:
                failed += 1

    print(f"[ORTHO] Teselas descargadas: {fetched}/{nx*ny} (fallidas: {failed})")
    if fetched == 0:
        return None

    out_ortho = OUT_TEX_DIR / "SVBC_ORTHOPHOTO_SAT.png"
    canvas.save(out_ortho, "PNG", compress_level=4)

    north_lat, west_lon = tile2deg(x0, y0, z)
    south_lat, east_lon = tile2deg(x1 + 1, y1 + 1, z)
    bounds = {
        "zoom": z,
        "width_px": nx * 256,
        "height_px": ny * 256,
        "tiles_fetched": fetched,
        "tiles_total": nx * ny,
        "north_lat": north_lat,
        "south_lat": south_lat,
        "west_lon": west_lon,
        "east_lon": east_lon,
        "image_path": str(out_ortho),
    }
    bounds_path = CONV_DIR / "ortho_bounds.json"
    bounds_path.write_text(json.dumps(bounds, indent=2), encoding="utf-8")
    print(f"[ORTHO] Guardado: {out_ortho} | bounds={north_lat:.6f}..{south_lat:.6f} N, {west_lon:.6f}..{east_lon:.6f} W")
    return bounds


def main() -> None:
    ok_dds, ok_bmp, errors = convert_all_textures()
    print(f"[TEXTURAS] Convertidas: {ok_dds} DDS + {ok_bmp} BMP -> {OUT_TEX_DIR}")
    if errors:
        print(f"[TEXTURAS] Errores ({len(errors)}):")
        for e in errors[:15]:
            print("  -", e)
    download_satellite_ortho()


if __name__ == "__main__":
    main()
