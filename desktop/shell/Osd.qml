import QtQuick
import Quickshell
import Quickshell.Wayland

// Aviso breve al cambiar volumen o brillo con el teclado
PanelWindow {
    id: osd
    property bool shown: false
    property bool ready: false
    property bool brightness: false
    property bool suppressed: false
    function show(b) { if (ready && !suppressed) { brightness = b; shown = true; hide.restart() } }

    visible: shown && !suppressed
    color: "transparent"
    anchors.bottom: true
    margins.bottom: 60
    implicitWidth: 260
    implicitHeight: 52
    exclusionMode: ExclusionMode.Ignore
    mask: Region {}
    WlrLayershell.namespace: "qt-shell-osd"
    WlrLayershell.layer: WlrLayer.Overlay

    Rectangle { anchors.fill: parent; radius: 26; color: Theme.card; border.color: Theme.line
        Level { anchors { left: parent.left; right: parent.right; margins: 18; verticalCenter: parent.verticalCenter }
                interactive: false
                icon: osd.brightness ? "display-brightness-symbolic" : Audio.icon
                value: osd.brightness ? Backlight.value : (Audio.muted ? 0 : Audio.volume) } }

    Timer { id: hide; interval: 1300; onTriggered: osd.shown = false }
    // Al arrancar, el volumen y el brillo cambian al leerse por primera vez: eso no se avisa
    Timer { interval: 2500; running: Audio.available; onTriggered: osd.ready = true }
    Timer { interval: 15000; running: true; onTriggered: osd.ready = true }   // equipos sin sonido
    Connections { target: Audio; function onVolumeChanged() { osd.show(false) } function onMutedChanged() { osd.show(false) } }
    Connections { target: Backlight; function onChanged() { osd.show(true) } }
}
