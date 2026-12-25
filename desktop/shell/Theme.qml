pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// Colores de ~/.config/qt-shell/theme.json (los que escribe «Apariencia y escritorio»)
Singleton {
    id: root
    property var data: ({})
    property bool loaded: false
    function pick(key, fallback) { return data[key] || fallback }
    function val(key, fallback) { return data[key] === undefined || data[key] === null ? fallback : data[key] }

    readonly property color accent: pick("accent", "#007aff")
    readonly property color card: dark ? "#26262a" : pick("window_bg", "#ffffff")
    readonly property color panel: dark ? "#f01c1c1f" : pick("panel_color", "#e6fafafc")
    readonly property color text: dark ? "#f5f5f7" : pick("panel_text", "#1d1d1f")
    readonly property string wallpaper: pick("wallpaper", Quickshell.env("HOME") + "/.local/share/backgrounds/oliba-bosque-claro.png")
    // "mode": lo cambia «qt-shell-labwc modo»
    readonly property bool dark: data.mode === "dark"
    readonly property string wallpaperPath: dark ? pick("wallpaper_dark", wallpaper) : wallpaper
    readonly property string wallpaperUrl: wallpaperPath.startsWith("/") ? "file://" + wallpaperPath : wallpaperPath
    function setDark(on) { Quickshell.execDetached(["qt-shell-labwc", "modo", on ? "oscuro" : "claro"]) }
    readonly property color cardText: dark ? "#f5f5f7" : "#1d1d1f"
    readonly property color dim: dark ? "#a1a1a6" : "#6e6e73"
    readonly property color hover: dark ? Qt.rgba(1, 1, 1, 0.10) : Qt.rgba(0, 0, 0, 0.055)
    readonly property color line: dark ? Qt.rgba(1, 1, 1, 0.14) : Qt.rgba(0, 0, 0, 0.10)
    readonly property color selected: Qt.rgba(accent.r, accent.g, accent.b, dark ? 0.32 : 0.14)

    readonly property string font: "Adwaita Sans"
    readonly property int radius: 16
    readonly property int fast: 160
    // Configuración de la barra superior (la escribe «Apariencia y escritorio»)
    // Transparencia del fondo del menú de aplicaciones (0-60 %), desde el Centro de control
    readonly property int launcherTransparency: Math.max(0, Math.min(60, Number(val("launcher_transparency", 20)) || 0))
    readonly property bool barVisible: false   // Titan no tiene barra: el menú se abre con la línea superior o Super
    readonly property int topInset: barVisible ? barHeight : 0
    readonly property string panelPosition: String(pick("panel_position", "top"))
    readonly property bool panelBottom: panelPosition === "bottom"
    readonly property int barHeight: Math.max(26, Math.min(72, parseInt(val("panel_height", 38)) || 38))
    readonly property int panelIconSize: Math.max(12, Math.min(32, parseInt(val("panel_icon_size", 18)) || 18))
    readonly property bool panelShowLabels: val("panel_show_labels", true) !== false
    readonly property bool panelClockDate: val("panel_clock_date", true) !== false
    readonly property bool panelClockSeconds: val("panel_clock_seconds", false) === true

    FileView {
        path: Quickshell.env("HOME") + "/.config/qt-shell/theme.json"
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoadFailed: root.loaded = true
        onLoaded: {
            try { root.data = JSON.parse(text()) } catch (e) { console.warn("theme.json no válido:", e) }
            root.loaded = true
        }
    }
}
