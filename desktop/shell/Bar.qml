import QtQuick
import Quickshell
import Quickshell.Wayland
import Quickshell.Widgets
import Quickshell.Services.SystemTray
import Quickshell.Services.UPower

PanelWindow {
    id: bar
    signal launcherClicked()
    signal cornerHovered()
    signal quickClicked()
    signal powerClicked()
    property bool cornerArmed: false
    anchors { top: !Theme.panelBottom; bottom: Theme.panelBottom; left: true; right: true }
    implicitHeight: Theme.barHeight
    color: Theme.panel
    WlrLayershell.namespace: "qt-shell-bar"
    readonly property int itemSize: Math.max(22, Math.min(Theme.barHeight - 6, Theme.panelIconSize + 12))

    Rectangle { y: Theme.panelBottom ? 0 : parent.height - 1; width: parent.width; height: 1; color: Theme.line }

    // Esquina superior izquierda activa: abre el menú al llevar el ratón (un instante) o con un clic
    Timer {
        id: cornerDwell
        interval: 180
        onTriggered: if (bar.cornerArmed) { bar.cornerArmed = false; bar.cornerHovered() }
    }
    Item {
        id: hotCorner
        x: 0; y: 0
        width: 10; height: bar.height
        visible: !Theme.panelBottom
        z: 20
        MouseArea {
            anchors.fill: parent
            hoverEnabled: true
            acceptedButtons: Qt.LeftButton
            cursorShape: Qt.PointingHandCursor
            onEntered: { bar.cornerArmed = true; cornerDwell.restart() }
            onExited: { bar.cornerArmed = false; cornerDwell.stop() }
            onClicked: {
                cornerDwell.stop()
                bar.cornerArmed = false
                bar.cornerHovered()
            }
        }
    }

    // Efecto visual de la zona activa (esquina superior izquierda)
    Rectangle {
        id: cornerHalo
        x: -1; y: -1
        width: 18; height: 18; radius: 9
        color: "transparent"
        border.width: 1.5
        border.color: Theme.accent
        opacity: bar.cornerArmed ? 0.75 : 0
        scale: bar.cornerArmed ? 1.0 : 0.5
        z: 19
        Behavior on opacity { NumberAnimation { duration: 140 } }
        Behavior on scale { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
    }
    Rectangle {
        id: cornerDot
        x: 5; y: 5
        width: 7; height: 7; radius: 3.5
        color: Theme.accent
        opacity: bar.cornerArmed ? 1 : 0
        z: 21
        Behavior on opacity { NumberAnimation { duration: 120 } }
        SequentialAnimation on scale {
            running: bar.cornerArmed
            loops: Animation.Infinite
            NumberAnimation { from: 0.8; to: 1.45; duration: 420; easing.type: Easing.InOutQuad }
            NumberAnimation { from: 1.45; to: 0.8; duration: 420; easing.type: Easing.InOutQuad }
        }
    }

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
        color: menuMouse.containsMouse || bar.cornerArmed ? Theme.hover : "transparent"
        Behavior on color { ColorAnimation { duration: 120 } }
        Row {   // tres puntos
            anchors.centerIn: parent
            spacing: 3
            Repeater { model: 3; Rectangle { width: 4; height: 4; radius: 2; color: Theme.text } }
        }
        MouseArea { id: menuMouse; anchors.fill: parent; anchors.margins: -8; hoverEnabled: true; onClicked: bar.launcherClicked() }
    }

}
