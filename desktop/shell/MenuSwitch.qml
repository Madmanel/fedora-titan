import QtQuick

// Fila de menú con interruptor
MenuRow {
    id: sw
    property bool checked: false
    Rectangle {
        anchors { right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
        width: 38; height: 22; radius: 11
        color: sw.checked ? Theme.accent : (Theme.dark ? "#48484a" : "#d1d1d6")
        Behavior on color { ColorAnimation { duration: Theme.fast } }
        Rectangle { y: 2; x: sw.checked ? 18 : 2; width: 18; height: 18; radius: 9; color: "#ffffff"
                    Behavior on x { NumberAnimation { duration: Theme.fast; easing.type: Easing.OutCubic } } }
    }
}
