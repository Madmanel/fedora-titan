pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

Singleton {
    id: root
    property string icon: "network-offline-symbolic"
    property string label: "Sin conexión"
    Process {
        id: query
        running: true
        command: ["nmcli", "-t", "-f", "TYPE,STATE,CONNECTION", "device"]
        stdout: StdioCollector {
            onStreamFinished: {
                var icon = "network-offline-symbolic", label = "Sin conexión"
                var lines = text.trim().split("\n")
                for (var i = 0; i < lines.length; ++i) {
                    var p = lines[i].split(":")
                    if (p[1] !== "connected" && p[1] !== "conectado") continue
                    if (p[0] === "ethernet") { icon = "network-wired-symbolic"; label = p.slice(2).join(":"); break }
                    if (p[0] === "wifi") { icon = "network-wireless-symbolic"; label = p.slice(2).join(":") }
                }
                root.icon = icon; root.label = label
            }
        }
        environment: ({ LC_ALL: "C.UTF-8" })
    }
    Process {   // avisa de los cambios; así no hay que preguntar cada poco
        running: true
        command: ["setpriv", "--pdeathsig", "TERM", "nmcli", "monitor"]   // se cierra con el panel
        stdout: SplitParser { onRead: later.restart() }
    }
    Timer { id: later; interval: 400; onTriggered: query.running = true }
}
