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
CONTROLS_RES = 4  # controles: 4x a resolucao do layout
# altura dos fundos em pixels do jogo (desenhados em escala 1): mostra a cena inteira acima do chao
BG_H = 420

FASES = ["floresta", "aquario", "bolinhas", "parque", "praia", "quartel", "escolinha", "italia", "dormir"]
BG_FILES = ["01-floresta", "02-aquario", "03-piscina-bolinhas", "04-parque-aquatico", "05-praia",
            "06-base-mamae", "07-pre-escola", "08-italia", "09-hora-dormir"]
ENEMY_KEYS = ["enemy", "enemy-aguaviva", "enemy-bola", "enemy-patinho", "enemy-caranguejo",
              "enemy-capivara", "enemy-aviao", "enemy-pombo", "enemy-ovelha"]
GRASS_ONLY = {"tiles-quartel"}
# fases novas (natacao e neve no Chile): arquivos proprios, 2 por folha
NEW_FASES = ["natacao", "chile"]
NEW_BG_FILES = ["10-escola-natacao", "11-neve-chile"]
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
    # halo: nos 3 pixels em volta do fundo, o verde que vazou do fundo e puxado para o tom do desenho
    near = green.copy()
    for _ in range(3):
        n = near.copy()
        n[1:] |= near[:-1]; n[:-1] |= near[1:]; n[:, 1:] |= near[:, :-1]; n[:, :-1] |= near[:, 1:]
        near = n
    spill = near & ~green & (g > np.maximum(r, b))
    a = a.copy()
    a[..., 1] = np.where(spill, np.maximum(r, b), g)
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
    for fase, name in zip(FASES + NEW_FASES, BG_FILES + NEW_BG_FILES):
        a = np.array(Image.open(SRC / "cenarios" / f"{name}.png").convert("RGB")).astype(int)
        lit = a.mean(axis=(1, 2)) > 12
        y0, y1 = runs(lit, 50, 4)[0]
        band = Image.fromarray(a[y0 + 2:y1 - 2].astype(np.uint8))
        # a faixa nem sempre sai exatamente 3:1: mantem a proporcao e fixa so a altura (BG_H)
        w = round(band.width * BG_H / band.height)
        band.resize((w, BG_H), Image.LANCZOS).save(out / f"{fase}.jpg", quality=95)
        print("fundo", fase, band.size)


def enemies(path="inimigos/inimigos-9-tipos.png", keys=None):
    keys = keys or ENEMY_KEYS
    img, mask = load_rgba(SRC / path)
    img = Image.fromarray(img)
    cells = grid(mask, len(keys), 3, 6)
    for key, row in zip(keys, cells):
        frames = fit_frames(img, mask, row, (T, T), ref=[0, 1])
        strip(frames).save(A / f"{key}.png")
        print("inimigo", key, "body", body_of(frames[0]))


def molas(path="objetos/molas-9-fases.png", fases=None):
    fases = fases or FASES
    img, mask = load_rgba(SRC / path)
    img = Image.fromarray(img)
    cells = grid(mask, len(fases), 2, 6)
    for fase, row in zip(fases, cells):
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


def tilesets(path="tiles/tilesets-9-fases.png", keys=None, n_cols=3):
    keys = keys or TILE_KEYS
    img, mask = load_rgba(SRC / path)
    img = Image.fromarray(img)
    brows = runs(mask.sum(1) > 0, 40, 12)
    bcols = runs(mask.sum(0) > 0, 40, 12)
    assert len(brows) * len(bcols) >= len(keys), (brows, bcols)
    # ordem do jogo: topo, terra, topo esq, topo dir, terra esq, terra dir, plataforma esq/meio/dir
    order = [(0, 1), (1, 1), (0, 0), (0, 2), (1, 0), (1, 2), (2, 0), (2, 1), (2, 2)]
    for n, key in enumerate(keys):
        (by0, by1), (bx0, bx1) = brows[n // n_cols], bcols[n % n_cols]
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


RAUL_FRAME = (64, 88)
RAUL_HEIGHT = 68   # Raul parado (mesma altura de antes: a caixa de colisao do jogo continua valendo)
DOG_FRAME = (52, 40)
DOG_HEIGHT = 32    # cachorro parado


def cells_of(path, min_gap=4, min_w=0, split_wide=False):
    """Celulas de uma folha de uma linha so: cada desenho separado por verde. Ignora pedacos
    mais estreitos que min_w (ex.: a bolinha que ja saiu da mao no quadro de arremesso)."""
    img, mask = load_rgba(path)
    img = Image.fromarray(img)
    rows = runs(mask.sum(1) > 0, 8, 6)
    y0, y1 = rows[0][0], rows[-1][1]
    cols = [c for c in runs(mask[y0:y1].sum(0) > 0, 8, min_gap) if c[1] - c[0] >= min_w]
    # dois desenhos encostados viram uma celula larga: separa onde tem menos desenho no meio
    prof = mask[y0:y1].sum(0)
    med = sorted(c[1] - c[0] for c in cols)[len(cols) // 2]
    out = []
    for x0, x1 in cols:
        if x1 - x0 > med * 1.6 and split_wide:
            lo, hi = x0 + (x1 - x0) * 3 // 10, x0 + (x1 - x0) * 7 // 10
            cut = lo + int(np.argmin(prof[lo:hi]))
            out += [(x0, cut), (cut, x1)]
        else:
            out.append((x0, x1))
    return img, mask, [(a, y0, b, y1) for a, b in out]


def scaled(img, mask, boxes, frame, ref_box, height, colors=64):
    """Mesma escala para todos (o quadro ref_box fica com height px), alinhados pelo chao."""
    fw, fh = frame
    rb = bbox(mask, ref_box)
    k = height / (rb[3] - rb[1])
    out = []
    for b in boxes:
        bb = bbox(mask, b)
        crop = img.crop(bb)
        kk = min(k, (fw - 2) / crop.width, (fh - 1) / crop.height)
        w, h = round(crop.width * kk), round(crop.height * kk)
        f = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
        f.alpha_composite(shrink(crop, (w, h), colors), ((fw - w) // 2, fh - h))
        out.append(f)
    return out


def raul():
    """sprites/raul.png, 17 quadros de 64x88: 0 parado, 1-8 corrida, 9 pulo, 10 dano, 11-12 choro,
    13 arremesso preparando, 14 arremesso soltando, 15 queda, 16 parado respirando."""
    base = SRC / "personagens/raul"
    img1, m1, c1 = cells_of(base / "movimentos-basicos-1-idle-corrida-10-quadros.png")
    img2, m2, c2 = cells_of(base / "movimentos-basicos-2-acoes-7-quadros.png", min_gap=2, min_w=80)
    assert len(c1) == 10 and len(c2) == 7, (len(c1), len(c2))
    a = scaled(img1, m1, c1, RAUL_FRAME, c1[0], RAUL_HEIGHT)
    # a folha 2 tem o Raul desenhado maior: a escala dela vem do quadro "soltando a bolinha",
    # em que ele esta de pe como no parado
    rb = bbox(m2, c2[6])
    k = RAUL_HEIGHT / (rb[3] - rb[1])
    fw, fh = RAUL_FRAME
    b = []
    for box in c2:
        bb = bbox(m2, box)
        crop = img2.crop(bb)
        kk = min(k, (fw - 2) / crop.width, (fh - 1) / crop.height)
        w, h = round(crop.width * kk), round(crop.height * kk)
        f = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
        f.alpha_composite(shrink(crop, (w, h), 64), ((fw - w) // 2, fh - h))
        b.append(f)
    jump, fall, hurt, cry1, cry2, throw1, throw2 = b
    frames = [a[0]] + a[2:10] + [jump, hurt, cry1, cry2, throw1, throw2, fall, a[1]]
    strip(frames).save(A / "sprites/raul.png")
    print("raul", len(frames), "quadros")


def dog():
    """sprites/dog.png, 15 quadros de 52x40: 0 parado, 1 sentado, 2 dormindo, 3-10 corrida,
    11 parado (orelhas), 12 dormindo respirando, 13-14 sentado abanando o rabo."""
    base = SRC / "personagens/cachorrinho"
    img, m, c = cells_of(base / "movimentos-basicos-12-quadros.png", min_gap=3)
    assert len(c) == 12, len(c)
    rb = bbox(m, c[0])
    k = DOG_HEIGHT / (rb[3] - rb[1])
    fw, fh = DOG_FRAME

    def put(im, mask, box):
        bb = bbox(mask, box)
        crop = im.crop(bb)
        kk = min(k, (fw - 2) / crop.width, (fh - 1) / crop.height)
        w, h = round(crop.width * kk), round(crop.height * kk)
        f = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
        f.alpha_composite(shrink(crop, (w, h), 32), ((fw - w) // 2, fh - h))
        return f

    basic = [put(img, m, b) for b in c]
    # sentado: da folha de poses (mesmo cachorro, outra escala no desenho original)
    img2, m2, c2 = cells_of(base / "poses-6-quadros.png", min_gap=3)
    rb2 = bbox(m2, c2[0])  # sentado com a cabeca erguida: mais ou menos a altura do parado
    k2 = DOG_HEIGHT / (rb2[3] - rb2[1])
    sits = []
    for box in c2[:2]:
        bb = bbox(m2, box)
        crop = img2.crop(bb)
        w, h = round(crop.width * k2), round(crop.height * k2)
        f = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
        f.alpha_composite(shrink(crop, (min(w, fw - 2), min(h, fh - 1)), 32), ((fw - min(w, fw - 2)) // 2, fh - min(h, fh - 1)))
        sits.append(f)
    idle1, idle2, sleep1, sleep2 = basic[:4]
    run = basic[4:12]
    frames = [idle1, sits[0], sleep1] + run + [idle2, sleep2, sits[0], sits[1]]
    strip(frames).save(A / "sprites/dog.png")
    print("cachorro", len(frames), "quadros")


def small_things():
    """bolinhas.png (6 quadros 18x18, a bolinha girando) e hearts.png (cheio, vazio; 18x16)."""
    img, mask = load_rgba(SRC / "itens/bolinhas-multicoloridas-e-coracoes.png")
    img = Image.fromarray(img)
    rows = runs(mask.sum(1) > 0, 8, 6)
    balls, hearts = rows[0], rows[1]
    bc = runs(mask[balls[0]:balls[1]].sum(0) > 0, 8, 4)
    hc = runs(mask[hearts[0]:hearts[1]].sum(0) > 0, 8, 4)
    bf = fit_frames(img, mask, [(x0, balls[0], x1, balls[1]) for x0, x1 in bc], (18, 18), pad=0)
    hf = fit_frames(img, mask, [(x0, hearts[0], x1, hearts[1]) for x0, x1 in hc], (18, 16), pad=0)
    strip(bf).save(A / "bolinhas.png")
    strip(hf).save(A / "hearts.png")
    print("bolinhas", len(bf), "coracoes", len(hf))


def faces():
    """Retratos do HUD (0 feliz, 1 rindo, 2 surpreso, 3 piscando, 4 triste) na moldura de make_faces.py."""
    import make_faces as mf
    img, mask, cells = cells_of(SRC / "personagens/raul/retratos-hud-5-expressoes.png")
    assert len(cells) == 5, len(cells)
    small = []
    for c in cells:
        x0, y0, x1, y1 = bbox(mask, c)
        side = max(x1 - x0, y1 - y0)
        sq = Image.new("RGBA", (side, side), (0, 0, 0, 0))
        sq.alpha_composite(img.crop((x0, y0, x1, y1)), ((side - (x1 - x0)) // 2, side - (y1 - y0)))
        small.append(np.asarray(shrink(sq, (mf.FACE, mf.FACE), 96)))
    # cada retrato ja sai do shrink com paleta propria (64 cores): uma paleta unica de poucas cores
    # puxava a pele para o laranja e as lagrimas para o verde
    q = np.concatenate([a[..., :3] for a in small], axis=1)
    inner = mf.rounded(mf.FACE, mf.RADIUS - 3)
    sheet = np.zeros((mf.SIZE, mf.SIZE * 5, 4), np.uint8)
    for i in range(5):
        f = mf.frame()
        face = q[:, i * mf.FACE:(i + 1) * mf.FACE]
        opaque = (small[i][..., 3] > 0) & inner
        region = f[mf.BORDER:mf.BORDER + mf.FACE, mf.BORDER:mf.BORDER + mf.FACE]
        region[opaque, :3] = face[opaque]
        region[opaque, 3] = 255
        sheet[:, i * mf.SIZE:(i + 1) * mf.SIZE] = f
    Image.fromarray(sheet, "RGBA").save(A / "sprites/raul-faces.png")
    print("retratos do HUD: 5")


def icons():
    """Icones do PWA a partir do icone do ChatGPT. O maskable encolhe o desenho para a area segura
    (80% do centro) sobre uma versao ampliada e desfocada do proprio icone."""
    from PIL import ImageFilter
    src = Image.open(SRC / "icone/raul-world-app-icon.png").convert("RGB")
    out = ROOT / "public/icons"
    for name, size in (("icon-512", 512), ("icon-192", 192), ("apple-touch-icon", 180)):
        src.resize((size, size), Image.LANCZOS).save(out / f"{name}.png", optimize=True)
    bg = src.resize((512, 512), Image.LANCZOS).filter(ImageFilter.GaussianBlur(24))
    bg.paste(src.resize((420, 420), Image.LANCZOS), (46, 46))
    bg.save(out / "icon-maskable-512.png", optimize=True)
    print("icones do app")


def raul_run():
    """Troca os quadros 1-8 de sprites/raul.png pela corrida refeita a partir da corrida original.
    Mesma escala para os 8 e mesma linha de base da folha (preserva o sobe e desce do ciclo)."""
    img, mask, cells = cells_of(SRC / "personagens/raul/corrida-original-8-quadros.png", min_gap=2)
    assert len(cells) == 8, len(cells)
    bbs = [bbox(mask, c) for c in cells]
    sheet = Image.open(A / "sprites/raul.png")
    # altura de referencia: a mediana da corrida que estava no jogo
    hs = sorted((np.array(sheet.crop((i * 64, 0, i * 64 + 64, 88)).getchannel("A")) > 0).any(1).sum() for i in range(1, 9))
    target = hs[len(hs) // 2]
    src_h = sorted(b[3] - b[1] for b in bbs)[len(bbs) // 2]
    k = target / src_h
    base = max(b[3] for b in bbs)
    fw, fh = RAUL_FRAME
    for i, b in enumerate(bbs):
        crop = img.crop(b)
        w, h = round(crop.width * k), round(crop.height * k)
        lift = round((base - b[3]) * k)
        f = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
        f.alpha_composite(shrink(crop, (w, h), 64), ((fw - w) // 2, fh - h - lift))
        sheet.paste(f, ((i + 1) * 64, 0))
    sheet.save(A / "sprites/raul.png")
    print("corrida nova: 8 quadros, altura", target)


def raul_poses():
    """Poses refeitas a partir dos sprites originais (tres quartos, expressoes do jogo original):
    0 parado, 16 parado respirando, 9 pulo, 15 queda, 10 dano, 11-12 choro, 13-14 arremesso.
    As duas folhas tem o Raul desenhado do mesmo tamanho: a escala vem do parado da primeira."""
    base = SRC / "personagens/raul"
    img1, m1, c1 = cells_of(base / "idle-salto-queda-hurt-5-quadros.png", min_gap=2)
    img2, m2, c2 = cells_of(base / "choro-arremesso-sem-bola-4-quadros.png", min_gap=2)
    assert len(c1) == 5 and len(c2) == 4, (len(c1), len(c2))
    rb = bbox(m1, c1[0])
    k = RAUL_HEIGHT / (rb[3] - rb[1])
    fw, fh = RAUL_FRAME

    def put(im, mask, box):
        crop = im.crop(bbox(mask, box))
        kk = min(k, (fw - 2) / crop.width, (fh - 1) / crop.height)
        w, h = round(crop.width * kk), round(crop.height * kk)
        f = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
        f.alpha_composite(shrink(crop, (w, h), 64), ((fw - w) // 2, fh - h))
        return f

    idle1, idle2, jump, fall, hurt = [put(img1, m1, b) for b in c1]
    cry1, cry2, throw1, throw2 = [put(img2, m2, b) for b in c2]
    sheet = Image.open(A / "sprites/raul.png")
    for idx, f in ((0, idle1), (16, idle2), (9, jump), (15, fall), (10, hurt),
                   (11, cry1), (12, cry2), (13, throw1), (14, throw2)):
        sheet.paste(f, (idx * 64, 0))
    sheet.save(A / "sprites/raul.png")
    print("poses originais refeitas: 9 quadros")


def pool_deck(tiles):
    """O chao da natacao veio desenhado como piscina cheia (agua azul). Para o Raul andar na borda,
    o recheio vira piso de azulejo branco com rejunte azul claro; o topo (borda arredondada e faixa
    xadrez) continua o do ChatGPT, mas a parte de baixo dele tambem vira azulejo."""
    def tile(edge_l=False, edge_r=False):
        t = Image.new("RGBA", (T, T), (244, 248, 252, 255))
        px = t.load()
        for y in range(T):
            for x in range(T):
                if x % 16 == 15 or y % 16 == 15:
                    px[x, y] = (178, 214, 234, 255)       # rejunte
                elif x % 16 == 0 or y % 16 == 0:
                    px[x, y] = (255, 255, 255, 255)       # brilho do azulejo
                elif (x % 16) + (y % 16) > 24:
                    px[x, y] = (226, 236, 246, 255)       # sombra suave no canto
        for y in range(T):
            if edge_l:
                px[0, y] = (40, 70, 120, 255); px[1, y] = (200, 220, 236, 255)
            if edge_r:
                px[T - 1, y] = (40, 70, 120, 255); px[T - 2, y] = (200, 220, 236, 255)
        return t
    fill, fill_l, fill_r = tile(), tile(edge_l=True), tile(edge_r=True)
    out = list(tiles)
    # topo: mantem a metade de cima (borda + xadrez) e completa embaixo com azulejo
    for i, base in ((0, fill), (2, fill_l), (3, fill_r)):
        t = base.copy()
        t.paste(tiles[i].crop((0, 0, T, T // 2)), (0, 0))
        out[i] = t
    out[1], out[4], out[5] = fill, fill_l, fill_r
    return out


def smooth_button():
    """Botao A/B desenhado por codigo, liso (sem degraus de pixel), com as cores da referencia:
    aro bege claro, botao framboesa com brilho. Desenhado em 4x e reduzido (bordas suaves)."""
    from PIL import ImageDraw, ImageFilter
    n = 32 * CONTROLS_RES
    S = 4  # supersampling
    N = n * S

    def disc(draw, cx, cy, r, fill):
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=fill)

    def make(pressed):
        img = Image.new("RGBA", (N, N), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        c = N / 2
        # buraco no plastico (inset): sem contorno; borda de baixo clara, sombra interna em cima
        panel = (205, 189, 176)
        disc(d, c, c + N * 0.012, N * 0.47, (232, 222, 210, 255))   # luz na borda de baixo do buraco
        disc(d, c, c - N * 0.008, N * 0.465, (160, 144, 132, 255))  # sombra na borda de cima
        disc(d, c, c, N * 0.455, (186, 170, 158, 255))              # fundo do buraco
        sh = Image.new("RGBA", (N, N), (0, 0, 0, 0))                # sombra interna suave no alto
        ImageDraw.Draw(sh).ellipse((c - N * 0.44, c - N * 0.47, c + N * 0.44, c + N * 0.05), fill=(90, 70, 62, 90))
        mask = Image.new("L", (N, N), 0)
        ImageDraw.Draw(mask).ellipse((c - N * 0.455, c - N * 0.455, c + N * 0.455, c + N * 0.455), fill=255)
        sh = sh.filter(ImageFilter.GaussianBlur(N * 0.03))
        sh.putalpha(Image.fromarray((np.array(sh.getchannel("A")) * (np.array(mask) / 255)).astype(np.uint8)))
        img.alpha_composite(sh)
        del panel
        # botao
        dy = N * 0.02 if pressed else 0
        rb = N * (0.36 if pressed else 0.375)
        base = (150, 30, 70) if pressed else (196, 40, 92)
        dark = tuple(int(v * 0.62) for v in base)
        disc(d, c, c + dy, rb + N * 0.012, (60, 14, 34, 255))  # contorno
        disc(d, c, c + dy, rb, dark + (255,))
        disc(d, c, c + dy - N * 0.02, rb * 0.9, base + (255,))
        if not pressed:
            # brilho no alto, a esquerda
            hl = Image.new("RGBA", (N, N), (0, 0, 0, 0))
            hd = ImageDraw.Draw(hl)
            hd.ellipse((c - rb * 0.62, c - rb * 0.78, c + rb * 0.1, c - rb * 0.28), fill=(255, 190, 210, 170))
            hl = hl.filter(ImageFilter.GaussianBlur(N * 0.012))
            img.alpha_composite(hl)
        else:
            hl = Image.new("RGBA", (N, N), (0, 0, 0, 0))
            ImageDraw.Draw(hl).ellipse((c - rb * 0.5, c + dy - rb * 0.7, c + rb * 0.05, c + dy - rb * 0.35),
                                       fill=(255, 170, 195, 70))
            img.alpha_composite(hl.filter(ImageFilter.GaussianBlur(N * 0.012)))
        return img.resize((n, n), Image.LANCZOS)

    return make(False), make(True)

def raul_winter():
    """sprites/raul-inverno.png: o Raul de roupa de frio, mesmos 17 quadros do raul.png
    (0 parado, 1-8 corrida, 9 pulo, 10 dano, 11-12 choro, 13-14 arremesso, 15 queda, 16 parado 2)."""
    base = SRC / "personagens/raul"
    img1, m1, c1 = cells_of(base / "inverno-idle-corrida-10-quadros.png", min_gap=2, split_wide=True)
    img2, m2, c2 = cells_of(base / "inverno-acoes-7-quadros.png", min_gap=2, split_wide=True)
    assert len(c1) == 10 and len(c2) == 7, (len(c1), len(c2))
    fw, fh = RAUL_FRAME

    def frames(img, m, cells, ref, height):
        rb = bbox(m, cells[ref])
        k = height / (rb[3] - rb[1])
        out = []
        for c in cells:
            crop = img.crop(bbox(m, c))
            kk = min(k, (fw - 2) / crop.width, (fh - 1) / crop.height)
            w, h = round(crop.width * kk), round(crop.height * kk)
            f = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
            f.alpha_composite(shrink(crop, (w, h), 64), ((fw - w) // 2, fh - h))
            out.append(f)
        return out

    a = frames(img1, m1, c1, 0, RAUL_HEIGHT + 4)  # o gorro deixa ele um pouco mais alto
    b = frames(img2, m2, c2, 6, RAUL_HEIGHT + 4)
    jump, fall, hurt, cry1, cry2, throw1, throw2 = b
    seq = [a[0]] + a[2:10] + [jump, hurt, cry1, cry2, throw1, throw2, fall, a[1]]
    strip(seq).save(A / "sprites/raul-inverno.png")
    print("raul de inverno:", len(seq), "quadros")


def new_levels():
    """Natacao e Neve no Chile: inimigos, molas e tiles (uma folha com as 2 fases cada)."""
    enemies("inimigos/escola-natacao-neve-chile.png", ["enemy-peixe", "enemy-pinguim"])
    molas("objetos/molas-escola-natacao-neve-chile.png", NEW_FASES)
    # nesta folha os tiles vieram bem separados: cada celula da grade (3 linhas x 6 colunas) e um tile
    img, mask = load_rgba(SRC / "tiles/escola-natacao-neve-chile.png")
    img = Image.fromarray(img)
    rows = runs(mask.sum(1) > 0, 8, 3)
    cols = runs(mask.sum(0) > 0, 8, 3)
    assert len(rows) == 3 and len(cols) == 6, (rows, cols)
    order = [(0, 1), (1, 1), (0, 0), (0, 2), (1, 0), (1, 2), (2, 0), (2, 1), (2, 2)]
    for n, key in enumerate(["tiles-natacao", "tiles-chile"]):
        tiles = []
        for r, c in order:
            (y0, y1), (x0, x1) = rows[r], cols[n * 3 + c]
            tiles.append(shrink(img.crop(bbox(mask, (x0, y0, x1, y1))), (T, T), 32))
        if key == "tiles-natacao":
            tiles = pool_deck(tiles)
        extrude(tiles).save(A / f"{key}.png")
        print("tiles", key)


def raul_swim():
    """Acrescenta ao sprites/raul.png: 17-20 nadando, 21-22 boiando parado (boia de patinho).
    Escala: a mesma da folha de corrida nova (cabeca do mesmo tamanho)."""
    base = SRC / "personagens/raul"
    img1, m1, c1 = cells_of(base / "natacao-4-quadros.png", min_gap=2)
    img2, m2, c2 = cells_of(base / "flutuando-boia-2-quadros.png", min_gap=2)
    assert len(c1) == 4 and len(c2) == 2, (len(c1), len(c2))
    fw, fh = RAUL_FRAME
    width_target = fw - 4  # o nadador deitado ocupa a largura do quadro
    frames = []
    for img, m, cells in ((img1, m1, c1), (img2, m2, c2)):
        bbs = [bbox(m, c) for c in cells]
        k = width_target / max(b[2] - b[0] for b in bbs)
        for b in bbs:
            crop = img.crop(b)
            w, h = round(crop.width * k), round(crop.height * k)
            f = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
            f.alpha_composite(shrink(crop, (w, h), 64), ((fw - w) // 2, fh - h))
            frames.append(f)
    sheet = Image.open(A / "sprites/raul.png")
    n = 17
    out = Image.new("RGBA", (fw * (n + len(frames)), fh), (0, 0, 0, 0))
    out.paste(sheet.crop((0, 0, fw * n, fh)), (0, 0))
    for i, f in enumerate(frames):
        out.alpha_composite(f, ((n + i) * fw, 0))
    out.save(A / "sprites/raul.png")
    print("raul nadando:", len(frames), "quadros (17-22)")


def controls():
    """Controles novos (ChatGPT) no atlas controls.png, com os mesmos nomes e tamanhos de quadro
    de antes (o layout do UIScene nao muda). As letras A/B e o fundo do console continuam os de antes."""
    import json
    img, mask = load_rgba(SRC / "ui/controles-estados.png")
    img = Image.fromarray(img)
    rows = runs(mask.sum(1) > 0, 8, 10)
    assert len(rows) >= 3, rows
    pad_r, btn_r, start_r = rows[0], rows[1], rows[-1]
    pads = [(x0, pad_r[0], x1, pad_r[1]) for x0, x1 in runs(mask[pad_r[0]:pad_r[1]].sum(0) > 0, 8, 6)]
    # botoes: so o circulo (as letras ficam numa faixa mais abaixo, separada por verde)
    bands = runs(mask[btn_r[0]:btn_r[1]].sum(1) > 0, 8, 3)
    by0, by1 = btn_r[0] + bands[0][0], btn_r[0] + bands[0][1]
    btns = [(x0, by0, x1, by1) for x0, x1 in runs(mask[by0:by1].sum(0) > 0, 8, 6)]
    starts = [(x0, start_r[0], x1, start_r[1]) for x0, x1 in runs(mask[start_r[0]:start_r[1]].sum(0) > 0, 8, 6)]
    assert len(pads) == 5 and len(btns) == 4 and len(starts) == 3, (len(pads), len(btns), len(starts))

    R = CONTROLS_RES  # os controles ficam em alta resolucao: no celular aparecem quase 1:1
    old = Image.open(A / "controls.png").convert("RGBA")
    old_frames = json.loads((A / "controls.json").read_text())["frames"]

    def piece(box, size):
        w, h = size
        crop = img.crop(bbox(mask, box))
        small = crop.resize((w * R, h * R), Image.LANCZOS)
        alpha = crop.getchannel("A").resize((w * R, h * R), Image.LANCZOS).point(lambda v: 255 if v >= 128 else 0)
        small.putalpha(alpha)
        return small

    def old_piece(name):
        f = old_frames[name]["frame"]
        im = old.crop((f["x"], f["y"], f["x"] + f["w"], f["y"] + f["h"]))
        return im.resize((f["w"] * R, f["h"] * R), Image.NEAREST)

    pieces = {}
    for name, box in zip(["dpad", "dpad-left", "dpad-right", "dpad-up", "dpad-down"], pads):
        pieces[name] = piece(box, (44, 44))
    def round_button(box):
        """Botao redondo: recorta com um circulo liso (o aro do desenho original se mistura com o
        fundo verde e ficava serrilhado). O circulo e o maior que cabe no desenho, 1 px para dentro."""
        im = piece(box, (32, 32))
        a = np.array(im).astype(float)
        n = a.shape[0]
        ys, xs = np.nonzero(a[..., 3] > 0)
        cx, cy = (xs.min() + xs.max() + 1) / 2, (ys.min() + ys.max() + 1) / 2
        r = min(xs.max() + 1 - xs.min(), ys.max() + 1 - ys.min()) / 2 - 1.5 * R / 4
        yy, xx = np.mgrid[0:n, 0:n]
        d = np.sqrt((xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2)
        alpha = np.clip(r - d + 0.5, 0, 1)
        # a borda do aro pega a cor do aro (sem o verde/branco que vazou)
        ring = (d > r - 3 * R / 4) & (d <= r)
        inner = (d > r - 6 * R / 4) & (d <= r - 3 * R / 4) & (a[..., 3] > 0)
        if inner.any():
            a[ring, :3] = a[inner, :3].mean(0) * 0.8
        a[..., 3] = alpha * 255
        return Image.fromarray(a.astype(np.uint8), "RGBA")

    up, down = smooth_button()
    pieces.update({"btn-ring": up, "btn-ring-down": down, "btn": up, "btn-down": down})
    pieces["start"] = piece(starts[0], (32, 14))
    pieces["start-down"] = piece(starts[1], (32, 14))
    pieces["grille"] = piece(starts[2], (22, 14))
    pieces["lbl-a"] = old_piece("lbl-a") if "lbl-a" in old_frames and old.width < 100 else pieces.get("lbl-a")
    pieces["lbl-b"] = old_piece("lbl-b") if "lbl-b" in old_frames and old.width < 100 else pieces.get("lbl-b")
    # atlas novo: pecas empilhadas, 2 px de folga entre elas
    W = max(im.width for im in pieces.values())
    H = sum(im.height + 2 for im in pieces.values())
    atlas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    frames, y = {}, 0
    for name, im in pieces.items():
        atlas.alpha_composite(im, (0, y))
        frames[name] = {"frame": {"x": 0, "y": y, "w": im.width, "h": im.height}}
        y += im.height + 2
    atlas.save(A / "controls.png")
    meta = {"image": "controls.png", "size": {"w": W, "h": H}, "scale": "1", "res": R}
    (A / "controls.json").write_text(json.dumps({"frames": frames, "meta": meta}, indent=1))
    print("controles novos")


if __name__ == "__main__":
    backgrounds()
    enemies()
    molas()
    tilesets()
    mamae()
    raul()
    raul_run()
    raul_poses()
    raul_swim()
    new_levels()
    raul_winter()
    controls()
    dog()
    small_things()
    faces()
    icons()
