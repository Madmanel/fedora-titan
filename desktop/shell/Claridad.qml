import QtQuick
import Quickshell

// Mira si una zona del fondo de pantalla pide texto oscuro o claro. No carga la imagen otra vez:
// usa una copia de 16x16 de lo que ya está pintado ahí, y solo cuando cambia el fondo.
// (Con Canvas se cierra el panel al leer los píxeles; por eso pasa por un archivo en memoria.)
ShaderEffectSource {
    id: copia
    property rect zona          // en la pantalla
    property bool clara: false  // true: ahí se lee mejor el texto oscuro
    property bool medida: false // ya se ha mirado alguna vez
    property int vuelta: 0      // dos archivos por turnos: con el mismo nombre no se volvería a leer
    width: 16; height: 16
    textureSize: Qt.size(16, 16)
    sourceRect: zona
    live: false

    // La espera da tiempo a que el fondo nuevo esté pintado: antes se copiaría el anterior
    function medir() { espera.restart() }
    onZonaChanged: if (medida) medir()
    Timer {
        id: espera
        interval: 300
        onTriggered: {
            if (copia.zona.width < 1 || copia.zona.height < 1) return
            copia.scheduleUpdate()
            copia.grabToImage(r => {
                copia.vuelta = 1 - copia.vuelta
                var ruta = Quickshell.env("XDG_RUNTIME_DIR") + "/titan-fondo-" + copia.vuelta + ".png"
                if (r.saveToFile(ruta)) colores.source = "file://" + ruta
            }, Qt.size(16, 16))
        }
    }
    ColorQuantizer {
        id: colores
        depth: 2            // los cuatro colores principales
        rescaleSize: 16
        onColorsChanged: {
            if (!colors.length) return
            var lin = v => v <= 0.04045 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4)
            var luz = colors.map(c => 0.2126 * lin(c.r) + 0.7152 * lin(c.g) + 0.0722 * lin(c.b))
            // El peor contraste que tendría cada texto
            var conBlanco = 1.05 / (Math.max(...luz) + 0.05)
            var conOscuro = (Math.min(...luz) + 0.05) / 0.062
            copia.clara = conOscuro > conBlanco
            copia.medida = true
        }
    }
}
