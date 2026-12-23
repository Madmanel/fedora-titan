import QtQuick
import Quickshell
import Quickshell.Wayland

// Esquina superior izquierda activa cuando la barra superior está oculta: basta con llevar el
// ratón a la esquina (un instante, para que no se abra sin querer) o hacer clic en ella.
PanelWindow {
    id: win
    signal hovered()
    property bool armed: false
    anchors { top: true; left: true }
    implicitWidth: 20
    implicitHeight: 20
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.namespace: "titan-hot-corner"
    WlrLayershell.layer: WlrLayer.Top
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None

    Timer {
        id: dwell
        interval: 180
        onTriggered: if (win.armed) { win.armed = false; win.hovered() }
    }

    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton
        cursorShape: Qt.PointingHandCursor
        onEntered: { win.armed = true; dwell.restart() }
        onExited: { win.armed = false; dwell.stop() }
        onClicked: {
            dwell.stop()
            win.armed = false
            win.hovered()
        }
    }
    Rectangle {
        x: -1; y: -1
        width: 18; height: 18; radius: 9
        color: "transparent"
        border.width: 1.5
        border.color: Theme.accent
        opacity: win.armed ? 0.75 : 0
        scale: win.armed ? 1.0 : 0.5
        Behavior on opacity { NumberAnimation { duration: 140 } }
        Behavior on scale { NumberAnimation { duration: 180; easing.type: Easing.OutCubic } }
    }
    Rectangle {
        x: 5; y: 5
        width: 7; height: 7; radius: 3.5
        color: Theme.accent
        opacity: win.armed ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 120 } }
        SequentialAnimation on scale {
            running: win.armed
            loops: Animation.Infinite
            NumberAnimation { from: 0.8; to: 1.45; duration: 420; easing.type: Easing.InOutQuad }
            NumberAnimation { from: 1.45; to: 0.8; duration: 420; easing.type: Easing.InOutQuad }
        }
    }
}
