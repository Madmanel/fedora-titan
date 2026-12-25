pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// Textos del escritorio en el idioma del sistema. En castellano no se lee nada: son los del código.
// packaging/idiomas/idiomas.py escribe el archivo y pone Idioma.t() en cada texto que está en su lista.
Singleton {
    id: root
    readonly property string idioma: {
        var v = String(Quickshell.env("LC_ALL") || Quickshell.env("LC_MESSAGES") || Quickshell.env("LANG") || "").substring(0, 2)
        return v === "ca" || v === "en" ? v : "es"
    }
    readonly property var textos: {
        if (idioma === "es") return ({})
        try { return JSON.parse(archivo.text()) } catch (e) { return ({}) }
    }
    function t(texto) { return textos[texto] || texto }

    FileView {
        id: archivo
        path: root.idioma === "es" ? "" : (Quickshell.env("TITAN_IDIOMAS") || "/usr/share/titan/idiomas") + "/" + root.idioma + "/shell.json"
        blockLoading: true
        printErrors: false
    }
}
