import QtQuick
import Quickshell
import Quickshell.Wayland

// Línea en el centro de la parte superior de la pantalla (como en Android): al arrastrarla hacia
// abajo el menú de aplicaciones va apareciendo con el ratón y, al soltar, se abre si se ha bajado
// lo suficiente. Un clic también lo abre.
PanelWindow {
    id: win
    property var target            // el Launcher (un Sheet): usa su «peek» mientras se arrastra
    signal pullOpen()
    readonly property real distance: 200   // px de arrastre para que el menú asome del todo
    property real startY: 0
    property bool moved: false

    anchors { top: true }
    margins.top: Theme.barVisible && !Theme.panelBottom ? Theme.barHeight : 0
    implicitWidth: 180
    implicitHeight: 12
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.namespace: "titan-pull-handle"
    WlrLayershell.layer: WlrLayer.Top
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None

    readonly property bool hot: area.containsMouse || area.pressed

    // Sombra para que se vea sobre fondos claros
    Rectangle {
        anchors.centerIn: pill
        width: pill.width + 2; height: pill.height + 2; radius: height / 2
        color: Qt.rgba(0, 0, 0, 0.28)
        opacity: pill.opacity
    }
    Rectangle {
        id: pill
        anchors.horizontalCenter: parent.horizontalCenter
        y: 4
        width: win.hot ? 92 : 60
        height: win.hot ? 5 : 4
        radius: height / 2
        color: "#ffffff"
        opacity: win.hot ? 0.95 : 0.6
        Behavior on width { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }
        Behavior on opacity { NumberAnimation { duration: 140 } }
    }

    MouseArea {
        id: area
        anchors.fill: parent
        hoverEnabled: true
        preventStealing: true
        cursorShape: pressed ? Qt.ClosedHandCursor : Qt.PointingHandCursor
        onPressed: e => {
            win.startY = e.y
            win.moved = false
            if (!win.target) return
            if (win.screen) win.target.screen = win.screen
            win.target.dragging = true
            win.target.peek = 0
        }
        onPositionChanged: e => {
            if (!pressed || !win.target) return
            var dy = e.y - win.startY
            if (Math.abs(dy) > 4) win.moved = true
            win.target.peek = Math.max(0, Math.min(1, dy / win.distance))
        }
        onReleased: {
            if (!win.target) return
            var p = win.target.peek
            win.target.dragging = false
            if (!win.moved || p > 0.3) win.pullOpen()   // clic o arrastre suficiente: abrir
            win.target.peek = 0                          // si no, vuelve a esconderse animado
        }
    }
}
