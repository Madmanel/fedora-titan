//@ pragma Env QT_NO_XDG_DESKTOP_PORTAL=1
import QtQuick
import Quickshell
import Quickshell.Wayland

// Menú de Ctrl+Alt+Supr. Va en un proceso aparte que solo existe mientras está en pantalla
// (qt-shell-labwc emergencia): no gasta memoria en reposo y se abre aunque el resto del
// escritorio esté colgado. La capa «overlay» queda por encima de las apps a pantalla completa.
ShellRoot {
    Component.onCompleted: Quickshell.watchFiles = false

    PanelWindow {   // sin pantalla asignada: sale en la que se está usando
        id: win
        color: "transparent"
        anchors { top: true; bottom: true; left: true; right: true }
        exclusionMode: ExclusionMode.Ignore
        WlrLayershell.namespace: "oliba-emergencia"
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.Exclusive

        Shortcut { sequence: "Escape"; onActivated: Qt.quit() }
        Rectangle {
            anchors.fill: parent
            color: Theme.dark ? "#b3000000" : "#80000000"
            MouseArea { anchors.fill: parent; onClicked: Qt.quit() }
        }
        Rectangle {
            anchors.centerIn: parent
            width: 380
            height: actions.implicitHeight + 40
            radius: Theme.radius
            color: Theme.card
            border.color: Theme.line
            MouseArea { anchors.fill: parent }
            SessionActions {
                id: actions
                anchors { fill: parent; margins: 20 }
                focus: true
                withMonitor: true
                onDone: Qt.quit()
                Component.onCompleted: reset()
            }
        }
        Txt {
            anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 36 }
            text: "Esc para volver"; color: "#ffffff"; opacity: 0.8
        }
    }
}
