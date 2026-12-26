#!/usr/bin/python3
"""Iconos de las apps con el estilo de los de Oliba: degradado en diagonal, esquinas redondeadas y
símbolo blanco. Uso: python3 generar.py → escribe un SVG por paquete junto a este archivo."""
import os

AQUI = os.path.dirname(os.path.abspath(__file__))
T = 'fill="none" stroke="#fff" stroke-linecap="round" stroke-linejoin="round"'
ICONOS = {
    # paquete: (color claro, color oscuro, dibujo)
    "musickey": ("#c084fc", "#7e22ce",
        f'<path d="M50 88V38l42-9v50" {T} stroke-width="8"/><path d="M50 50l42-9" {T} stroke-width="8"/>'
        '<ellipse cx="39" cy="89" rx="14" ry="11" fill="#fff"/><ellipse cx="81" cy="80" rx="14" ry="11" fill="#fff"/>'),
    "radiokey": ("#fbbf24", "#d97706",
        f'<path d="M36 46l50-19" {T} stroke-width="6"/><rect x="22" y="46" width="84" height="56" rx="10" fill="#fff" opacity="0.96"/>'
        '<circle cx="47" cy="74" r="16" fill="#d97706"/><circle cx="47" cy="74" r="6" fill="#fff"/>'
        '<g stroke="#d97706" stroke-width="6" stroke-linecap="round"><path d="M74 62h20"/><path d="M74 74h20"/><path d="M74 86h20"/></g>'),
    "podcastkey": ("#f472b6", "#be185d",
        f'<rect x="50" y="22" width="28" height="48" rx="14" fill="#fff"/><path d="M36 58a28 28 0 0 0 56 0" {T} stroke-width="7"/>'
        f'<path d="M64 87v15M48 103h32" {T} stroke-width="7"/>'),
    "agendakey": ("#f87171", "#dc2626",
        '<rect x="24" y="30" width="80" height="74" rx="11" fill="#fff" opacity="0.96"/>'
        '<path d="M24 52V41a11 11 0 0 1 11-11h58a11 11 0 0 1 11 11v11z" fill="#fecaca"/>'
        f'<path d="M44 22v15M84 22v15" {T} stroke-width="7"/>'
        '<g fill="#dc2626"><rect x="36" y="61" width="13" height="13" rx="3"/><rect x="79" y="61" width="13" height="13" rx="3" opacity="0.4"/>'
        '<rect x="57.500" y="61" width="13" height="13" rx="3" opacity="0.4"/><rect x="36" y="81" width="13" height="13" rx="3" opacity="0.4"/>'
        '<rect x="57.500" y="81" width="13" height="13" rx="3" opacity="0.4"/></g>'),
    "gitkey": ("#64748b", "#1e293b",
        f'<path d="M44 40v48" {T} stroke-width="7"/><path d="M84 50c0 18-40 12-40 30" {T} stroke-width="7"/>'
        '<g fill="#fff"><circle cx="44" cy="34" r="12"/><circle cx="44" cy="94" r="12"/><circle cx="84" cy="44" r="12"/></g>'
        '<g fill="#334155"><circle cx="44" cy="34" r="5"/><circle cx="44" cy="94" r="5"/><circle cx="84" cy="44" r="5"/></g>'),
    "torrentkey": ("#4ade80", "#15803d",
        '<path d="M30 28h20v36a14 14 0 0 0 28 0V28h20v36a34 34 0 0 1-68 0z" fill="#fff" opacity="0.96"/>'
        '<g fill="#15803d" opacity="0.75"><rect x="30" y="28" width="20" height="14"/><rect x="78" y="28" width="20" height="14"/></g>'
        f'<path d="M64 28v28M54 47l10 10 10-10" {T} stroke-width="6"/>'),
    "visorstl": ("#22d3ee", "#0e7490",
        '<path d="M64 24l36 20-36 20-36-20z" fill="#fff"/><path d="M28 50l33 19v37L28 87z" fill="#fff" opacity="0.8"/>'
        '<path d="M100 50L67 69v37l33-19z" fill="#fff" opacity="0.55"/>'),
    "pythonkey": ("#5b9bd5", "#1e4e79",
        '<path d="M63 22c-17 0-19 8-19 15v9h21v4H34c-9 0-14 7-14 16s5 16 13 16h8v-9c0-9 7-15 15-15h20c7 0 12-5 12-12V37c0-9-8-15-25-15z" fill="#fff"/>'
        '<path d="M65 106c17 0 19-8 19-15v-9H63v-4h31c9 0 14-7 14-16s-5-16-13-16h-6v9c0 9-7 15-15 15H54c-7 0-12 5-12 12v9c0 9 6 15 23 15z" fill="#ffd95e"/>'
        '<circle cx="55" cy="34" r="4.500" fill="#1e4e79"/><circle cx="73" cy="94" r="4.500" fill="#1e4e79"/>'),
    "pdfparade": ("#fb923c", "#c2410c",
        '<path d="M32 20h42l20 20v66H32z" fill="#fff" opacity="0.96"/><path d="M74 20v20h20" fill="#fed7aa"/>'
        '<g stroke="#ea580c" stroke-width="6" stroke-linecap="round" opacity="0.85"><path d="M44 54h36"/><path d="M44 68h24"/></g>'
        '<path d="M58 96l4-15 32-32a7.800 7.800 0 0 1 11 11L73 92z" fill="#7c2d12"/><path d="M58 96l4-15 11 11z" fill="#fed7aa"/>'),
    "taskora": ("#a5b4fc", "#4f46e5",
        '<g fill="#fff"><rect x="22" y="28" width="24" height="72" rx="7" opacity="0.6"/>'
        '<rect x="52" y="28" width="24" height="50" rx="7" opacity="0.6"/><rect x="82" y="28" width="24" height="36" rx="7" opacity="0.6"/>'
        '<rect x="27" y="34" width="14" height="13" rx="3"/><rect x="27" y="53" width="14" height="13" rx="3"/>'
        '<rect x="57" y="34" width="14" height="13" rx="3"/><rect x="87" y="34" width="14" height="13" rx="3"/>'
        '<circle cx="84" cy="87" r="20"/></g>'
        '<path d="M75 87l7 7 12-13" fill="none" stroke="#4f46e5" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>'),
    "medianas": ("#2dd4bf", "#0f766e",
        '<rect x="20" y="28" width="88" height="60" rx="11" fill="#fff" opacity="0.96"/>'
        '<path d="M55 43.500v29a3 3 0 0 0 4.500 2.600l25-14.500a3 3 0 0 0 0-5.200l-25-14.500a3 3 0 0 0-4.500 2.600z" fill="#0f766e"/>'
        f'<path d="M46 101h36" {T} stroke-width="7"/>'),
    "connorai": ("#38bdf8", "#1e40af",
        f'<path d="M95 38a40 40 0 1 0 0 52" {T} stroke-width="13"/>'
        f'<path d="M52 53l12 11-12 11" {T} stroke-width="7"/><path d="M74 77h20" {T} stroke-width="7"/>'),
}

for nombre, (claro, oscuro, dibujo) in ICONOS.items():
    with open(os.path.join(AQUI, nombre + ".svg"), "w", encoding="utf-8") as f:
        f.write('<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128"><defs>'
                f'<linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{claro}"/>'
                f'<stop offset="1" stop-color="{oscuro}"/></linearGradient></defs>'
                f'<rect x="4" y="4" width="120" height="120" rx="28" fill="url(#g)"/>{dibujo}</svg>\n')
print("iconos:", len(ICONOS))
