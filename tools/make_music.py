"""Recorta as musicas do Gemini (art/music/gemini/videoN.mp3) em loops sem emenda para o jogo.

Uso: python3 tools/make_music.py   (precisa de ffmpeg, numpy e scipy)

Para cada faixa: acha o andamento pela autocorrelacao da energia, pula a introducao e procura um
trecho de varios compassos cujo fim "encaixa" no comeco (mesma energia e mesmo timbre). O trecho
vira public/assets/music/<nome>.mp3 com um cruzamento curtinho na emenda.
"""
import subprocess
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "art/music/gemini"
OUT = ROOT / "public/assets/music"
SR = 22050

# faixa do Gemini (numero do video) -> nome da musica no jogo. Escolhidas pela capa de cada uma.
TRACKS = {
    "menu": 7,        # Hero's First Step
    "floresta": 2,    # Sunny Forest Path
    "aquario": 17,    # Where the Bubbles Dance
    "bolinhas": 3,    # Rainbow Ball Pit Dive
    "praia": 4,       # Palms and Pixels
    "italia": 19,     # Tuscany Hilltop Trot
    "dormir": 8,      # Moonlight Over the Quilt
    "parque": "parque-aquatico",
    "quartel": "quartel",
    "escolinha": "escolinha",
    "natacao": "natacao",
    "chile": "chile",
}
# efeitos curtos: o Gemini gerou musicas inteiras, entao usa so o comeco (inicio, fim em segundos)
JINGLES = {"vitoria": ("vitoria", 1.0, 5.0), "machucou": ("machucou", 0.0, 3.0)}
TARGET_LEN = 48.0   # duracao aproximada do loop, em segundos
SKIP = 3.0          # pula a introducao


def load(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(SR),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32)


def beat_period(x):
    hop = 512
    frames = len(x) // hop
    e = np.array([np.sqrt(np.mean(x[i * hop:(i + 1) * hop] ** 2)) for i in range(frames)])
    onset = np.maximum(0, np.diff(e))
    onset -= onset.mean()
    ac = np.correlate(onset, onset, "full")[len(onset) - 1:]
    lo, hi = int(60 / 180 * SR / hop), int(60 / 70 * SR / hop)  # 70 a 180 BPM
    lag = lo + int(np.argmax(ac[lo:hi]))
    return lag * hop / SR


def spectrum(x, i, n=8192):
    """Espectro medio (log) de uma janela de ~0.37 s a partir da amostra i: o "timbre" do momento."""
    w = x[i:i + n]
    if len(w) < n:
        return None
    mag = np.abs(np.fft.rfft(w * np.hanning(n)))[: n // 4]
    f = np.log1p(mag.reshape(-1, 16).mean(1))
    return f / (np.linalg.norm(f) + 1e-9)


def best_loop(x, beat):
    """Trecho de compassos inteiros cujo fim soa como o comeco (timbre e volume parecidos)."""
    bar = beat * 4
    n_bars = max(4, round(TARGET_LEN / bar))
    rms = lambda i: np.sqrt(np.mean(x[i:i + 4096] ** 2)) + 1e-6
    best, best_score = None, 1e18
    start = SKIP
    while start < len(x) / SR - TARGET_LEN - 4:
        a = int(start * SR)
        fa = spectrum(x, a)
        for nb in (n_bars - 2, n_bars - 1, n_bars, n_bars + 1, n_bars + 2):
            b = int((start + nb * bar) * SR)
            fb = spectrum(x, b)
            if fa is None or fb is None:
                continue
            score = (1 - float(fa @ fb)) + 0.5 * abs(np.log(rms(a) / rms(b)))
            if score < best_score:
                best, best_score = (a, b), score
        start += beat
    return best, best_score


def write(name, x, a, b):
    seg = x[a:b].copy()
    fade = int(0.12 * SR)
    tail = x[b:b + fade]
    ramp = np.linspace(0, 1, fade)
    seg[:fade] = seg[:fade] * ramp + tail * (1 - ramp)  # cruzamento curtinho na emenda
    pcm = (np.clip(seg, -1, 1) * 32767).astype(np.int16).tobytes()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "-",
                    "-ar", "44100", "-ac", "2", "-c:a", "libmp3lame", "-b:a", "128k", str(OUT / f"{name}.mp3")],
                   input=pcm, check=True)


def main():
    for name, num in TRACKS.items():
        x = load(SRC / (f"video{num}.mp3" if isinstance(num, int) else f"{num}.mp3"))
        beat = beat_period(x)
        (a, b), score = best_loop(x, beat)
        write(name, x, a, b)
        print(f"{name:9s} {str(num):16s} {60 / beat:5.1f} BPM  loop {a / SR:5.1f}s -> {b / SR:5.1f}s "
              f"({(b - a) / SR:4.1f}s)  emenda {score:.3f}")


def jingles():
    for name, (src, t0, t1) in JINGLES.items():
        fade = 0.8 if t1 - t0 > 3.5 else 0.6
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t0), "-t", str(t1 - t0), "-i", str(SRC / f"{src}.mp3"),
                        "-af", f"afade=t=in:d=0.03,afade=t=out:st={t1 - t0 - fade}:d={fade}",
                        "-ar", "44100", "-ac", "2", "-c:a", "libmp3lame", "-b:a", "128k", str(OUT / f"{name}.mp3")],
                       check=True)
        print("efeito", name, f"{t1 - t0:.1f}s")


if __name__ == "__main__":
    main()
    jingles()
