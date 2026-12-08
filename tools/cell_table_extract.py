"""Cut the two public copies of the OpenCelliD cell table (CC BY-SA 4.0) down to the boxes named in
[estimated_sites] of the trial config. The copies are read as data only.

  copy of 2021: one CSV, xz-compressed. Read as a stream; rows of the box's country code inside the box are kept.
  copy of 2024: a PMTiles file (version 3) of Mapbox vector tiles. Both formats are decoded here by hand
                (no code from the download is run): the directory of tiles, then the point features of
                the tiles of the box at the zoom level that keeps every row.

Usage:  python -I tools/cell_table_extract.py
Writes: <folder>/extracts/<box>-2021.tsv and <box>-2024.tsv with the columns
        radio mcc net area cell unit lon lat range samples created updated
"""
import csv
import gzip
import io
import json
import lzma
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cell_trial_common import config, path  # noqa: E402

COLS = ["radio", "mcc", "net", "area", "cell", "unit", "lon", "lat", "range", "samples", "created", "updated"]


# ---------------------------------------------------------------- copy of 2021 (CSV)
def extract_csv(src, boxes, codes, out_dir):
    outs = {b: open(os.path.join(out_dir, f"{b}-2021.tsv"), "w", encoding="utf-8") for b in boxes}
    for f in outs.values():
        f.write("\t".join(COLS) + "\n")
    kept = dict.fromkeys(boxes, 0)
    rows = 0
    wanted = {str(c) for c in codes.values()}
    with lzma.open(src, "rt", encoding="utf-8", newline="") as f:
        r = csv.reader(f)
        head = next(r)
        ix = [head.index(c) for c in COLS]
        i_mcc, i_lon, i_lat = head.index("mcc"), head.index("lon"), head.index("lat")
        for row in r:
            rows += 1
            if row[i_mcc] not in wanted:
                continue
            lon, lat = float(row[i_lon]), float(row[i_lat])
            for b, (x0, y0, x1, y1) in boxes.items():
                if row[i_mcc] == str(codes[b]) and x0 <= lon <= x1 and y0 <= lat <= y1:
                    outs[b].write("\t".join(row[i] for i in ix) + "\n")
                    kept[b] += 1
    for f in outs.values():
        f.close()
    return head, rows, kept


# ---------------------------------------------------------------- copy of 2024 (PMTiles version 3)
def varint(buf, pos):
    v = shift = 0
    while True:
        b = buf[pos]
        pos += 1
        v |= (b & 0x7F) << shift
        if b < 0x80:
            return v, pos
        shift += 7


def read_directory(raw):
    """[(tile id, run length, length, offset)] of one directory (PMTiles version 3 specification)."""
    buf = gzip.decompress(raw)
    n, p = varint(buf, 0)
    ids, runs, lens, offs = [], [], [], []
    last = 0
    for _ in range(n):
        d, p = varint(buf, p)
        last += d
        ids.append(last)
    for _ in range(n):
        v, p = varint(buf, p)
        runs.append(v)
    for _ in range(n):
        v, p = varint(buf, p)
        lens.append(v)
    for i in range(n):
        v, p = varint(buf, p)
        offs.append(offs[i - 1] + lens[i - 1] if v == 0 and i > 0 else v - 1)
    return list(zip(ids, runs, lens, offs))


def tile_id(z, x, y):
    """Position of tile z/x/y along the Hilbert curve, after all tiles of lower zoom levels."""
    acc = sum(4 ** i for i in range(z))
    d = 0
    s = (1 << z) // 2
    while s > 0:
        rx = 1 if x & s else 0
        ry = 1 if y & s else 0
        d += s * s * ((3 * rx) ^ ry)
        if ry == 0:
            if rx == 1:
                x, y = s - 1 - x, s - 1 - y
            x, y = y, x
        s //= 2
    return acc + d


def fields(buf):
    """(field number, wire type, value) of one protocol-buffer message."""
    p, n = 0, len(buf)
    while p < n:
        key, p = varint(buf, p)
        num, wt = key >> 3, key & 7
        if wt == 0:
            v, p = varint(buf, p)
        elif wt == 2:
            ln, p = varint(buf, p)
            v = buf[p:p + ln]
            p += ln
        elif wt == 5:
            v = buf[p:p + 4]
            p += 4
        elif wt == 1:
            v = buf[p:p + 8]
            p += 8
        else:
            raise ValueError(f"wire type {wt}")
        yield num, wt, v


def packed(buf):
    p, out = 0, []
    while p < len(buf):
        v, p = varint(buf, p)
        out.append(v)
    return out


def zigzag(v):
    return (v >> 1) ^ -(v & 1)


def value(buf):
    for num, wt, v in fields(buf):
        if num == 1:
            return v.decode("utf-8")
        if num == 2:
            return struct.unpack("<f", v)[0]
        if num == 3:
            return struct.unpack("<d", v)[0]
        if num in (4, 5):
            return v
        if num == 6:
            return zigzag(v)
        if num == 7:
            return bool(v)
    return None


def tile_points(raw, z, x, y):
    """Point features of one vector tile: (lon, lat, attributes), only points inside the tile itself."""
    n = 1 << z
    for num, _, layer in fields(gzip.decompress(raw)):
        if num != 3:
            continue
        keys, values, feats, extent = [], [], [], 4096
        for fnum, _, v in fields(layer):
            if fnum == 2:
                feats.append(v)
            elif fnum == 3:
                keys.append(v.decode("utf-8"))
            elif fnum == 4:
                values.append(value(v))
            elif fnum == 5:
                extent = v
        for feat in feats:
            tags, geom, gtype = [], [], 0
            for fnum, _, v in fields(feat):
                if fnum == 2:
                    tags = packed(v)
                elif fnum == 3:
                    gtype = v
                elif fnum == 4:
                    geom = packed(v)
            if gtype != 1:
                continue
            attrs = {keys[tags[i]]: values[tags[i + 1]] for i in range(0, len(tags), 2)}
            cx = cy = 0
            i = 0
            while i < len(geom):
                cmd, count = geom[i] & 7, geom[i] >> 3
                i += 1
                if cmd != 1:
                    break
                for _ in range(count):
                    cx += zigzag(geom[i])
                    cy += zigzag(geom[i + 1])
                    i += 2
                    if 0 <= cx < extent and 0 <= cy < extent:
                        lon = (x + cx / extent) / n * 360 - 180
                        lat = math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * (y + cy / extent) / n))))
                        yield lon, lat, attrs


def extract_tiles(src, boxes, codes, z, out_dir):
    f = open(src, "rb")
    head = f.read(127)
    assert head[:7] == b"PMTiles" and head[7] == 3, "not a PMTiles version 3 file"
    root_off, root_len, meta_off, meta_len, leaf_off, leaf_len, data_off, data_len = struct.unpack("<8Q", head[8:72])
    assert head[97] == 2 and head[98] == 2 and head[99] == 1, "expected gzip directories, gzip tiles, vector tiles"
    f.seek(meta_off)
    meta = json.loads(gzip.decompress(f.read(meta_len)))
    f.seek(root_off)
    root = read_directory(f.read(root_len))
    leaves = {}

    def find(tid):
        d = root
        for _ in range(4):
            lo, hi = 0, len(d) - 1
            m = -1
            while lo <= hi:
                mid = (lo + hi) // 2
                if d[mid][0] <= tid:
                    m, lo = mid, mid + 1
                else:
                    hi = mid - 1
            if m < 0:
                return None
            eid, run, ln, off = d[m]
            if run == 0:
                if off not in leaves:
                    f.seek(leaf_off + off)
                    leaves[off] = read_directory(f.read(ln))
                d = leaves[off]
                continue
            return (off, ln) if tid < eid + run else None
        return None

    n = 1 << z
    kept, tiles_read, other_country = {}, {}, {}
    for b, (x0, y0, x1, y1) in boxes.items():
        tx0, tx1 = int((x0 + 180) / 360 * n), int((x1 + 180) / 360 * n)

        def ty(lat):
            return int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
        ty0, ty1 = ty(y1), ty(y0)
        seen = set()
        kept[b] = tiles_read[b] = other_country[b] = 0
        with open(os.path.join(out_dir, f"{b}-2024.tsv"), "w", encoding="utf-8") as out:
            out.write("\t".join(COLS) + "\n")
            for tx in range(tx0, tx1 + 1):
                for tyy in range(ty0, ty1 + 1):
                    hit = find(tile_id(z, tx, tyy))
                    if hit is None:
                        continue
                    f.seek(data_off + hit[0])
                    tiles_read[b] += 1
                    for lon, lat, a in tile_points(f.read(hit[1]), z, tx, tyy):
                        if not (x0 <= lon <= x1 and y0 <= lat <= y1):
                            continue
                        if a.get("mcc") != codes[b]:
                            other_country[b] += 1
                            continue
                        key = (a.get("radio"), a.get("mcc"), a.get("net"), a.get("area"), a.get("cell"))
                        if key in seen:
                            continue
                        seen.add(key)
                        row = dict(a, lon=f"{lon:.6f}", lat=f"{lat:.6f}")
                        out.write("\t".join(str(row.get(c, "")) for c in COLS) + "\n")
                        kept[b] += 1
    return meta, tiles_read, kept, other_country


def main():
    c = config()["estimated_sites"]
    folder = path(c["folder"])
    out_dir = os.path.join(folder, "extracts")
    os.makedirs(out_dir, exist_ok=True)
    boxes, codes = c["boxes"], c["country_codes"]
    meta, tiles_read, kept, other = extract_tiles(os.path.join(folder, c["copy_2024"]), boxes, codes, c["tile_zoom"], out_dir)
    layer = meta["tilestats"]["layers"][0]
    print(f"copy of 2024: made by {meta.get('generator')}; {layer['count']} point rows in the whole file")
    for b in boxes:
        print(f"  {b}: {tiles_read[b]} tiles read at zoom {c['tile_zoom']}, {kept[b]} rows of country code {codes[b]} kept,"
              f" {other[b]} rows of other country codes inside the box left out")
    head, rows, kept = extract_csv(os.path.join(folder, c["copy_2021"]), boxes, codes, out_dir)
    print(f"copy of 2021: columns {','.join(head)}; {rows} rows in the whole file")
    for b in boxes:
        print(f"  {b}: {kept[b]} rows of country code {codes[b]} kept")


if __name__ == "__main__":
    main()
