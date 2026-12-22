import QtQuick

// Fila de menú con icono
Rectangle {
    id: row
    property string icon
    property string text
    property string detail: ""
    property bool selected: false      // elegida con el teclado
    signal triggered()
    width: parent ? parent.width : 0
    height: 38; radius: 10
    color: area.containsMouse || selected ? Theme.hover : "transparent"
    Behavior on color { ColorAnimation { duration: 120 } }
    Glyph { x: 10; anchors.verticalCenter: parent.verticalCenter; name: row.icon; tint: Theme.cardText }
    Txt { x: 38; anchors.verticalCenter: parent.verticalCenter; text: row.text }
    Txt { anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
          width: Math.min(implicitWidth, 150); text: row.detail; color: Theme.dim; font.pixelSize: 12 }
    MouseArea { id: area; anchors.fill: parent; hoverEnabled: true; onClicked: row.triggered() }
}
