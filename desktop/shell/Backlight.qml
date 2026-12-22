pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// Brillo de la pantalla. Lo escribe logind, así que no hace falta ser root
Singleton {
    id: root
    property string device: ""
    property int max: 0
    property int raw: 0
    readonly property bool available: max > 0
    readonly property real value: available ? raw / max : 0
    signal changed()

    function set(v) {
        if (!available) return
        raw = Math.round(Math.max(0.02, Math.min(1, v)) * max)
        writer.restart()
        changed()
    }
    function refresh() { reader.running = true }

    Timer {   // agrupa los cambios al arrastrar el control
        id: writer
        interval: 30
        onTriggered: Quickshell.execDetached(["busctl", "call", "org.freedesktop.login1",
            "/org/freedesktop/login1/session/auto", "org.freedesktop.login1.Session",
            "SetBrightness", "ssu", "backlight", root.device, String(root.raw)])
    }
    Process {
        id: reader
        running: true
        command: ["sh", "-c", "for d in /sys/class/backlight/*; do [ -r $d/brightness ] && echo $(basename $d) $(cat $d/brightness $d/max_brightness) && break; done"]
        stdout: StdioCollector {
            onStreamFinished: {
                var p = text.trim().split(" ")
                if (p.length === 3) { root.device = p[0]; root.raw = +p[1]; root.max = +p[2] }
            }
        }
    }
}
