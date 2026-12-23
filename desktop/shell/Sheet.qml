import QtQuick
import Quickshell
import Quickshell.Wayland

// Capa a pantalla completa con una tarjeta animada; se cierra al pulsar fuera o Esc
PanelWindow {
    id: win
    property bool open: false
    property alias cardItem: card
    property int cardWidth: 560
    property int cardHeight: 400
    property bool centered: true
    property bool overLauncher: false
    // fromCorner: la tarjeta sale de la esquina izquierda (donde está el botón/esquina del menú)
    property bool fromCorner: false
    readonly property int edge: 14
    readonly property int launcherW: Math.min(880, win.width - 2 * edge)
    readonly property int launcherH: Math.min(640, win.height - Theme.topInset - 2 * edge)
    readonly property real launcherX: edge
    readonly property real launcherY: Theme.panelBottom
        ? win.height - launcherH - Theme.topInset - edge
        : Theme.topInset + edge
    default property alias content: inner.data
    signal opened()

    visible: open || card.opacity > 0
    color: "transparent"
    anchors { top: true; bottom: true; left: true; right: true }
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.namespace: "qt-shell-overlay"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: open ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
    onOpenChanged: if (open) opened()

    MouseArea { anchors.fill: parent; onClicked: win.open = false }
    Shortcut { sequence: "Escape"; enabled: win.open; onActivated: win.open = false }

    Repeater {   // sombra suave sin efectos de GPU
        model: 8
        Rectangle {
            anchors.fill: card
            anchors.margins: -index * 2
            anchors.topMargin: -index * 2 + 5
            anchors.bottomMargin: -index * 2 - 5
            radius: card.radius + index * 2
            opacity: card.opacity
            scale: card.scale
            color: Qt.rgba(0, 0, 0, 0.018)
        }
    }
    Rectangle {
        id: card
        width: win.cardWidth
        height: Math.min(win.cardHeight, win.height - Theme.topInset - 24)
        x: win.overLauncher
           ? Math.max(12, Math.min(win.width - width - 12, win.launcherX + win.launcherW - width - 14))
           : win.fromCorner ? win.launcherX
           : (win.centered ? Math.round((win.width - width) / 2) : win.width - width - 10)
        y: win.overLauncher
           ? Math.max(Theme.topInset + 8, win.launcherY + win.launcherH - height - 74)
           : win.fromCorner ? win.launcherY
           : (Theme.panelBottom
              ? win.height - height - Theme.topInset - (win.centered ? 22 : 8)
              : Theme.topInset + (win.centered ? 22 : 8))
        radius: Theme.radius
        color: Theme.card
        border.color: Theme.line
        opacity: win.open ? 1 : 0
        scale: win.open ? 1 : (win.fromCorner ? 0.92 : 0.97)
        transformOrigin: win.overLauncher ? Item.BottomRight
                         : win.fromCorner ? (Theme.panelBottom ? Item.BottomLeft : Item.TopLeft)
                         : (win.centered
                            ? (Theme.panelBottom ? Item.Bottom : Item.Top)
                            : (Theme.panelBottom ? Item.BottomRight : Item.TopRight))
        Behavior on height { enabled: win.open; NumberAnimation { duration: Theme.fast; easing.type: Easing.OutCubic } }
        Behavior on opacity { NumberAnimation { duration: Theme.fast; easing.type: Easing.OutCubic } }
        Behavior on scale { NumberAnimation { duration: Theme.fast; easing.type: Easing.OutCubic } }
        MouseArea { anchors.fill: parent }
        FocusScope {
            id: inner
            anchors.fill: parent
            anchors.margins: 14
            focus: true
        }
    }
}
