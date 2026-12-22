import QtQuick
import QtQuick.Controls.Basic
import Quickshell
import Quickshell.Wayland
import Quickshell.Widgets
import Quickshell.Services.UPower

Sheet {
    id: root
    signal quickRequested()
    signal powerRequested()
    property string category
    readonly property var tabs: ["Favoritos"].concat(Apps.categories)
    readonly property var results: {
        if (search.text.trim().length > 0) return Apps.find("", search.text)
        if (category === "Favoritos") return Apps.pinnedApps
        return Apps.find(category, "")
    }
    cardWidth: Math.max(700, Math.min(root.width - 80, chipsRow.implicitWidth + 36))
    cardHeight: search.text.length
                ? Math.min(640, 28 + 44 + 12 + Math.max(1, Math.ceil(results.length / 4)) * 118 + 86 + 8)
                : 640
    onOpened: { search.text = ""; category = Apps.pinnedApps.length ? "Favoritos" : Apps.categories[0]; grid.currentIndex = 0; search.forceActiveFocus() }
    onResultsChanged: { grid.currentIndex = 0; grid.positionViewAtBeginning() }

    function run(app) { if (app) { Apps.launch(app); open = false } }

    TextField {
        id: search
        width: parent.width
        height: 44
        focus: true
        leftPadding: 42
        font.family: Theme.font
        font.pixelSize: 16
        color: Theme.cardText
        placeholderText: "Buscar aplicaciones"
        placeholderTextColor: Theme.dim
        selectByMouse: true
        background: Rectangle { radius: 11; color: Theme.hover }
        onAccepted: root.run(root.results[grid.currentIndex])
        Keys.onDownPressed: event => { grid.forceActiveFocus(); event.accepted = true }
        Glyph { name: "system-search-symbolic"; tint: Theme.dim; x: 14; anchors.verticalCenter: parent.verticalCenter }
    }

    Flickable {
        id: chips
        anchors { top: search.bottom; topMargin: 12; left: parent.left; right: parent.right }
        height: visible ? 27 : 0
        visible: search.text.length === 0
        contentWidth: chipsRow.implicitWidth
        contentHeight: 27
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        interactive: contentWidth > width
        flickableDirection: Flickable.HorizontalFlick
        Row {
            id: chipsRow
            spacing: 6
            Repeater {
                model: root.tabs
                Rectangle {
                    required property string modelData
                    readonly property bool on: root.category === modelData
                    width: chip.implicitWidth + 22
                    height: 27
                    radius: 13.5
                    color: on ? Theme.accent : (chipMouse.containsMouse ? Theme.hover : "transparent")
                    Behavior on color { ColorAnimation { duration: 120 } }
                    Txt { id: chip; anchors.centerIn: parent; text: parent.modelData; font.pixelSize: 12; font.weight: Font.Normal
                          color: parent.on ? "#ffffff" : Theme.dim }
                    MouseArea { id: chipMouse; anchors.fill: parent; hoverEnabled: true
                                onClicked: { root.category = parent.modelData; search.forceActiveFocus() } }
                }
            }
        }
    }

    GridView {
        id: grid
        anchors { top: chips.bottom; topMargin: 10; bottom: openBox.top; bottomMargin: 8; left: parent.left; right: parent.right }
        clip: true
        model: root.results
        cellWidth: Math.floor(grid.width / 4)
        cellHeight: 118
        boundsBehavior: Flickable.StopAtBounds
        highlightMoveDuration: 80
        focus: true
        Keys.onReturnPressed: root.run(root.results[grid.currentIndex])
        Keys.onEnterPressed: root.run(root.results[grid.currentIndex])
        Keys.onEscapePressed: root.open = false
        Keys.onPressed: e => {
            if (e.text.length && !(e.key === Qt.Key_Up || e.key === Qt.Key_Down
                                   || e.key === Qt.Key_Left || e.key === Qt.Key_Right
                                   || e.key === Qt.Key_Return || e.key === Qt.Key_Enter)) {
                search.forceActiveFocus()
                search.text += e.text
                e.accepted = true
            }
        }
        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }

        delegate: Item {
            id: tile
            required property var modelData
            required property int index
            width: grid.cellWidth
            height: grid.cellHeight

            Rectangle {
                anchors.fill: parent
                anchors.margins: 4
                radius: 12
                color: tileMouse.containsMouse || grid.currentIndex === tile.index ? Theme.hover : "transparent"
                border.width: grid.currentIndex === tile.index ? 1 : 0
                border.color: Theme.accent
                Behavior on color { ColorAnimation { duration: 110 } }
            }
            MouseArea {
                id: tileMouse
                anchors.fill: parent
                hoverEnabled: true
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                onClicked: e => {
                    grid.currentIndex = tile.index
                    if (e.button === Qt.RightButton) {
                        var p = tileMouse.mapToItem(ctxHost, e.x, e.y)
                        ctxMenu.targetApp = tile.modelData
                        ctxMenu.x = Math.max(0, Math.min(p.x, ctxHost.width - ctxMenu.width))
                        ctxMenu.y = Math.max(0, Math.min(p.y, ctxHost.height - ctxMenu.height))
                        ctxMenu.open()
                    } else root.run(tile.modelData)
                }
            }
            IconImage {
                anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 12 }
                implicitSize: 64
                asynchronous: true
                source: Quickshell.iconPath(tile.modelData.icon, "application-x-executable")
            }
            Txt {
                anchors { top: parent.top; topMargin: 82; left: parent.left; leftMargin: 8; right: parent.right; rightMargin: 8 }
                text: tile.modelData.name
                font.pixelSize: 13
                font.weight: Font.Normal
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                maximumLineCount: 2
                elide: Text.ElideRight
            }
        }
        Txt {
            anchors.centerIn: parent
            visible: grid.count === 0
            color: Theme.dim
            text: search.text.length ? "Sin resultados"
                : root.category === "Favoritos" ? "No tienes favoritos. Usa el botón derecho sobre una aplicación para añadirla."
                : "No hay aplicaciones"
        }
    }

    component StatusBtn: Rectangle {
        property alias mouse: area
        signal clicked(var event)
        width: 28; height: 28; radius: 8
        color: area.containsMouse ? Theme.hover : "transparent"
        Behavior on color { ColorAnimation { duration: 120 } }
        MouseArea {
            id: area
            anchors.fill: parent
            hoverEnabled: true
            acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
            onClicked: e => parent.clicked(e)
        }
    }

    Rectangle {
        id: openBox
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: 78
        radius: 12
        color: Theme.dark ? "#202027" : "#f3f6fb"
        border.width: 1
        border.color: Theme.line

        Item {
            id: openHeader
            anchors { top: parent.top; topMargin: 4; left: parent.left; leftMargin: 12; right: parent.right; rightMargin: 8 }
            height: 28

            Row {
                anchors.verticalCenter: parent.verticalCenter
                spacing: 6
                Txt {
                    id: openTitle
                    text: "Aplicaciones abiertas"
                    font.pixelSize: 11
                    color: Theme.dim
                }
                Txt {
                    text: ToplevelManager.toplevels.values.length + (ToplevelManager.toplevels.values.length === 1 ? " ventana" : " ventanas")
                    font.pixelSize: 10
                    color: Theme.dim
                }
            }

            Row {
                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                spacing: 2
                StatusBtn {
                    width: 28; height: 28
                    onClicked: root.quickRequested()
                    Glyph { anchors.centerIn: parent; name: Net.icon; implicitSize: 17 }
                }
                StatusBtn {
                    width: 28; height: 28
                    visible: Audio.available
                    onClicked: root.quickRequested()
                    mouse.onWheel: w => Audio.set(Audio.volume + (w.angleDelta.y > 0 ? 0.05 : -0.05))
                    Glyph { anchors.centerIn: parent; name: Audio.icon; implicitSize: 17 }
                }
                StatusBtn {
                    id: batBtn
                    readonly property var bat: UPower.displayDevice
                    readonly property bool hasBat: !!bat && bat.ready && bat.isLaptopBattery
                    width: 32; height: 28
                    visible: hasBat
                    onClicked: root.quickRequested()
                    Item {
                        anchors.centerIn: parent
                        width: 25; height: 12
                        readonly property real level: batBtn.hasBat ? batBtn.bat.percentage : 0
                        Rectangle {
                            width: 22; height: 12; radius: 3.5; color: "transparent"
                            border.color: Theme.text; opacity: 0.55
                        }
                        Rectangle { x: 23; y: 4; width: 2; height: 4; radius: 1; color: Theme.text; opacity: 0.55 }
                        Rectangle {
                            x: 2; y: 2; height: 8; radius: 2
                            width: Math.max(2, 18 * parent.level)
                            color: !UPower.onBattery ? "#30a46c" : parent.level < 0.2 ? "#e5484d" : Theme.text
                        }
                    }
                }
                StatusBtn {
                    width: 30; height: 28
                    onClicked: root.powerRequested()
                    Glyph { anchors.centerIn: parent; name: "system-shutdown-symbolic"; implicitSize: 17 }
                }
            }
        }

        ListView {
            id: openList
            anchors { top: openHeader.bottom; topMargin: 0; left: parent.left; leftMargin: 10; right: parent.right; rightMargin: 10; bottom: parent.bottom; bottomMargin: 6 }
            orientation: ListView.Horizontal
            spacing: 6
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            model: ToplevelManager.toplevels
            delegate: Rectangle {
                id: winChip
                required property var modelData
                readonly property var entry: DesktopEntries.heuristicLookup(modelData.appId)
                width: Math.min(180, winLabel.implicitWidth + 50)
                height: 34
                radius: 10
                color: modelData.activated ? Theme.selected : (winMouse.containsMouse ? Theme.hover : "transparent")
                border.width: modelData.activated ? 1 : 0
                border.color: Theme.accent
                opacity: modelData.minimized ? 0.55 : 1
                Behavior on color { ColorAnimation { duration: 110 } }
                MouseArea {
                    id: winMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    acceptedButtons: Qt.LeftButton | Qt.MiddleButton
                    onClicked: e => {
                        if (e.button === Qt.MiddleButton) {
                            modelData.close()
                        } else {
                            if (modelData.activated) modelData.minimized = true
                            else { modelData.minimized = false; modelData.activate() }
                            root.open = false
                        }
                    }
                }
                IconImage {
                    id: winIcon
                    x: 8; anchors.verticalCenter: parent.verticalCenter
                    implicitSize: 22
                    source: Quickshell.iconPath(winChip.entry ? winChip.entry.icon : winChip.modelData.appId, "application-x-executable")
                }
                Txt {
                    id: winLabel
                    anchors { left: winIcon.right; leftMargin: 8; right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter }
                    text: winChip.modelData.title || (winChip.entry ? winChip.entry.name : winChip.modelData.appId)
                    font.pixelSize: 12
                    font.weight: Font.Normal
                    elide: Text.ElideRight
                }
            }
        }
        Txt {
            anchors.centerIn: openList
            visible: openList.count === 0
            text: "No hay aplicaciones abiertas"
            font.pixelSize: 11
            color: Theme.dim
        }
    }

    Item {
        id: ctxHost
        anchors.fill: parent
        Menu {
            id: ctxMenu
            property var targetApp: null
            width: 230
            MenuItem {
                text: ctxMenu.targetApp && Apps.pinned.indexOf(ctxMenu.targetApp.id) >= 0
                      ? "Quitar de favoritos" : "Añadir a favoritos"
                onTriggered: if (ctxMenu.targetApp) Apps.togglePin(ctxMenu.targetApp.id)
            }
            MenuItem {
                text: "Desinstalar"
                onTriggered: {
                    if (ctxMenu.targetApp) {
                        var appId = ctxMenu.targetApp.id
                        Quickshell.execDetached([Quickshell.env("HOME") + "/.local/share/qt-desktop/bin/titan-app-remove", appId])
                    }
                }
            }
        }
    }
}
