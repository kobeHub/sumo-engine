"""SUMO network coordinates -> WGS84 lon/lat, without pyproj.

SUMO nets imported from OSM store `projParameter` (usually UTM) and a
`netOffset`. We convert a grid of sample points exactly (UTM inverse series),
then fit a quadratic polynomial lon/lat = f(x, y) over the network's extent.
The browser gets only the 2x6 coefficients and converts every vehicle position
itself, so the per-frame stream stays in compact SUMO x/y metres.

Nets without a UTM projection (e.g. the generated demo grid) get a synthetic
placement so they still render; there is no real basemap to match then.
"""
import math
import re

A, F, K0 = 6378137.0, 1 / 298.257223563, 0.9996
E2 = F * (2 - F)
EP2 = E2 / (1 - E2)


def utm_to_lonlat(easting: float, northing: float, zone: int, south: bool = False):
    """Inverse transverse Mercator (Snyder 1987, eqs. 8-12..8-18); < 1 m error in-zone."""
    x = easting - 500000.0
    y = northing - (10000000.0 if south else 0.0)
    m = y / K0
    mu = m / (A * (1 - E2 / 4 - 3 * E2**2 / 64 - 5 * E2**3 / 256))
    e1 = (1 - math.sqrt(1 - E2)) / (1 + math.sqrt(1 - E2))
    p1 = (mu + (3 * e1 / 2 - 27 * e1**3 / 32) * math.sin(2 * mu)
          + (21 * e1**2 / 16 - 55 * e1**4 / 32) * math.sin(4 * mu)
          + (151 * e1**3 / 96) * math.sin(6 * mu)
          + (1097 * e1**4 / 512) * math.sin(8 * mu))
    s, c, t = math.sin(p1), math.cos(p1), math.tan(p1)
    c1, t1 = EP2 * c * c, t * t
    n1 = A / math.sqrt(1 - E2 * s * s)
    r1 = A * (1 - E2) / (1 - E2 * s * s) ** 1.5
    d = x / (n1 * K0)
    lat = p1 - (n1 * t / r1) * (d**2 / 2
                                - (5 + 3 * t1 + 10 * c1 - 4 * c1**2 - 9 * EP2) * d**4 / 24
                                + (61 + 90 * t1 + 298 * c1 + 45 * t1**2 - 252 * EP2 - 3 * c1**2) * d**6 / 720)
    lon = (d - (1 + 2 * t1 + c1) * d**3 / 6
           + (5 - 2 * c1 + 28 * t1 - 3 * c1**2 + 8 * EP2 + 24 * t1**2) * d**5 / 120) / c
    return math.degrees(lon) + (zone - 1) * 6 - 180 + 3, math.degrees(lat)


def _terms(u, v):
    return [1.0, u, v, u * u, u * v, v * v]


def _solve(m, b):
    """Gaussian elimination with partial pivoting (6x6, no numpy in the image)."""
    n = len(b)
    a = [row[:] + [b[i]] for i, row in enumerate(m)]
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(a[r][i]))
        a[i], a[p] = a[p], a[i]
        for r in range(i + 1, n):
            f = a[r][i] / a[i][i]
            for k in range(i, n + 1):
                a[r][k] -= f * a[i][k]
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (a[i][n] - sum(a[i][k] * x[k] for k in range(i + 1, n))) / a[i][i]
    return x


def fit(net) -> dict:
    """Return {"real", "x0", "y0", "s", "lon": [6], "lat": [6], "errM"}.

    Browser side: u=(x-x0)/s, v=(y-y0)/s; lon = sum(c_i * term_i(u, v)).
    """
    (x0, y0), (x1, y1) = net.getBBoxXY()
    s = max(x1 - x0, y1 - y0, 1.0)
    loc = getattr(net, "_location", {}) or {}
    proj = loc.get("projParameter", "") or ""
    zm = re.search(r"\+proj=utm\s.*?\+zone=(\d+)", proj)
    if zm:
        off = [float(v) for v in str(loc.get("netOffset", "0,0")).split(",")] \
            if isinstance(loc.get("netOffset"), str) else list(loc.get("netOffset", (0, 0)))
        zone, south = int(zm.group(1)), "+south" in proj

        def exact(x, y):
            return utm_to_lonlat(x - off[0], y - off[1], zone, south)
    else:
        # Synthetic: place the net at 0,0 lon/lat with a local metric scale.
        def exact(x, y):
            return (x - x0) / 111320.0, (y - y0) / 110540.0

    n = 9
    pts = [(x0 + (x1 - x0) * i / (n - 1), y0 + (y1 - y0) * j / (n - 1))
           for i in range(n) for j in range(n)]
    rows = [_terms((x - x0) / s, (y - y0) / s) for x, y in pts]
    vals = [exact(x, y) for x, y in pts]
    ata = [[sum(r[i] * r[j] for r in rows) for j in range(6)] for i in range(6)]
    coef = {}
    for k, name in enumerate(("lon", "lat")):
        atb = [sum(r[i] * v[k] for r, v in zip(rows, vals)) for i in range(6)]
        coef[name] = _solve(ata, atb)
    # Worst error of the polynomial against the exact transform, in metres,
    # checked off the fitting grid.
    err = 0.0
    for i in range(n - 1):
        for j in range(n - 1):
            x, y = x0 + (x1 - x0) * (i + .5) / (n - 1), y0 + (y1 - y0) * (j + .5) / (n - 1)
            t = _terms((x - x0) / s, (y - y0) / s)
            lo, la = (sum(c * q for c, q in zip(coef[nm], t)) for nm in ("lon", "lat"))
            elo, ela = exact(x, y)
            err = max(err, math.hypot((lo - elo) * 111320 * math.cos(math.radians(ela)),
                                      (la - ela) * 110540))
    return {"real": bool(zm), "x0": x0, "y0": y0, "s": s,
            "lon": coef["lon"], "lat": coef["lat"], "errM": round(err, 3)}
