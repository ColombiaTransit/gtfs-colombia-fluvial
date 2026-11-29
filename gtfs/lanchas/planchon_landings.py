"""Leid planchón-aanlegplaatsen af: kruising Calle N x Avenida 1 (rechteroever) / Carrera 1W (linkeroever),
geprojecteerd op de dichtstbijzijnde rivieroever (OSM natural=water + water=river)."""
import json, math, sys
d = json.load(open(sys.argv[1]))
LAT0 = 8.76
def xy(p): return ((p['lon'] + 75.89) * 111320 * math.cos(math.radians(LAT0)), (p['lat'] - LAT0) * 110574)
def ll(x, y): return (LAT0 + y / 110574, -75.89 + x / (111320 * math.cos(math.radians(LAT0))))
ways = [e for e in d['elements'] if e['type'] == 'way']
def lines(pred): return [[xy(p) for p in w['geometry']] for w in ways if pred(w.get('tags', {}))]
def segs(ls):
    for l in ls:
        for a, b in zip(l, l[1:]): yield a, b
def closest_on_seg(p, a, b):
    ax, ay = a; bx, by = b; dx, dy = bx - ax, by - ay
    t = 0 if dx == dy == 0 else max(0, min(1, ((p[0]-ax)*dx + (p[1]-ay)*dy) / (dx*dx + dy*dy)))
    return (ax + t*dx, ay + t*dy)
def nearest(p, ls):
    best = None
    for a, b in segs(ls):
        q = closest_on_seg(p, a, b); dd = math.dist(p, q)
        if best is None or dd < best[0]: best = (dd, q)
    return best
def meet(l1, l2):
    """dichtste punt tussen twee lijnsets (benaderde kruising)"""
    best = None
    for l in l1:
        for p in l:
            dd, q = nearest(p, l2)
            if best is None or dd < best[0]: best = (dd, ((p[0]+q[0])/2, (p[1]+q[1])/2))
    return best
water = lines(lambda t: t.get('natural') == 'water' and t.get('water') == 'river')
av1 = lines(lambda t: t.get('name') == 'Avenida 1')
k1w = lines(lambda t: t.get('name') in ('Carrera 1W', 'Carrera 1 W'))
def calle(n): return lines(lambda t: t.get('name') == f'Calle {n}')
def landing(calles, avenue):
    pts = []
    for n in calles:
        c = calle(n)
        if not c: return None
        dd, p = meet(c, avenue)
        if dd > 60: return None
        pts.append(p)
    p = (sum(x for x, _ in pts) / len(pts), sum(y for _, y in pts) / len(pts))
    dw, q = nearest(p, water)
    return q, dw
P = [("villa-nueva", "Villa Nueva", [21, 22], "Informal"), ("la-esmeralda", "La Esmeralda", [23, 24], "Informal"),
     ("la-26", "La 26", [26], "Informal"), ("minuto-de-dios", "El Minuto de Dios", [28], "Transbordamos Sinú"),
     ("estrella-del-sinu", "Estrella del Sinú", [31], "Transbordamos Sinú"), ("bala-del-sinu", "La Bala del Sinú", [32, 33], "Informal"),
     ("la-33-1", "La 33-1", [33], "Informal"), ("el-canario", "El Canario", [33, 34], "Transbordamos Sinú"),
     ("dos-hermanos", "Los Dos Hermanos", [34], "Transbordamos Sinú"), ("el-colombiano", "El Colombiano", [34, 35], "Transbordamos Sinú"),
     ("pompeya", "Pompeya", [35], "Transbordamos Sinú"), ("rey-david", "Rey David", [36, 37], "Transbordamos Sinú"),
     ("la-bonga", "La Bonga", [37], "Transbordamos Sinú"), ("el-rebelde", "El Rebelde", [37, 38], "Informal")]
out = []
for pid, name, cs, op in P:
    r = landing(cs, av1); l = landing(cs, k1w)
    row = dict(id=pid, name=name, calles=cs, operator=op)
    for side, v in (("der", r), ("izq", l)):
        if v:
            (x, y), dw = v; la, lo = ll(x, y)
            row[side] = (round(la, 6), round(lo, 6), round(dw))
        else:
            row[side] = None
    if r and l: row["width_m"] = round(math.dist(r[0], l[0]))
    out.append(row); print(row)
json.dump(out, open(sys.argv[2], "w"), ensure_ascii=False, indent=1)

# --- Linkeroever: loodrecht over de rivier vanaf de rechteroever (kabelpont) ---
center = lines(lambda t: t.get('waterway') == 'river')
def seg_inter(p, r, a, b):
    """snijpunt straal p + t*r (t>0) met segment ab"""
    sx, sy = b[0]-a[0], b[1]-a[1]; den = r[0]*sy - r[1]*sx
    if abs(den) < 1e-9: return None
    t = ((a[0]-p[0])*sy - (a[1]-p[1])*sx) / den
    u = ((a[0]-p[0])*r[1] - (a[1]-p[1])*r[0]) / den
    return t if t > 1 and 0 <= u <= 1 else None
for row in out:
    la, lo, _ = row['der']; p = xy({'lat': la, 'lon': lo})
    _, c = nearest(p, center)
    # richting van de middellijn bij c
    best = None
    for a, b in segs(center):
        q = closest_on_seg(c, a, b); dd = math.dist(c, q)
        if best is None or dd < best[0]: best = (dd, (b[0]-a[0], b[1]-a[1]))
    dx, dy = best[1]; n = math.hypot(dx, dy); dx, dy = dx/n, dy/n
    r = (c[0]-p[0], c[1]-p[1]); m = math.hypot(*r); r = (r[0]/m, r[1]/m)  # naar de middellijn toe
    # maak r loodrecht op de stroomrichting
    perp = (-dy, dx) if (-dy*r[0] + dx*r[1]) > 0 else (dy, -dx)
    ts = [t for a, b in segs(water) for t in [seg_inter(p, perp, a, b)] if t and t > math.dist(p, c)]
    t = min(ts); q = (p[0]+perp[0]*t, p[1]+perp[1]*t)
    row['izq_perp'] = tuple(round(v, 6) for v in ll(*q)) + (round(t),)
    print(row['id'], 'perp', row['izq_perp'], 'street', row['izq'])
json.dump(out, open(sys.argv[2], "w"), ensure_ascii=False, indent=1)
