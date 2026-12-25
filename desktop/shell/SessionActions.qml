import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import Quickshell.Widgets

// Bloquear, suspender, cerrar sesión, reiniciar y apagar. Lo comparten el menú de sesión
// (SessionMenu) y el de Ctrl+Alt+Supr (emergencia.qml, que añade el monitor de procesos).
// Lo que cierra programas pasa por una confirmación
Item {
    id: root
    property bool withMonitor: false
    property int selected: -1          // opción elegida con el teclado
    property var pending: null         // acción que espera confirmación
    property string uptime: ""
    readonly property int windows: ToplevelManager.toplevels.values.filter(t => !t.parent).length
    readonly property int base: withMonitor ? 1 : 0   // posición de «Bloquear» en la lista
    readonly property var actions: (withMonitor ? [
        { icon: "titan-monitor", text: "Monitor de procesos", cmd: ["titan-monitor", "--aplicaciones"] }] : []).concat([
        { icon: "system-lock-screen-symbolic", text: "Bloquear", cmd: ["qt-shell-labwc", "bloquear"] },
        { icon: "weather-clear-night-symbolic", text: "Suspender", cmd: ["systemctl", "suspend"] },
        { icon: "system-log-out-symbolic", text: "Cerrar sesión", ask: "¿Cerrar la sesión?", cmd: ["titan-logout"] },
        { icon: "system-reboot-symbolic", text: "Reiniciar", ask: "¿Reiniciar el equipo?", cmd: ["systemctl", "reboot", "--no-wall"] },
        { icon: "system-shutdown-symbolic", text: "Apagar", ask: "¿Apagar el equipo?", cmd: ["systemctl", "poweroff", "--no-wall"] }])
    signal done()                      // ya se ha lanzado la acción: el menú se puede cerrar

    implicitHeight: pending ? confirm.implicitHeight : menu.implicitHeight

    function reset() { pending = null; selected = withMonitor ? 0 : -1; clock.reload(); keys.forceActiveFocus() }
    function choose(i) {
        var a = actions[i]
        if (a.ask) { pending = a; selected = 1 } else run(a)
    }
    function run(a) { Quickshell.execDetached(a.cmd); done() }
    function move(n) {
        var t = actions.length
        if (pending) selected = selected === 0 ? 1 : 0
        else selected = selected < 0 ? (n > 0 ? 0 : t - 1) : (selected + n + t) % t
    }

    FileView {
        id: clock
        path: "/proc/uptime"
        onLoaded: {
            var min = Math.floor(parseFloat(text()) / 60), h = Math.floor(min / 60), d = Math.floor(h / 24)
            root.uptime = d ? d + (d > 1 ? " días" : " día") : h ? h + " h " + min % 60 + " min" : min + " min"
        }
    }
    Item {
        id: keys
        focus: true
        Keys.onPressed: e => {
            if (e.key === Qt.Key_Down || e.key === Qt.Key_Right || e.key === Qt.Key_Tab) root.move(1)
            else if (e.key === Qt.Key_Up || e.key === Qt.Key_Left || e.key === Qt.Key_Backtab) root.move(-1)
            else if (e.key === Qt.Key_Return || e.key === Qt.Key_Enter || e.key === Qt.Key_Space) {
                if (e.isAutoRepeat) return            // mantener Intro no confirma solo
                if (!root.pending) { if (root.selected >= 0) root.choose(root.selected) }
                else if (root.selected === 1) root.run(root.pending)
                else { root.pending = null; root.selected = -1 }
            } else return
            e.accepted = true
        }
    }

    component Tile: Rectangle {
        id: tile
        required property int action
        width: (menu.width - 8) / 2; height: 68; radius: 12
        color: tileMouse.containsMouse || root.selected === action ? Theme.selected : Theme.hover
        Behavior on color { ColorAnimation { duration: 120 } }
        Column {
            anchors.centerIn: parent
            spacing: 7
            Glyph { anchors.horizontalCenter: parent.horizontalCenter; implicitSize: 20; tint: Theme.cardText; name: root.actions[tile.action].icon }
            Txt { text: root.actions[tile.action].text; font.weight: Font.Normal }
        }
        MouseArea { id: tileMouse; anchors.fill: parent; hoverEnabled: true; onClicked: root.choose(tile.action) }
    }
    component Choice: Rectangle {
        id: choice
        property string label
        property int index
        property bool strong: false
        signal clicked()
        width: (confirm.width - 8) / 2; height: 38; radius: 11
        color: strong ? (choiceMouse.containsMouse ? "#d13c41" : "#e5484d") : (choiceMouse.containsMouse ? Theme.selected : Theme.hover)
        border.width: root.selected === index ? 2 : 0
        border.color: strong ? (Theme.dark ? "#ffb3b5" : "#8f1d21") : Theme.accent
        Txt { anchors.centerIn: parent; text: choice.label; font.weight: Font.Normal; color: choice.strong ? "#ffffff" : Theme.cardText }
        MouseArea { id: choiceMouse; anchors.fill: parent; hoverEnabled: true; onClicked: choice.clicked() }
    }

    Column {
        id: menu
        width: parent.width
        spacing: 8
        opacity: root.pending ? 0 : 1
        visible: opacity > 0
        enabled: !root.pending
        Behavior on opacity { NumberAnimation { duration: 110 } }
        Item {
            width: parent.width; height: 48
            Rectangle {
                id: avatar
                x: 4; width: 40; height: 40; radius: 20; color: Theme.accent
                anchors.verticalCenter: parent.verticalCenter
                Txt { anchors.centerIn: parent; text: (Quickshell.env("USER") || "?").charAt(0).toUpperCase(); color: "#ffffff"; font.pixelSize: 18; font.weight: Font.Normal }
            }
            Column {
                anchors { left: avatar.right; leftMargin: 12; right: parent.right; verticalCenter: parent.verticalCenter }
                spacing: 2
                Txt { width: parent.width; text: Quickshell.env("USER"); font.pixelSize: 15; font.weight: Font.Normal }
                Txt { width: parent.width; text: "Encendido hace " + root.uptime; color: Theme.dim; font.pixelSize: 12 }
            }
        }
        Rectangle {   // solo en el menú de Ctrl+Alt+Supr
            visible: root.withMonitor
            width: parent.width; height: 64; radius: 12
            color: monitorMouse.containsMouse || root.selected === 0 ? Theme.selected : Theme.hover
            Behavior on color { ColorAnimation { duration: 120 } }
            IconImage { id: monitorIcon; x: 14; anchors.verticalCenter: parent.verticalCenter; implicitSize: 36
                        source: root.withMonitor ? Quickshell.iconPath("titan-monitor", "utilities-system-monitor") : "" }
            Column {
                anchors { left: monitorIcon.right; leftMargin: 12; right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
                spacing: 2
                Txt { width: parent.width; text: "Monitor de procesos"; font.pixelSize: 15 }
                Txt { width: parent.width; text: "Cerrar una aplicación que no responde"; color: Theme.dim; font.pixelSize: 12 }
            }
            MouseArea { id: monitorMouse; anchors.fill: parent; hoverEnabled: true; onClicked: root.choose(0) }
        }
        Row { spacing: 8; Tile { action: root.base } Tile { action: root.base + 1 } }
        Column {
            width: parent.width
            spacing: 2
            Repeater {
                model: [root.base + 2, root.base + 3, root.base + 4]
                MenuRow { required property int modelData; icon: root.actions[modelData].icon; text: root.actions[modelData].text
                          selected: root.selected === modelData; onTriggered: root.choose(modelData) }
            }
        }
    }
    Column {
        id: confirm
        width: parent.width
        spacing: 6
        opacity: root.pending ? 1 : 0
        visible: opacity > 0
        enabled: !!root.pending
        Behavior on opacity { NumberAnimation { duration: Theme.fast } }
        Item {
            width: parent.width; height: 58
            Rectangle { anchors.centerIn: parent; width: 46; height: 46; radius: 23; color: Qt.rgba(0.9, 0.28, 0.3, 0.16)
                Glyph { anchors.centerIn: parent; implicitSize: 22; tint: "#e5484d"; name: root.pending ? root.pending.icon : "system-shutdown-symbolic" } }
        }
        Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; font.pixelSize: 16; font.weight: Font.Normal; text: root.pending ? root.pending.ask : "" }
        Txt { width: parent.width; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap; color: Theme.dim; font.pixelSize: 12; bottomPadding: 8
              text: root.windows === 0 ? "No hay ventanas abiertas."
                  : root.windows === 1 ? "Se cerrará la ventana abierta. Guarda antes tu trabajo."
                  : "Se cerrarán las " + root.windows + " ventanas abiertas. Guarda antes tu trabajo." }
        Row {
            spacing: 8
            Choice { index: 0; label: "Cancelar"; onClicked: { root.pending = null; root.selected = -1 } }
            Choice { index: 1; strong: true; label: root.pending ? root.pending.text : ""; onClicked: root.run(root.pending) }
        }
    }
}
