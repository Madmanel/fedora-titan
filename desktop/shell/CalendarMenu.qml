import QtQuick
import Quickshell
import Quickshell.Widgets

// Notificaciones y calendario, bajo el reloj
Sheet {
    id: root
    property date today: new Date()
    property int year: today.getFullYear()
    property int month: today.getMonth()
    cardWidth: 660
    cardHeight: 372
    onOpened: { today = new Date(); year = today.getFullYear(); month = today.getMonth(); Notifs.markRead() }
    function step(n) { var d = new Date(year, month + n, 1); year = d.getFullYear(); month = d.getMonth() }

    component Btn: Rectangle {
        property string label
        signal clicked()
        width: Math.max(30, l.implicitWidth + 20); height: 28; radius: 9
        color: a.containsMouse ? Theme.hover : "transparent"
        Txt { id: l; anchors.centerIn: parent; text: parent.label; font.weight: Font.Normal }
        MouseArea { id: a; anchors.fill: parent; hoverEnabled: true; onClicked: parent.clicked() }
    }

    Item {
        id: left
        width: 330; height: parent.height
        Txt { x: 4; height: 28; verticalAlignment: Text.AlignVCenter; text: "Notificaciones"; font.pixelSize: 15; font.weight: Font.Normal }
        Btn { anchors.right: parent.right; label: "Borrar"; visible: Notifs.history.count > 0; onClicked: Notifs.clear() }
        ListView {
            id: list
            anchors { top: parent.top; topMargin: 38; bottom: quiet.top; bottomMargin: 6; left: parent.left; right: parent.right }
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
                    Txt { width: parent.width; visible: text.length > 0; text: n.body; color: Theme.dim; font.pixelSize: 12; wrapMode: Text.Wrap; maximumLineCount: 3 }
                }
            }
            Txt { anchors.centerIn: parent; visible: list.count === 0; text: "No hay notificaciones"; color: Theme.dim }
        }
        MenuSwitch { id: quiet; anchors.bottom: parent.bottom; icon: "notifications-disabled-symbolic"; text: "No molestar"
                     checked: Notifs.quiet; onTriggered: Notifs.quiet = !Notifs.quiet }
    }
    Rectangle { x: 344; width: 1; height: parent.height; color: Theme.line }

    Column {
        x: 359
        width: parent.width - x
        spacing: 6
        Txt { text: Qt.locale().toString(root.today, "dddd"); color: Theme.dim; x: 8 }
        Txt { text: Qt.locale().toString(root.today, "d 'de' MMMM 'de' yyyy"); font.pixelSize: 17; font.weight: Font.Normal; x: 8; bottomPadding: 6 }
        Item {
            width: parent.width; height: 28
            Btn { label: "‹"; onClicked: root.step(-1) }
            Btn { anchors.horizontalCenter: parent.horizontalCenter
                  label: Qt.locale().toString(new Date(root.year, root.month, 1), "MMMM yyyy")
                  onClicked: { root.year = root.today.getFullYear(); root.month = root.today.getMonth() } }
            Btn { anchors.right: parent.right; label: "›"; onClicked: root.step(1) }
        }
        Grid {
            id: grid
            columns: 7
            readonly property real cell: parent.width / 7
            readonly property int offset: (new Date(root.year, root.month, 1).getDay() + 6) % 7   // lunes primero
            Repeater {
                model: ["L", "M", "X", "J", "V", "S", "D"]
                Txt { required property string modelData; width: grid.cell; height: 24; text: modelData; color: Theme.dim; font.pixelSize: 11
                      horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            }
            Repeater {
                model: 42
                Item {
                    id: cell
                    required property int index
                    readonly property date day: new Date(root.year, root.month, index - grid.offset + 1)
                    readonly property bool now: day.toDateString() === root.today.toDateString()
                    width: grid.cell; height: 32
                    Rectangle { anchors.centerIn: parent; width: 30; height: 30; radius: 15; color: Theme.accent; visible: cell.now }
                    Txt { anchors.centerIn: parent; text: cell.day.getDate()
                          opacity: cell.day.getMonth() === root.month ? 1 : 0.35
                          font.weight: cell.now ? Font.Normal : Font.Normal
                          color: cell.now ? "#ffffff" : cell.index % 7 > 4 ? Theme.dim : Theme.cardText }
                }
            }
        }
    }
}
