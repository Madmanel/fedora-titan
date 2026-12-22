import QtQuick

// Control deslizante: volumen y brillo
Item {
    id: root
    property real value: 0
    property string icon
    property bool interactive: true
    signal moved(real v)
    signal iconClicked()
    height: 36
    Glyph { id: glyph; name: root.icon; tint: Theme.cardText; implicitSize: 18; anchors.verticalCenter: parent.verticalCenter
            MouseArea { anchors.fill: parent; anchors.margins: -8; enabled: root.interactive; onClicked: root.iconClicked() } }
    Rectangle {
        id: track
        anchors { left: glyph.right; leftMargin: 14; right: parent.right; verticalCenter: parent.verticalCenter }
        height: 8; radius: 4; color: Theme.hover
        Rectangle { width: Math.max(8, parent.width * Math.min(1, root.value)); height: 8; radius: 4; color: Theme.accent }
        MouseArea {
            anchors.fill: parent; anchors.topMargin: -12; anchors.bottomMargin: -12
            enabled: root.interactive
            function go(m) { root.moved(Math.max(0, Math.min(1, m.x / width))) }
            onPressed: m => go(m)
            onPositionChanged: m => go(m)
        }
    }
}
