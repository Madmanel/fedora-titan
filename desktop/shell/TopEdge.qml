import QtQuick
import Quickshell
import Quickshell.Wayland

// Borde superior de la pantalla: línea en el centro, como en Android. Arrastrarla hacia abajo
// despliega el menú siguiendo al ratón; al soltar se abre si se ha bajado lo suficiente. Un clic
// también lo abre. La ventana ocupa la franja de lado a lado, pero la máscara de entrada solo deja
// la línea: el resto de la franja no recibe clics y pasan a las ventanas de debajo.
// Va siempre en el borde (Quickshell no recoloca una capa ya mostrada si cambia su margen) y se
// oculta con la barra superior visible (ya tiene su botón) o con una ventana a pantalla completa.
PanelWindow {
    id: win
    property var target            // el Launcher (un Sheet): usa su «peek» mientras se arrastra
    property bool listo: true      // falso mientras carga el escritorio
    signal activated()             // abrir el menú (clic o arrastre suficiente)
    readonly property real distance: 200   // px de arrastre para que el menú asome del todo
    readonly property var active: ToplevelManager.activeToplevel

    anchors { top: true; left: true; right: true }
    implicitHeight: 20
    color: "transparent"
    exclusionMode: ExclusionMode.Ignore
    visible: listo && !(Theme.barVisible && !Theme.panelBottom) && !(active && active.fullscreen)
    WlrLayershell.namespace: "titan-top-edge"
    WlrLayershell.layer: WlrLayer.Top
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    mask: Region { item: handle }

    // ------------------------------------------------------------------ línea
    Item {
        id: handle
        width: 160
        height: 5
        x: Math.round((win.width - width) / 2)
        y: 0
        property real startY: 0
        property bool moved: false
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
            y: 1
            width: handle.hot ? 92 : 56
            height: 3
            radius: height / 2
            color: "#ffffff"
            opacity: handle.hot ? 0.95 : 0.6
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
                handle.startY = e.y
                handle.moved = false
                if (!win.target) return
                if (win.screen) win.target.screen = win.screen
                win.target.dragging = true
                win.target.peek = 0
            }
            onPositionChanged: e => {
                if (!pressed || !win.target) return
                var dy = e.y - handle.startY
                if (Math.abs(dy) > 4) handle.moved = true
                win.target.peek = Math.max(0, Math.min(1, dy / win.distance))
            }
            onReleased: {
                if (!win.target) return
                var p = win.target.peek
                win.target.dragging = false
                if (!handle.moved || p > 0.3) win.activated()   // clic o arrastre suficiente: abrir
                win.target.peek = 0                              // si no, vuelve a esconderse animado
            }
        }
    }
}
