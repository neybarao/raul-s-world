"""Converte as artes geradas no ChatGPT (art/chatgpt/) para os formatos do jogo.

Uso: python3 tools/import_chatgpt.py  (depois rode make_backgrounds.py e make_thumbs.py)

- cenarios/*.png: faixa 3:1 entre tarjas pretas -> art/backgrounds/<fase>.jpg (1024x341)
- inimigos-9-tipos.png: 9 linhas x 3 quadros -> public/assets/enemy*.png (quadros 32x32)
- molas-9-fases.png: 9 linhas x 2 quadros -> public/assets/mola-<fase>.png (quadros 32x24)
- tilesets-9-fases.png: 3x3 blocos de 3x3 tiles -> public/assets/tiles*.png (9 tiles de 32, extrudados)

O fundo verde (#00FF00) vira transparente. Cada grade e achada pelas faixas de verde entre os
desenhos, entao nao depende de posicoes fixas. A reducao e feita em duas etapas (suave e depois
paleta limitada, sem pontilhado) para o resultado continuar com cara de pixel art.
"""
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "art/chatgpt"
A = ROOT / "public/assets"
T = 32
# altura dos fundos em pixels do jogo (desenhados em escala 1): mostra a cena inteira acima do chao
BG_H = 420

FASES = ["floresta", "aquario", "bolinhas", "parque", "praia", "quartel", "escolinha", "italia", "dormir"]
BG_FILES = ["01-floresta", "02-aquario", "03-piscina-bolinhas", "04-parque-aquatico", "05-praia",
            "06-base-mamae", "07-pre-escola", "08-italia", "09-hora-dormir"]
ENEMY_KEYS = ["enemy", "enemy-aguaviva", "enemy-bola", "enemy-patinho", "enemy-caranguejo",
              "enemy-capivara", "enemy-aviao", "enemy-pombo", "enemy-ovelha"]
GRASS_ONLY = {"tiles-quartel"}
TILE_KEYS = ["tiles", "tiles-aquario", "tiles-bolinhas", "tiles-parque", "tiles-praia",
             "tiles-quartel", "tiles-escolinha", "tiles-italia", "tiles-dormir"]


def load_rgba(path):
    """Abre a imagem e troca o verde de fundo por transparente."""
    a = np.array(Image.open(path).convert("RGB")).astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    # transparencia: so o verde puro do fundo (grama clara do desenho continua)
    green = (g > 200) & (r < 70) & (b < 70)
    # para achar a grade vale tambem o halo esverdeado em volta dos desenhos
    layout = (g > 120) & (g > r * 1.45) & (g > b * 1.45)
    rgba = np.dstack([a, np.where(green, 0, 255)]).astype(np.uint8)
    return rgba, ~layout


def runs(profile, min_len, min_gap=1):
    """Trechos consecutivos onde profile e verdadeiro (junta buracos menores que min_gap)."""
    out, start, gap = [], None, 0
    for i, v in enumerate(profile):
        if v:
            if start is None:
                start = i
            gap = 0
        elif start is not None:
            gap += 1
            if gap >= min_gap:
                end = i - gap + 1
                if end - start >= min_len:
                    out.append((start, end))
                start, gap = None, 0
    if start is not None and len(profile) - start >= min_len:
        out.append((start, len(profile) - gap))
    return out


def grid(mask, n_rows, n_cols, min_gap):
    """Acha n_rows x n_cols celulas pelas faixas vazias. Devolve [(x0,y0,x1,y1)] por linha."""
    rows = runs(mask.sum(1) > 0, 8, min_gap)
    assert len(rows) == n_rows, f"esperava {n_rows} linhas, achei {len(rows)}: {rows}"
    cells = []
    for y0, y1 in rows:
        cols = runs(mask[y0:y1].sum(0) > 0, 8, min_gap)
        assert len(cols) == n_cols, f"esperava {n_cols} colunas na linha {y0}, achei {len(cols)}: {cols}"
        cells.append([(x0, y0, x1, y1) for x0, x1 in cols])
    return cells


def bbox(mask, box):
    x0, y0, x1, y1 = box
    m = mask[y0:y1, x0:x1]
    ys, xs = np.nonzero(m)
    return (x0 + xs.min(), y0 + ys.min(), x0 + xs.max() + 1, y0 + ys.max() + 1)


def shrink(img, size, colors=48):
    """Reduz com suavizacao, firma a transparencia e limita a paleta (sem pontilhado)."""
    small = img.resize(size, Image.LANCZOS)
    alpha = img.getchannel("A").resize(size, Image.BOX).point(lambda v: 255 if v >= 110 else 0)
    rgb = small.convert("RGB").quantize(colors=colors, method=Image.Quantize.MEDIANCUT,
                                        dither=Image.Dither.NONE).convert("RGB")
    out = rgb.convert("RGBA")
    out.putalpha(alpha)
    return out


def fit_frames(img, mask, boxes, frame, pad=1, ref=None):
    """Recorta cada desenho, usa a mesma escala para todos e alinha pelo chao, centralizado.

    ref: indices dos quadros que definem a escala (os outros encolhem so se nao couberem)."""
    fw, fh = frame
    bbs = [bbox(mask, b) for b in boxes]
    refs = [bbs[i] for i in (ref or range(len(bbs)))]
    mw = max(b[2] - b[0] for b in refs)
    mh = max(b[3] - b[1] for b in refs)
    k0 = min((fw - 2 * pad) / mw, (fh - pad) / mh)
    frames = []
    for b in bbs:
        crop = img.crop(b)
        k = min(k0, (fw - 2 * pad) / crop.width, (fh - pad) / crop.height)
        w, h = max(1, round(crop.width * k)), max(1, round(crop.height * k))
        f = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
        f.alpha_composite(shrink(crop, (w, h)), ((fw - w) // 2, fh - h))
        frames.append(f)
    return frames


def strip(frames):
    w, h = frames[0].size
    out = Image.new("RGBA", (w * len(frames), h), (0, 0, 0, 0))
    for i, f in enumerate(frames):
        out.alpha_composite(f, (i * w, 0))
    return out


def body_of(frame):
    """Caixa de colisao: 80% do desenho do quadro, centrada e encostada no chao."""
    a = np.array(frame.getchannel("A")) > 0
    ys, xs = np.nonzero(a)
    w, h = xs.max() - xs.min() + 1, ys.max() - ys.min() + 1
    bw, bh = round(w * 0.8), round(h * 0.8)
    ox = xs.min() + (w - bw) // 2
    oy = ys.max() + 1 - bh
    return [int(bw), int(bh), int(ox), int(oy)]


def backgrounds():
    out = ROOT / "art/backgrounds"
    for fase, name in zip(FASES, BG_FILES):
        a = np.array(Image.open(SRC / "cenarios" / f"{name}.png").convert("RGB")).astype(int)
        lit = a.mean(axis=(1, 2)) > 12
        y0, y1 = runs(lit, 50, 4)[0]
        band = Image.fromarray(a[y0 + 2:y1 - 2].astype(np.uint8))
        # a faixa nem sempre sai exatamente 3:1: mantem a proporcao e fixa so a altura (BG_H)
        w = round(band.width * BG_H / band.height)
        band.resize((w, BG_H), Image.LANCZOS).save(out / f"{fase}.jpg", quality=95)
        print("fundo", fase, band.size)


def enemies():
    img, mask = load_rgba(SRC / "inimigos/inimigos-9-tipos.png")
    img = Image.fromarray(img)
    cells = grid(mask, 9, 3, 6)
    for key, row in zip(ENEMY_KEYS, cells):
        frames = fit_frames(img, mask, row, (T, T), ref=[0, 1])
        strip(frames).save(A / f"{key}.png")
        print("inimigo", key, "body", body_of(frames[0]))


def molas():
    img, mask = load_rgba(SRC / "objetos/molas-9-fases.png")
    img = Image.fromarray(img)
    cells = grid(mask, 9, 2, 6)
    for fase, row in zip(FASES, cells):
        strip(fit_frames(img, mask, row, (T, 24))).save(A / f"mola-{fase}.png")
        print("mola", fase)


def extrude(tiles):
    out = Image.new("RGBA", (len(tiles) * (T + 2), T + 2), (0, 0, 0, 0))
    for i, tile in enumerate(tiles):
        ox = i * (T + 2) + 1
        out.paste(tile, (ox, 1))
        out.paste(tile.crop((0, 0, 1, T)), (ox - 1, 1))
        out.paste(tile.crop((T - 1, 0, T, T)), (ox + T, 1))
        out.paste(tile.crop((0, 0, T, 1)), (ox, 0))
        out.paste(tile.crop((0, T - 1, T, T)), (ox, T + 1))
    return out


def split3(profile, windows):
    """Acha 2 divisorias (linhas finas de verde) procurando o minimo de desenho em cada janela."""
    n = len(profile)
    cuts = []
    for a, b in windows:
        lo, hi = int(n * a), int(n * b)
        seg = profile[lo:hi]
        m = seg.min()
        idx = np.nonzero(seg <= m + max(2, m * 0.1))[0]
        cuts.append((lo + idx.min(), lo + idx.max() + 1))
    return [(0, cuts[0][0]), (cuts[0][1], cuts[1][0]), (cuts[1][1], n)]


def tilesets():
    img, mask = load_rgba(SRC / "tiles/tilesets-9-fases.png")
    img = Image.fromarray(img)
    brows = runs(mask.sum(1) > 0, 40, 12)
    bcols = runs(mask.sum(0) > 0, 40, 12)
    assert len(brows) == 3 and len(bcols) == 3, (brows, bcols)
    # ordem do jogo: topo, terra, topo esq, topo dir, terra esq, terra dir, plataforma esq/meio/dir
    order = [(0, 1), (1, 1), (0, 0), (0, 2), (1, 0), (1, 2), (2, 0), (2, 1), (2, 2)]
    for n, key in enumerate(TILE_KEYS):
        (by0, by1), (bx0, bx1) = brows[n // 3], bcols[n % 3]
        m = mask[by0:by1, bx0:bx1]
        rs = split3(m.sum(1), [(0.25, 0.5), (0.55, 0.85)])
        cs = split3(m.sum(0), [(0.22, 0.45), (0.55, 0.78)])
        tiles = []
        for r, c in order:
            (y0, y1), (x0, x1) = rs[r], cs[c]
            cell = mask[by0 + y0:by0 + y1, bx0 + x0:bx0 + x1]
            ys, xs = np.nonzero(cell)
            box = (bx0 + x0 + xs.min(), by0 + y0 + ys.min(), bx0 + x0 + xs.max() + 1, by0 + y0 + ys.max() + 1)
            cell = img.crop(box)
            if key in GRASS_ONLY and r == 1:
                # o recheio do chao do quartel veio com caixotes: refaz com o gramado liso da parte de
                # baixo do tile de topo da mesma coluna (espelhado para repetir sem emenda)
                (ty0, ty1) = rs[0]
                top_cell = img.crop((bx0 + x0, by0 + ty0, bx0 + x1, by0 + ty1))
                lawn = top_cell.crop((0, round(top_cell.height * 0.55), top_cell.width, top_cell.height))
                cell = Image.new("RGBA", (lawn.width, lawn.height * 3))
                for k in range(3):
                    cell.paste(lawn if k % 2 == 0 else lawn.transpose(Image.FLIP_TOP_BOTTOM), (0, k * lawn.height))
            tiles.append(shrink(cell, (T, T), 32))
        extrude(tiles).save(A / f"{key}.png")
        print("tiles", key, rs, cs)


MOM_FRAME = (96, 120)
MOM_HEIGHT = 104  # mamae em pe com o Raul no colo (mesma altura da mamae antiga)


def sheet_frames(path, n_rows, n_cols, height_ref, flip=False):
    """Quadros de uma folha em grade, todos com a escala que deixa o quadro height_ref com MOM_HEIGHT."""
    img, mask = load_rgba(path)
    img = Image.fromarray(img)
    cells = [c for row in grid(mask, n_rows, n_cols, 4) for c in row]
    bbs = [bbox(mask, c) for c in cells]
    ref = bbs[height_ref]
    k = MOM_HEIGHT / (ref[3] - ref[1])
    fw, fh = MOM_FRAME
    frames = []
    for b in bbs:
        crop = img.crop(b)
        if flip:
            crop = crop.transpose(Image.FLIP_LEFT_RIGHT)
        kk = min(k, (fw - 2) / crop.width, (fh - 1) / crop.height)
        w, h = round(crop.width * kk), round(crop.height * kk)
        f = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
        f.alpha_composite(shrink(crop, (w, h), 64), ((fw - w) // 2, fh - h))
        frames.append(f)
    return frames


def mamae():
    """Final da fase: chegada no colo (6 quadros, a mamae ja olha para a esquerda, de onde o Raul vem)
    + giro (16 quadros). Saida: sprites/mamae.png com 22 quadros de 96x120."""
    base = SRC / "personagens/mamae-e-raul"
    chegada = sheet_frames(base / "chegada-colo-6-quadros.png", 1, 6, 4)
    giro = sheet_frames(base / "giro-16-quadros.png", 2, 8, 0)
    strip(chegada + giro).save(A / "sprites/mamae.png")
    print("mamae", len(chegada) + len(giro), "quadros")


if __name__ == "__main__":
    backgrounds()
    enemies()
    molas()
    tilesets()
    mamae()
