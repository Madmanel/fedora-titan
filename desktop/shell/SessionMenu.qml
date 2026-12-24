import QtQuick

// Menú de sesión, junto al reloj
Sheet {
    id: root
    centered: false
    cardWidth: 290
    cardHeight: actions.implicitHeight + 28
    onOpened: actions.reset()
    SessionActions { id: actions; anchors.fill: parent; onDone: root.open = false }
}
