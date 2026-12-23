import QtQuick
import Quickshell
import Quickshell.Wayland
import Quickshell.Widgets
import Quickshell.Services.SystemTray
import Quickshell.Services.UPower

PanelWindow {
    id: bar
    signal launcherClicked()
    signal quickClicked()
    signal powerClicked()
    anchors { top: !Theme.panelBottom; bottom: Theme.panelBottom; left: true; right: true }
    implicitHeight: Theme.barHeight
    color: Theme.panel
    WlrLayershell.namespace: "qt-shell-bar"
    readonly property int itemSize: Math.max(22, Math.min(Theme.barHeight - 6, Theme.panelIconSize + 12))

    Rectangle { y: Theme.panelBottom ? 0 : parent.height - 1; width: parent.width; height: 1; color: Theme.line }

    component Hot: Rectangle {
        property alias mouse: area
        signal clicked(var event)
        height: bar.itemSize; radius: 9
        color: area.containsMouse ? Theme.hover : "transparent"
        Behavior on color { ColorAnimation { duration: 120 } }
        MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
                    onClicked: e => parent.clicked(e) }
    }

    Rectangle {
        id: menu
        x: 8; width: bar.itemSize; height: bar.itemSize; radius: 9
        anchors.verticalCenter: parent.verticalCenter
        color: menuMouse.containsMouse ? Theme.hover : "transparent"
        Behavior on color { ColorAnimation { duration: 120 } }
        Row {   // tres puntos
            anchors.centerIn: parent
            spacing: 3
            Repeater { model: 3; Rectangle { width: 4; height: 4; radius: 2; color: Theme.text } }
        }
        MouseArea { id: menuMouse; anchors.fill: parent; anchors.margins: -8; hoverEnabled: true; onClicked: bar.launcherClicked() }
    }

}
