import QtQuick
import QtQuick.Effects
import Quickshell
import Quickshell.Widgets

// Icono simbólico teñido con el color del texto
IconImage {
    id: glyph
    property string name
    property color tint: Theme.text
    implicitSize: 16
    source: Quickshell.iconPath(name, "image-missing")
    layer.enabled: true
    layer.effect: MultiEffect { brightness: 1; colorization: 1; colorizationColor: glyph.tint }
}
