"""Hoja de estilo común de las apps: las medidas del Centro de control y de Archivos.

Va detrás de la hoja propia de cada app, así que manda en lo que comparten: títulos, botones, casillas,
desplegables, números, deslizadores y barras de desplazamiento."""
import os

UI = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ui").replace("\\", "/")


def _mezcla(a: str, b: str, t: float) -> str:
    x, y = (tuple(int(c.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)) for c in (a, b))
    return "#%02x%02x%02x" % tuple(round(p + (q - p) * t) for p, q in zip(x, y))


def qss(c: dict) -> str:
    card, line, text, sub, hover = c["card"], c["line"], c["text"], c["sub"], c["hover"]
    acento, sobre = c["accent"], c["onaccent"]
    suave = _mezcla(card, acento, 0.16)
    encima = _mezcla(acento, "#ffffff", 0.12)
    # Texto sobre lo elegido: como en el Centro de control, más claro en oscuro y más oscuro en claro
    oscuro = int(card.lstrip("#")[:2], 16) < 128
    elegido = _mezcla(acento, "#ffffff" if oscuro else "#000000", 0.5)
    return f"""
    QLabel#tituloPagina, QLabel#titulopagina {{ font-size: 17pt; font-weight: 600; }}
    QLabel#marca {{ font-size: 15pt; font-weight: 600; }}
    QLabel#ajustesTitulo, QLabel#ajusteTitulo, QLabel#tarjetatitulo, QLabel[rol="titulo"] {{
        font-size: 10.5pt; font-weight: 600; }}
    QPushButton#primario, QPushButton#principal, QPushButton#Accent {{ background: {acento}; color: {sobre};
        border: 1px solid {acento}; border-radius: 8px; padding: 6px 14px; font-size: 10pt; font-weight: 400; }}
    QPushButton#primario:hover, QPushButton#principal:hover, QPushButton#Accent:hover {{ background: {encima};
        border-color: {encima}; }}
    QPushButton#primario:disabled, QPushButton#principal:disabled, QPushButton#Accent:disabled {{
        background: {line}; border-color: {line}; color: {sub}; }}
    QPushButton#secundario {{ background: {card}; color: {text}; border: 1px solid {line}; border-radius: 8px;
        padding: 6px 14px; font-size: 10pt; font-weight: 400; }}
    QPushButton#secundario:hover {{ background: {hover}; border-color: {line}; }}
    QPushButton#chip {{ background: {card}; color: {text}; border: 1px solid {line}; border-radius: 8px;
        padding: 5px 12px; font-size: 9.5pt; font-weight: 400; }}
    QPushButton#chip:hover {{ background: {hover}; color: {text}; border-color: {line}; }}
    QPushButton#chip:checked {{ background: {suave}; color: {elegido}; border-color: {suave}; }}
    QPushButton#chip:disabled {{ color: {sub}; }}
    QPushButton#nav {{ border-radius: 8px; padding: 8px 10px; font-size: 10pt; }}
    QPushButton#nav:checked {{ background: {suave}; color: {elegido}; }}
    QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px; border: 1px solid {_mezcla(line, sub, 0.45)};
        background: {card}; }}
    QCheckBox::indicator:hover {{ border-color: {acento}; }}
    QCheckBox::indicator:checked {{ background: {acento}; border-color: {acento}; image: url("{UI}/marca.svg"); }}
    QCheckBox::indicator:checked:disabled {{ background: {sub}; border-color: {sub}; }}
    QComboBox, QSpinBox, QDoubleSpinBox {{ background: {card}; color: {text}; border: 1px solid {line};
        border-radius: 8px; padding: 5px 26px 5px 10px; }}
    QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border-color: {acento}; }}
    QComboBox::drop-down {{ border: none; background: transparent; width: 26px; }}
    QComboBox::down-arrow {{ image: url("{UI}/abajo.svg"); width: 12px; height: 12px; }}
    QComboBox QAbstractItemView {{ background: {card}; color: {text}; border: 1px solid {line}; outline: 0;
        padding: 4px; selection-background-color: {suave}; selection-color: {elegido}; }}
    QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right;
        width: 20px; margin: 2px 3px 0 0; border: none; border-radius: 4px; background: transparent; }}
    QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-origin: border;
        subcontrol-position: bottom right; width: 20px; margin: 0 3px 2px 0; border: none; border-radius: 4px;
        background: transparent; }}
    QSpinBox::up-button:hover, QSpinBox::down-button:hover, QDoubleSpinBox::up-button:hover,
    QDoubleSpinBox::down-button:hover {{ background: {hover}; }}
    QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url("{UI}/arriba.svg"); width: 10px; height: 10px; }}
    QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url("{UI}/abajo.svg"); width: 10px; height: 10px; }}
    QSlider::groove:horizontal, QSlider#volumen::groove:horizontal, QSlider#progreso::groove:horizontal {{
        height: 4px; background: {line}; border-radius: 2px; }}
    QSlider::sub-page:horizontal, QSlider#volumen::sub-page:horizontal, QSlider#progreso::sub-page:horizontal {{
        background: {acento}; border-radius: 2px; }}
    QSlider::handle:horizontal, QSlider#volumen::handle:horizontal, QSlider#progreso::handle:horizontal {{
        width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; background: {acento}; }}
    QScrollBar:vertical {{ background: transparent; width: 14px; margin: 0; }}
    QScrollBar:horizontal {{ background: transparent; height: 14px; margin: 0; }}
    QScrollBar::handle:vertical {{ background: rgba(128, 128, 128, 0.45); border-radius: 3px; min-height: 32px;
        min-width: 0; margin: 2px 2px 2px 6px; }}
    QScrollBar::handle:horizontal {{ background: rgba(128, 128, 128, 0.45); border-radius: 3px; min-width: 32px;
        min-height: 0; margin: 6px 2px 2px 2px; }}
    QScrollBar::handle:vertical:hover, QScrollBar::handle:horizontal:hover {{ background: rgba(128, 128, 128, 0.7); }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; background: none; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}
    QMenu {{ background: {card}; color: {text}; border: 1px solid {line}; border-radius: 10px; padding: 6px; }}
    QMenu::item {{ padding: 6px 28px 6px 10px; border-radius: 6px; background: transparent; }}
    QMenu::item:selected {{ background: {suave}; color: {text}; }}
    """
