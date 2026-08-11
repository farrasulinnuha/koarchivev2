#!/usr/bin/env python3
"""
Membangun versi siap-hosting dari index.html.

index.html ditulis untuk host Artifact, yang membungkusnya sendiri dengan
<!doctype html><head>...</head><body>. Kalau berkas itu disajikan apa adanya
oleh Vercel, browser tidak menemukan doctype dan masuk quirks mode.

Skrip ini memakai index.html sebagai satu-satunya sumber, lalu menghasilkan
folder dist/ berisi dokumen HTML utuh plus berkas pendukung Vercel.

Pakai:  python3 build-vercel.py
"""

import io
import os
import re
import json
import shutil

AKAR = os.path.dirname(os.path.abspath(__file__))
SUMBER = os.path.join(AKAR, "index.html")
DIST = os.path.join(AKAR, "dist")

JUDUL = "Arsip Koas"
DESKRIPSI = ("Arsip belajar koas: materi, outline, dan latihan soal per stase, "
             "lengkap dengan tracker IPK pribadi.")

# Warna dari palet bawaan "Nadi" dan latar terang/gelap di index.html
A1 = (0xFF, 0x5A, 0x7E)
A3 = (0xB1, 0x4A, 0xED)
TERANG = "#F2F0F6"
GELAP = "#0D0B12"


def baca_sumber():
    with io.open(SUMBER, encoding="utf-8") as f:
        return f.read()


def belah(src):
    """Pisahkan bagian yang harus masuk <head> dari sisanya."""
    if src.count("</style>") != 1:
        raise SystemExit("Diharapkan tepat satu blok <style> di index.html; "
                         "ditemukan %d. Perbarui skrip ini." % src.count("</style>"))
    potong = src.index("</style>") + len("</style>")
    return src[:potong], src[potong:]


# Host Artifact menyuntikkan reset CSS kecil yang tidak ada di hosting biasa.
# Sebagian besar sudah ditangani index.html sendiri (box-sizing, margin body,
# font kontrol form), jadi yang perlu ditambal tinggal ini.
RESET = (
    "<style>html{-webkit-text-size-adjust:100%;text-size-adjust:100%}"
    "img,svg{max-width:100%}</style>"
)


def bangun_html(src):
    kepala, badan = belah(src)
    return "\n".join([
        "<!doctype html>",
        '<html lang="id">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">',
        '<meta name="description" content="%s">' % DESKRIPSI,
        '<meta name="color-scheme" content="light dark">',
        '<meta name="theme-color" content="%s" media="(prefers-color-scheme: light)">' % TERANG,
        '<meta name="theme-color" content="%s" media="(prefers-color-scheme: dark)">' % GELAP,
        '<link rel="manifest" href="/manifest.webmanifest">',
        '<link rel="icon" href="/icon-192.png" sizes="192x192" type="image/png">',
        '<link rel="apple-touch-icon" href="/apple-touch-icon.png">',
        '<meta name="apple-mobile-web-app-capable" content="yes">',
        '<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">',
        '<meta name="apple-mobile-web-app-title" content="%s">' % JUDUL,
        RESET,
        kepala,
        "</head>",
        "<body>",
        badan.strip(),
        "</body>",
        "</html>",
        "",
    ])


def sudut_bulat(gbr, jari):
    """Terapkan sudut membulat lewat masker alpha."""
    from PIL import Image, ImageDraw
    masker = Image.new("L", gbr.size, 0)
    ImageDraw.Draw(masker).rounded_rectangle(
        [0, 0, gbr.size[0] - 1, gbr.size[1] - 1], radius=jari, fill=255)
    keluar = gbr.copy()
    keluar.putalpha(masker)
    return keluar


def cari_font(ukuran):
    from PIL import ImageFont
    kandidat = [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "/Library/Fonts/Arial Bold.ttf",
    ]
    for p in kandidat:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, ukuran)
            except Exception:
                continue
    return None


def buat_ikon(sisi, bulat=True, path=None):
    from PIL import Image, ImageDraw
    gbr = Image.new("RGB", (sisi, sisi))
    piksel = gbr.load()
    # Gradien diagonal dari A1 ke A3, sama seperti lambang di situsnya.
    for y in range(sisi):
        for x in range(sisi):
            t = (x + y) / float(2 * (sisi - 1))
            piksel[x, y] = (
                int(A1[0] + (A3[0] - A1[0]) * t),
                int(A1[1] + (A3[1] - A1[1]) * t),
                int(A1[2] + (A3[2] - A1[2]) * t),
            )
    gambar = ImageDraw.Draw(gbr)
    font = cari_font(int(sisi * 0.42))
    teks = "AK"
    if font is not None:
        kotak = gambar.textbbox((0, 0), teks, font=font)
        gambar.text(
            ((sisi - (kotak[2] - kotak[0])) / 2 - kotak[0],
             (sisi - (kotak[3] - kotak[1])) / 2 - kotak[1]),
            teks, font=font, fill=(255, 255, 255))
    else:
        # Tanpa font, pakai palang medis sebagai gantinya.
        t = int(sisi * 0.14)
        gambar.rectangle([(sisi - t) // 2, sisi // 4, (sisi + t) // 2, sisi * 3 // 4],
                         fill=(255, 255, 255))
        gambar.rectangle([sisi // 4, (sisi - t) // 2, sisi * 3 // 4, (sisi + t) // 2],
                         fill=(255, 255, 255))

    if bulat:
        gbr = sudut_bulat(gbr, int(sisi * 0.22))
    gbr.save(path, "PNG", optimize=True)
    return os.path.getsize(path)


VERCEL_JSON = {
    "$schema": "https://openapi.vercel.sh/vercel.json",
    "cleanUrls": True,
    "functions": {
        # Menyusun outline bisa makan puluhan detik. 60 detik adalah batas
        # tertinggi pada paket Hobby; kalau masih kurang, turunkan
        # CLAUDE_EFFORT ke "low" atau potong materinya.
        "api/claude.js": {"maxDuration": 60},
    },
    "headers": [
        {
            # Halamannya satu berkas dan isinya berubah tiap terbit ulang,
            # jadi jangan sampai pembeli terjebak versi lama di cache.
            "source": "/",
            "headers": [
                {"key": "Cache-Control", "value": "public, max-age=0, must-revalidate"},
                {"key": "X-Content-Type-Options", "value": "nosniff"},
                {"key": "Referrer-Policy", "value": "no-referrer"},
                {"key": "X-Frame-Options", "value": "SAMEORIGIN"},
            ],
        },
    ] + [
        # Ditulis satu per satu, bukan pola regex, supaya tidak ada
        # kemungkinan salah tafsir pola saat dipasang di Vercel.
        {
            "source": "/" + n,
            "headers": [{"key": "Cache-Control", "value": "public, max-age=604800"}],
        }
        for n in ("icon-192.png", "icon-512.png", "icon-512-maskable.png",
                  "apple-touch-icon.png", "manifest.webmanifest")
    ],
}

MANIFEST = {
    "name": JUDUL,
    "short_name": JUDUL,
    "description": DESKRIPSI,
    "start_url": "/",
    "scope": "/",
    "display": "standalone",
    "orientation": "portrait",
    "background_color": TERANG,
    "theme_color": TERANG,
    "lang": "id",
    "icons": [
        {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
        {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
        {"src": "/icon-512-maskable.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
    ],
}

ROBOTS = "User-agent: *\nAllow: /\n"

GITIGNORE = """# Vercel
.vercel

# Dependensi (proyek ini tidak butuh, tapi jaga-jaga)
node_modules/

# Berkas sampah sistem
.DS_Store
Thumbs.db

# Editor
.vscode/
.idea/

# Jangan sampai bundel mentah atau cadangan ikut ter-commit
*.bundel.txt
arsip-koas-*.json
tracker-ipk-*.json
"""

# Tanpa dependensi apa pun. Gunanya cuma dua: menandai versi Node untuk
# fungsi di /api (butuh fetch bawaan, jadi minimal 18), dan memberi tahu
# Vercel bahwa proyek ini tidak punya langkah build.
PACKAGE_JSON = {
    "name": "arsip-koas",
    "version": "1.0.0",
    "private": True,
    "description": DESKRIPSI,
    "engines": {"node": ">=18"},
    "scripts": {
        "dev": "python3 -m http.server 8000",
    },
}


def main():
    src = baca_sumber()

    sisa = sorted(set(c for c in src if ord(c) > 127))
    if sisa:
        raise SystemExit("index.html mengandung karakter non-ASCII: %r. "
                         "Jalankan penyeragaman dulu." % sisa)

    if os.path.isdir(DIST):
        shutil.rmtree(DIST)
    os.makedirs(DIST)

    html = bangun_html(src)
    with io.open(os.path.join(DIST, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)

    with io.open(os.path.join(DIST, "vercel.json"), "w", encoding="utf-8") as f:
        json.dump(VERCEL_JSON, f, indent=2)
        f.write("\n")

    with io.open(os.path.join(DIST, "manifest.webmanifest"), "w", encoding="utf-8") as f:
        json.dump(MANIFEST, f, indent=2, ensure_ascii=False)
        f.write("\n")

    with io.open(os.path.join(DIST, "robots.txt"), "w", encoding="utf-8") as f:
        f.write(ROBOTS)

    with io.open(os.path.join(DIST, ".gitignore"), "w", encoding="utf-8") as f:
        f.write(GITIGNORE)

    with io.open(os.path.join(DIST, "package.json"), "w", encoding="utf-8") as f:
        json.dump(PACKAGE_JSON, f, indent=2, ensure_ascii=False)
        f.write("\n")

    api_dir = os.path.join(DIST, "api")
    for sumber, tujuan in (("api-perangkat.js", "perangkat.js"),
                           ("api-claude.js", "claude.js"),
                           ("api-data.js", "data.js")):
        penuh = os.path.join(AKAR, sumber)
        if os.path.exists(penuh):
            if not os.path.isdir(api_dir):
                os.makedirs(api_dir)
            shutil.copyfile(penuh, os.path.join(api_dir, tujuan))

    petunjuk = os.path.join(AKAR, "dist-README.md")
    if os.path.exists(petunjuk):
        shutil.copyfile(petunjuk, os.path.join(DIST, "README.md"))

    ikon = [
        ("icon-192.png", 192, True),
        ("icon-512.png", 512, True),
        ("icon-512-maskable.png", 512, False),
        ("apple-touch-icon.png", 180, False),
    ]
    for nama, sisi, bulat in ikon:
        buat_ikon(sisi, bulat, os.path.join(DIST, nama))

    total = 0
    print("dist/ siap:")
    for akar, _, berkas in os.walk(DIST):
        for n in sorted(berkas):
            penuh = os.path.join(akar, n)
            ukuran = os.path.getsize(penuh)
            total += ukuran
            print("  %-26s %7.1f KB" % (os.path.relpath(penuh, DIST), ukuran / 1024.0))
    print("  %-26s %7.1f KB" % ("TOTAL", total / 1024.0))


if __name__ == "__main__":
    main()
