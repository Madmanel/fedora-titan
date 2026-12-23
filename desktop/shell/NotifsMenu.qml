import QtQuick
import Quickshell
import Quickshell.Widgets

// Centro de notificaciones: se abre desde la campanilla del widget de escritorio
Sheet {
    id: root
    centered: false
    cardWidth: 390
    cardHeight: 430
    onOpened: Notifs.markRead()

    component Btn: Rectangle {
        property string label
        signal clicked()
        width: Math.max(30, l.implicitWidth + 20); height: 28; radius: 9
        color: a.containsMouse ? Theme.hover : "transparent"
        Txt { id: l; anchors.centerIn: parent; text: parent.label; font.weight: Font.Normal }
        MouseArea { id: a; anchors.fill: parent; hoverEnabled: true; onClicked: parent.clicked() }
    }

    Item {
        anchors.fill: parent
        Txt { x: 2; y: 2; height: 28; verticalAlignment: Text.AlignVCenter; text: "Notificaciones"; font.pixelSize: 15; font.weight: Font.Normal }
        Btn { anchors.right: parent.right; y: 2; label: "Borrar"; visible: Notifs.history.count > 0; onClicked: Notifs.clear() }

        ListView {
            id: list
            anchors { top: parent.top; topMargin: 40; bottom: quiet.top; bottomMargin: 8; left: parent.left; right: parent.right }
            clip: true
            spacing: 6
            boundsBehavior: Flickable.StopAtBounds
            model: Notifs.history
            delegate: Rectangle {
                id: n
                required property string title
                required property string body
                required property string when
                required property string icon
                required property string app
                width: ListView.view.width
                height: texts.implicitHeight + 20
                radius: 11
                color: Theme.hover
                IconImage { x: 10; y: 10; implicitSize: 26; source: n.icon }
                Txt { id: hour; anchors { right: parent.right; rightMargin: 10 } y: 10; text: n.when; color: Theme.dim; font.pixelSize: 11 }
                Column {
                    id: texts
                    x: 46; y: 10; spacing: 2
                    width: parent.width - 56
                    Txt { width: parent.width - hour.width - 8; text: n.title; font.weight: Font.Normal }
                    Txt { width: parent.width; visible: text.length > 0; text: n.app; color: Theme.accent; font.pixelSize: 11 }
                    Txt { width: parent.width; visible: text.length > 0; text: n.body; color: Theme.dim; font.pixelSize: 12
                          wrapMode: Text.Wrap; maximumLineCount: 4 }
                }
            }
            Txt { anchors.centerIn: parent; visible: list.count === 0; text: "No hay notificaciones"; color: Theme.dim }
        }

        MenuSwitch { id: quiet; anchors.bottom: parent.bottom; anchors.left: parent.left; anchors.right: parent.right
                     icon: "notifications-disabled-symbolic"; text: "No molestar"
                     checked: Notifs.quiet; onTriggered: Notifs.quiet = !Notifs.quiet }
    }
}
