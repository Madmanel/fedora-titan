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
    // peek (0-1): la tarjeta asoma mientras se arrastra la línea superior (TopEdge) sin estar abierta
    property real peek: 0
    // Opacidad del fondo de la tarjeta (1 = opaca); el contenido se dibuja siempre nítido
    property real cardAlpha: 1
    readonly property color cardBg: Qt.rgba(Theme.card.r, Theme.card.g, Theme.card.b, cardAlpha)
    property bool dragging: false
    readonly property int edge: 22
    readonly property int launcherW: Math.min(960, win.width - 2 * edge)
    readonly property int launcherH: Math.min(640, win.height - Theme.topInset - 2 * edge)
    readonly property real launcherX: Math.round((win.width - launcherW) / 2)
    readonly property real launcherY: Theme.panelBottom
        ? win.height - launcherH - Theme.topInset - edge
        : Theme.topInset + edge
    default property alias content: inner.data
    signal opened()

    visible: open || card.opacity > 0 || peek > 0
    color: "transparent"
    anchors { top: true; bottom: true; left: true; right: true }
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.namespace: "qt-shell-overlay"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: open ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None
    onOpenChanged: if (open) opened()
    function goBack() { open = false }

    MouseArea { anchors.fill: parent; onClicked: win.open = false }
    Shortcut { sequence: "Escape"; enabled: win.open; onActivated: win.goBack() }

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
           : (win.centered ? Math.round((win.width - width) / 2) : win.width - width - 10)
        y: win.overLauncher
           ? Math.max(Theme.topInset + 8, win.launcherY + win.launcherH - height - 74)
           : (Theme.panelBottom
              ? win.height - height - Theme.topInset - (win.centered ? 22 : 8)
              : Theme.topInset + (win.centered ? 22 : 8))
        radius: Theme.radius
        color: win.cardBg
        border.color: Theme.line
        opacity: win.open ? 1 : win.peek
        scale: win.open ? 1 : 0.94 + 0.06 * win.peek
        // al desplegar arrastrando, la tarjeta baja desde arriba siguiendo al ratón
        transform: Translate {
            y: win.open ? 0 : -60 * (1 - win.peek)
            Behavior on y { enabled: !win.dragging; NumberAnimation { duration: Theme.fast; easing.type: Easing.OutCubic } }
        }
        transformOrigin: win.overLauncher ? Item.BottomRight
                         : (win.centered
                            ? (Theme.panelBottom ? Item.Bottom : Item.Top)
                            : (Theme.panelBottom ? Item.BottomRight : Item.TopRight))
        Behavior on height { enabled: win.open; NumberAnimation { duration: Theme.fast; easing.type: Easing.OutCubic } }
        Behavior on opacity { enabled: !win.dragging; NumberAnimation { duration: Theme.fast; easing.type: Easing.OutCubic } }
        Behavior on scale { enabled: !win.dragging; NumberAnimation { duration: Theme.fast; easing.type: Easing.OutCubic } }
        MouseArea { anchors.fill: parent }
        FocusScope {
            id: inner
            anchors.fill: parent
            anchors.margins: 14
            focus: true
        }
    }
}
