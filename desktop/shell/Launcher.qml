import QtQuick
import QtQuick.Controls.Basic
import Quickshell
import Quickshell.Wayland
import Quickshell.Widgets
import Quickshell.Services.UPower

// Menú de aplicaciones: sale de la esquina superior izquierda (tecla Super, esquina activa o
// botón de la barra). Buscador arriba, categorías a la izquierda, aplicaciones en cuadrícula y,
// abajo, el usuario, las ventanas abiertas y los accesos de red, sonido, ajustes y apagado.
Sheet {
    id: root
    signal quickRequested()
    signal powerRequested()
    fromCorner: true
    cardWidth: launcherW
    cardHeight: launcherH

    property string category: "Favoritos"
    readonly property bool searching: search.text.trim().length > 0
    readonly property var tabs: ["Favoritos", "Todas"].concat(Apps.categories)
    readonly property var results: {
        if (searching) return Apps.find("", search.text)
        if (category === "Favoritos") return Apps.pinnedApps
        if (category === "Todas") return Apps.all
        return Apps.find(category, "")
    }
    readonly property string userName: {
        var u = Quickshell.env("USER") || ""
        return u.length ? u.charAt(0).toUpperCase() + u.slice(1) : "Usuario"
    }

    onOpened: {
        search.text = ""
        category = Apps.pinnedApps.length ? "Favoritos" : "Todas"
        grid.currentIndex = 0
        search.forceActiveFocus()
    }
    onResultsChanged: { grid.currentIndex = 0; grid.positionViewAtBeginning() }

    function run(app) { if (app) { Apps.launch(app); open = false } }
    function catIcon(name) {
        switch (name) {
        case "Favoritos": return "starred-symbolic"
        case "Todas": return "view-app-grid-symbolic"
        case "Internet": return "web-browser-symbolic"
        case "Oficina": return "x-office-document-symbolic"
        case "Gráficos": return "applications-graphics-symbolic"
        case "Sonido y vídeo": return "applications-multimedia-symbolic"
        case "Juegos": return "applications-games-symbolic"
        case "Programación": return "applications-engineering-symbolic"
        case "Educación": return "applications-science-symbolic"
        case "Accesorios": return "applications-utilities-symbolic"
        case "Sistema": return "applications-system-symbolic"
        case "Otras": return "view-more-symbolic"
        }
        return "folder-symbolic"
    }
    function moveCategory(step) {
        var i = tabs.indexOf(category)
        category = tabs[Math.max(0, Math.min(tabs.length - 1, (i < 0 ? 0 : i) + step))]
    }

    // ------------------------------------------------------------------ buscador
    TextField {
        id: search
        anchors { top: parent.top; left: parent.left; right: parent.right }
        height: 46
        focus: true
        leftPadding: 44
        rightPadding: 14
        font.family: Theme.font
        font.pixelSize: 16
        color: Theme.cardText
        placeholderText: "Buscar aplicaciones…"
        placeholderTextColor: Theme.dim
        selectByMouse: true
        background: Rectangle {
            radius: 12
            color: Theme.hover
            border.width: search.activeFocus ? 1.5 : 0
            border.color: Qt.rgba(Theme.accent.r, Theme.accent.g, Theme.accent.b, 0.7)
        }
        onAccepted: root.run(root.results[grid.currentIndex])
        Keys.onDownPressed: event => { grid.forceActiveFocus(); event.accepted = true }
        Keys.onTabPressed: event => { root.moveCategory(1); event.accepted = true }
        Keys.onBacktabPressed: event => { root.moveCategory(-1); event.accepted = true }
        Glyph { name: "system-search-symbolic"; tint: Theme.dim; implicitSize: 18; x: 15; anchors.verticalCenter: parent.verticalCenter }
    }

    // ------------------------------------------------------------------ categorías
    ListView {
        id: cats
        anchors { top: search.bottom; topMargin: 14; left: parent.left; bottom: footer.top; bottomMargin: 12 }
        width: 196
        clip: true
        spacing: 2
        boundsBehavior: Flickable.StopAtBounds
        model: root.tabs
        delegate: Rectangle {
            id: catRow
            required property string modelData
            readonly property bool on: !root.searching && root.category === modelData
            width: cats.width
            height: 38
            radius: 10
            color: on ? Theme.selected : (catMouse.containsMouse ? Theme.hover : "transparent")
            Behavior on color { ColorAnimation { duration: 110 } }
            Glyph {
                x: 12
                anchors.verticalCenter: parent.verticalCenter
                name: root.catIcon(catRow.modelData)
                implicitSize: 17
                tint: catRow.on ? Theme.accent : Theme.dim
            }
            Txt {
                anchors { left: parent.left; leftMargin: 40; right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter }
                text: catRow.modelData
                font.pixelSize: 14
                font.weight: catRow.on ? Font.DemiBold : Font.Normal
                color: catRow.on ? Theme.cardText : Qt.rgba(Theme.cardText.r, Theme.cardText.g, Theme.cardText.b, 0.82)
            }
            MouseArea {
                id: catMouse
                anchors.fill: parent
                hoverEnabled: true
                onClicked: { search.text = ""; root.category = catRow.modelData; search.forceActiveFocus() }
            }
        }
    }
    Rectangle {
        id: sep
        anchors { top: cats.top; bottom: cats.bottom; left: cats.right; leftMargin: 12 }
        width: 1
        color: Theme.line
    }

    // ------------------------------------------------------------------ aplicaciones
    Item {
        id: pane
        anchors { top: cats.top; bottom: cats.bottom; left: sep.right; leftMargin: 14; right: parent.right }

        Row {
            id: paneHead
            spacing: 8
            height: 26
            Txt {
                anchors.verticalCenter: parent.verticalCenter
                text: root.searching ? "Resultados" : root.category
                font.pixelSize: 16
                font.weight: Font.DemiBold
            }
            Txt {
                anchors.verticalCenter: parent.verticalCenter
                text: root.results.length === 1 ? "1 aplicación" : root.results.length + " aplicaciones"
                font.pixelSize: 12
                color: Theme.dim
                visible: root.results.length > 0
            }
        }

        GridView {
            id: grid
            anchors { top: paneHead.bottom; topMargin: 8; left: parent.left; right: parent.right; bottom: parent.bottom }
            clip: true
            model: root.results
            cellWidth: Math.floor(grid.width / 5)
            cellHeight: 118
            boundsBehavior: Flickable.StopAtBounds
            highlightMoveDuration: 80
            focus: true
            Keys.onReturnPressed: root.run(root.results[grid.currentIndex])
            Keys.onEnterPressed: root.run(root.results[grid.currentIndex])
            Keys.onEscapePressed: root.open = false
            Keys.onTabPressed: event => { root.moveCategory(1); event.accepted = true }
            Keys.onBacktabPressed: event => { root.moveCategory(-1); event.accepted = true }
            Keys.onUpPressed: event => {
                if (grid.currentIndex < 5) search.forceActiveFocus()
                else grid.moveCurrentIndexUp()
                event.accepted = true
            }
            Keys.onPressed: e => {
                if (e.text.length && !(e.key === Qt.Key_Up || e.key === Qt.Key_Down
                                       || e.key === Qt.Key_Left || e.key === Qt.Key_Right
                                       || e.key === Qt.Key_Return || e.key === Qt.Key_Enter
                                       || e.key === Qt.Key_Tab || e.key === Qt.Key_Backtab)) {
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
                readonly property bool current: grid.activeFocus && grid.currentIndex === tile.index

                Rectangle {
                    anchors.fill: parent
                    anchors.margins: 4
                    radius: 14
                    color: tileMouse.containsMouse || tile.current ? Theme.hover : "transparent"
                    border.width: tile.current ? 1.5 : 0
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
                    id: tileIcon
                    anchors { horizontalCenter: parent.horizontalCenter; top: parent.top; topMargin: 14 }
                    implicitSize: 56
                    asynchronous: true
                    source: Quickshell.iconPath(tile.modelData.icon, "application-x-executable")
                    scale: tileMouse.pressed ? 0.92 : (tileMouse.containsMouse ? 1.06 : 1)
                    Behavior on scale { NumberAnimation { duration: 120; easing.type: Easing.OutCubic } }
                }
                Txt {
                    anchors { top: tileIcon.bottom; topMargin: 8; left: parent.left; leftMargin: 8; right: parent.right; rightMargin: 8 }
                    text: tile.modelData.name
                    font.pixelSize: 13
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    maximumLineCount: 2
                    elide: Text.ElideRight
                }
                // Punto de favorito
                Rectangle {
                    visible: root.category !== "Favoritos" && Apps.isPinned(tile.modelData.id)
                    width: 6; height: 6; radius: 3
                    color: Theme.accent
                    anchors { top: parent.top; topMargin: 12; right: parent.right; rightMargin: 14 }
                }
            }
            Column {
                anchors.centerIn: parent
                visible: grid.count === 0
                spacing: 10
                width: Math.min(parent.width - 40, 360)
                Glyph {
                    anchors.horizontalCenter: parent.horizontalCenter
                    name: root.searching ? "system-search-symbolic" : (root.category === "Favoritos" ? "starred-symbolic" : "view-app-grid-symbolic")
                    implicitSize: 34
                    tint: Theme.dim
                    opacity: 0.6
                }
                Txt {
                    width: parent.width
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                    color: Theme.dim
                    text: root.searching ? "No hay aplicaciones que coincidan con «" + search.text.trim() + "»"
                        : root.category === "Favoritos" ? "Aún no tienes favoritos.\nHaz clic derecho en una aplicación y elige «Añadir a favoritos»."
                        : "No hay aplicaciones"
                }
            }
        }
    }

    // ------------------------------------------------------------------ pie
    component RoundBtn: Rectangle {
        id: rb
        property alias mouse: area
        property string tip
        signal clicked(var event)
        width: 36; height: 36; radius: 18
        color: area.containsMouse ? Theme.hover : "transparent"
        Behavior on color { ColorAnimation { duration: 120 } }
        MouseArea {
            id: area
            anchors.fill: parent
            hoverEnabled: true
            acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
            onClicked: e => rb.clicked(e)
        }
        ToolTip.visible: tip.length > 0 && area.containsMouse
        ToolTip.delay: 600
        ToolTip.text: tip
    }

    Rectangle {
        id: footer
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: 54
        radius: 14
        color: Theme.dark ? Qt.rgba(1, 1, 1, 0.045) : Qt.rgba(0, 0, 0, 0.035)

        // Usuario
        Row {
            id: who
            anchors { left: parent.left; leftMargin: 10; verticalCenter: parent.verticalCenter }
            spacing: 10
            Rectangle {
                width: 34; height: 34; radius: 17
                color: Theme.accent
                anchors.verticalCenter: parent.verticalCenter
                Txt {
                    anchors.centerIn: parent
                    text: root.userName.charAt(0)
                    color: "#ffffff"
                    font.pixelSize: 15
                    font.weight: Font.DemiBold
                }
            }
            Txt {
                anchors.verticalCenter: parent.verticalCenter
                text: root.userName
                font.pixelSize: 14
                font.weight: Font.DemiBold
            }
        }

        // Ventanas abiertas (con la barra oculta es la forma de cambiar de ventana)
        ListView {
            id: openList
            anchors { left: who.right; leftMargin: 18; right: actions.left; rightMargin: 12; top: parent.top; bottom: parent.bottom; topMargin: 9; bottomMargin: 9 }
            orientation: ListView.Horizontal
            spacing: 6
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            model: ToplevelManager.toplevels
            delegate: Rectangle {
                id: winChip
                required property var modelData
                readonly property var entry: DesktopEntries.heuristicLookup(modelData.appId)
                width: Math.min(190, winLabel.implicitWidth + 48)
                height: openList.height
                radius: 10
                color: modelData.activated ? Theme.selected : (winMouse.containsMouse ? Theme.hover : "transparent")
                border.width: 1
                border.color: modelData.activated ? Qt.rgba(Theme.accent.r, Theme.accent.g, Theme.accent.b, 0.6) : Theme.line
                opacity: modelData.minimized ? 0.55 : 1
                Behavior on color { ColorAnimation { duration: 110 } }
                MouseArea {
                    id: winMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    acceptedButtons: Qt.LeftButton | Qt.MiddleButton
                    onClicked: e => {
                        if (e.button === Qt.MiddleButton) {
                            winChip.modelData.close()
                        } else {
                            if (winChip.modelData.activated) winChip.modelData.minimized = true
                            else { winChip.modelData.minimized = false; winChip.modelData.activate() }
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
                    anchors { left: winIcon.right; leftMargin: 8; right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                    text: winChip.modelData.title || (winChip.entry ? winChip.entry.name : winChip.modelData.appId)
                    font.pixelSize: 12
                    elide: Text.ElideRight
                }
            }
        }
        Txt {
            anchors { left: openList.left; verticalCenter: parent.verticalCenter }
            visible: openList.count === 0
            text: "Ninguna ventana abierta"
            font.pixelSize: 12
            color: Theme.dim
        }

        // Accesos
        Row {
            id: actions
            anchors { right: parent.right; rightMargin: 8; verticalCenter: parent.verticalCenter }
            spacing: 2
            RoundBtn {
                tip: "Red"
                onClicked: root.quickRequested()
                Glyph { anchors.centerIn: parent; name: Net.icon; implicitSize: 18 }
            }
            RoundBtn {
                tip: "Volumen (rueda para cambiarlo)"
                visible: Audio.available
                onClicked: root.quickRequested()
                mouse.onWheel: w => Audio.set(Audio.volume + (w.angleDelta.y > 0 ? 0.05 : -0.05))
                Glyph { anchors.centerIn: parent; name: Audio.icon; implicitSize: 18 }
            }
            RoundBtn {
                id: batBtn
                readonly property var bat: UPower.displayDevice
                readonly property bool hasBat: !!bat && bat.ready && bat.isLaptopBattery
                tip: hasBat ? "Batería " + Math.round(bat.percentage * 100) + " %" : ""
                width: 40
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
            RoundBtn {
                tip: "Centro de control"
                onClicked: { Quickshell.execDetached(["titan-control"]); root.open = false }
                Glyph { anchors.centerIn: parent; name: "emblem-system-symbolic"; implicitSize: 18 }
            }
            RoundBtn {
                tip: "Apagar, reiniciar, bloquear…"
                onClicked: root.powerRequested()
                Glyph { anchors.centerIn: parent; name: "system-shutdown-symbolic"; implicitSize: 18 }
            }
        }
    }

    // ------------------------------------------------------------------ menú contextual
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
