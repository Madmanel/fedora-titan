import QtQuick
import Quickshell
import Quickshell.Wayland
import Quickshell.Widgets
import Quickshell.Services.Notifications

PanelWindow {
    id: win
    property bool covered: false   // hay un menú abierto encima
    // Las emergentes salen debajo del widget del escritorio (si está activo), alineadas a su derecha.
    // La capa se oculta cuando no hay ninguna, así que cada tanda se coloca con la altura actual del widget.
    property var below: null
    readonly property bool underWidget: below !== null && below.visible
    visible: !covered && (Notifs.popups.values.length > 0 || Movil.tarjetas.count > 0)
    color: "transparent"
    anchors { top: true; right: true }
    margins {
        top: underWidget ? below.margins.top + below.implicitHeight + 10 : 10
        right: underWidget ? below.margins.right : 10
    }
    implicitWidth: 340
    implicitHeight: Math.max(1, col.implicitHeight)
    exclusionMode: ExclusionMode.Normal
    exclusiveZone: 0
    WlrLayershell.namespace: "qt-shell-notifications"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: Movil.escribiendo ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None

    Column {
        id: col
        width: parent.width
        spacing: 8
        MovilAvisos { width: parent.width }
        Repeater {
            model: Notifs.popups
            Rectangle {
                id: card
                required property var modelData
                width: col.width
                height: body.implicitHeight + 24
                radius: 14
                color: Theme.card
                border.color: Theme.line
                NumberAnimation on opacity { from: 0; to: 1; duration: Theme.fast }
                Timer {   // las urgentes se quedan hasta que las cierres
                    running: card.modelData.urgency !== NotificationUrgency.Critical && !mouse.containsMouse
                    interval: card.modelData.expireTimeout > 0 ? Math.max(2000, card.modelData.expireTimeout) : 6000
                    onTriggered: card.modelData.expire()
                }
                MouseArea {
                    id: mouse
                    anchors.fill: parent
                    hoverEnabled: true
                    onClicked: {
                        var a = card.modelData.actions.find(x => x.identifier === "default")
                        if (a) a.invoke(); else card.modelData.dismiss()
                    }
                }
                IconImage { id: icon; x: 12; y: 12; implicitSize: 32
                            source: card.modelData.image || Quickshell.iconPath(card.modelData.appIcon, "dialog-information") }
                Column {
                    id: body
                    x: 56; y: 12
                    width: parent.width - 68
                    spacing: 3
                    Txt { width: parent.width; text: card.modelData.summary; font.weight: Font.Normal }
                    Txt { width: parent.width; text: card.modelData.body; visible: text.length > 0; color: Theme.dim; font.pixelSize: 13
                          wrapMode: Text.Wrap; maximumLineCount: 4 }
                    Row {
                        spacing: 6
                        topPadding: 5
                        visible: buttons.count > 0
                        Repeater {
                            id: buttons
                            model: card.modelData.actions.filter(a => a.identifier !== "default")
                            Rectangle {
                                required property var modelData
                                width: t.implicitWidth + 22; height: 27; radius: 9
                                color: bm.containsMouse ? Theme.selected : Theme.hover
                                Txt { id: t; anchors.centerIn: parent; text: parent.modelData.text; font.pixelSize: 12 }
                                MouseArea { id: bm; anchors.fill: parent; hoverEnabled: true; onClicked: parent.modelData.invoke() }
                            }
                        }
                    }
                }
            }
        }
    }
}
