import QtQuick
import QtQuick.Controls.Basic
import Quickshell
import Quickshell.Wayland
import Quickshell.Widgets
import Quickshell.Services.UPower

// Menú de aplicaciones, centrado arriba. Se abre con la tecla Super, la esquina activa, el botón de
// la barra o arrastrando hacia abajo la línea de la parte superior de la pantalla (TopEdge).
// Buscador, categorías en una fila, aplicaciones en cuadrícula y, abajo, el usuario, las ventanas
// abiertas y los accesos de red, sonido, ajustes y apagado.
Sheet {
    id: root
    signal quickRequested()
    signal powerRequested()
    // Algo de transparencia: deja intuir el escritorio sin perder legibilidad
    cardAlpha: 1 - Theme.launcherTransparency / 100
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

    onOpenChanged: if (!open) { winMenu.close(); closeMenu.close(); tipBox.close() }
    // Como pulsar la X de cada ventana. Si alguna sigue abierta (pregunta si se guarda), se enseña:
    // el menú la taparía
    function closeWindows(wins) {
        closing.wins = wins.slice()
        closing.restart()
        closing.wins.forEach(w => Apps.closeWindow(w))
    }
    Timer {
        id: closing
        property var wins: []
        interval: 1200
        onTriggered: {
            var left = wins.filter(w => w && Apps.windows.indexOf(w) >= 0)
            wins = []
            if (left.length === 0 || !root.open) return
            Apps.show(left[0])
            root.open = false
        }
    }
    // Esc cierra primero el menú pequeño que haya abierto. Si cada uno pusiera su propio atajo de Esc,
    // chocaría con el de Sheet y no haría nada
    function goBack() {
        var menu = [closeMenu, winMenu, ctxMenu].find(m => m.visible)
        if (menu) menu.close()
        else open = false
    }
    onQuickRequested: winMenu.close()
    onPowerRequested: winMenu.close()
    function showTip(item, text, on) {
        if (on) { tipBox.parent = item; tipBox.text = text; tipBox.open() }
        else if (tipBox.parent === item) tipBox.close()
    }
    onOpened: {
        search.text = ""
        category = Apps.pinnedApps.length ? "Favoritos" : "Todas"
        grid.currentIndex = 0
        cats.positionViewAtBeginning()
        search.forceActiveFocus()
    }
    onResultsChanged: { grid.currentIndex = 0; grid.positionViewAtBeginning() }

    function run(app) { if (app) { Apps.launch(app); open = false } }
    function catIcon(name) {
        switch (name) {
        case "Favoritos": return "starred-symbolic"
        case "Todas": return "view-app-grid-symbolic"
        case "Internet": return "web-browser-symbolic"
        case "Oficina": return "x-office-document-symbolic"  // traducir al mostrar
        case "Gráficos": return "applications-graphics-symbolic"  // traducir al mostrar
        case "Sonido y vídeo": return "applications-multimedia-symbolic"  // traducir al mostrar
        case "Juegos": return "applications-games-symbolic"  // traducir al mostrar
        case "Programación": return "applications-engineering-symbolic"  // traducir al mostrar
        case "Educación": return "applications-science-symbolic"  // traducir al mostrar
        case "Accesorios": return "applications-utilities-symbolic"  // traducir al mostrar
        case "Sistema": return "applications-system-symbolic"  // traducir al mostrar
        case "Otras": return "view-more-symbolic"  // traducir al mostrar
        }
        return "folder-symbolic"
    }
    function moveCategory(step) {
        var i = tabs.indexOf(category)
        i = Math.max(0, Math.min(tabs.length - 1, (i < 0 ? 0 : i) + step))
        search.text = ""
        category = tabs[i]
        cats.positionViewAtIndex(i, ListView.Contain)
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

    // ------------------------------------------------------------------ categorías (fila)
    component ArrowBtn: Rectangle {
        property alias icon: g.name
        signal clicked()
        width: 30; height: 30; radius: 15
        color: am.containsMouse ? Theme.hover : Theme.card
        border.width: 1
        border.color: Theme.line
        Glyph { id: g; anchors.centerIn: parent; implicitSize: 14; tint: Theme.dim }
        MouseArea { id: am; anchors.fill: parent; hoverEnabled: true; onClicked: parent.clicked() }
    }
    Item {
        id: catsBox
        anchors { top: search.bottom; topMargin: 14; left: parent.left; right: parent.right }
        height: 36
        ListView {
            id: cats
            anchors.fill: parent
            orientation: ListView.Horizontal
            spacing: 6
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            model: root.tabs
            highlightFollowsCurrentItem: false
            // la rueda del ratón mueve la fila de lado
            WheelHandler {
                onWheel: e => {
                    var d = (e.angleDelta.y !== 0 ? e.angleDelta.y : e.angleDelta.x)
                    cats.contentX = Math.max(0, Math.min(cats.contentWidth - cats.width, cats.contentX - d))
                }
            }
            delegate: Rectangle {
                id: chip
                required property string modelData
                readonly property bool on: !root.searching && root.category === modelData
                width: chipRow.implicitWidth + 28
                height: cats.height
                radius: height / 2
                color: on ? Theme.accent : (chipMouse.containsMouse ? Theme.hover : "transparent")
                border.width: on ? 0 : 1
                border.color: Theme.line
                Behavior on color { ColorAnimation { duration: 110 } }
                Row {
                    id: chipRow
                    anchors.centerIn: parent
                    spacing: 7
                    Glyph {
                        anchors.verticalCenter: parent.verticalCenter
                        name: root.catIcon(chip.modelData)
                        implicitSize: 15
                        tint: chip.on ? "#ffffff" : Theme.dim
                    }
                    Txt {
                        anchors.verticalCenter: parent.verticalCenter
                        text: Idioma.t(chip.modelData)
                        font.pixelSize: 13
                        font.weight: chip.on ? Font.DemiBold : Font.Normal
                        color: chip.on ? "#ffffff" : Theme.cardText
                    }
                }
                MouseArea {
                    id: chipMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    onClicked: { search.text = ""; root.category = chip.modelData; search.forceActiveFocus() }
                }
            }
        }
        // Difuminado y flechas cuando la fila no cabe
        Rectangle {
            visible: !cats.atXBeginning
            anchors { left: parent.left; top: parent.top; bottom: parent.bottom }
            width: 56
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.45; color: root.cardBg }
                GradientStop { position: 1.0; color: "transparent" }
            }
            ArrowBtn {
                anchors { left: parent.left; verticalCenter: parent.verticalCenter }
                icon: "go-previous-symbolic"
                onClicked: cats.contentX = Math.max(0, cats.contentX - cats.width * 0.6)
            }
        }
        Rectangle {
            visible: !cats.atXEnd && cats.contentWidth > cats.width
            anchors { right: parent.right; top: parent.top; bottom: parent.bottom }
            width: 56
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0.0; color: "transparent" }
                GradientStop { position: 0.55; color: root.cardBg }
            }
            ArrowBtn {
                anchors { right: parent.right; verticalCenter: parent.verticalCenter }
                icon: "go-next-symbolic"
                onClicked: cats.contentX = Math.min(cats.contentWidth - cats.width, cats.contentX + cats.width * 0.6)
            }
        }
    }

    // ------------------------------------------------------------------ aplicaciones
    Item {
        id: pane
        anchors { top: catsBox.bottom; topMargin: 16; bottom: footer.top; bottomMargin: 12; left: parent.left; leftMargin: 4; right: parent.right; rightMargin: 4 }

        Row {
            id: paneHead
            spacing: 8
            height: 26
            Txt {
                anchors.verticalCenter: parent.verticalCenter
                text: root.searching ? "Resultados" : Idioma.t(root.category)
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
            cellWidth: Math.floor(grid.width / 6)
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
                if (grid.currentIndex < 6) search.forceActiveFocus()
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
        readonly property bool tipOn: tip.length > 0 && area.containsMouse
        onTipOnChanged: root.showTip(rb, tip, tipOn)
    }

    // Botón de una o varias ventanas: marcado si alguna es la activa, apagado si todas están minimizadas
    component WinBtn: Rectangle {
        id: wb
        property var windows: []
        property string tip
        readonly property bool active: windows.some(w => Apps.isActive(w))
        signal clicked(var event)
        radius: 10
        color: active ? Theme.selected : (wbMouse.containsMouse ? Theme.hover : "transparent")
        border.width: 1
        border.color: active ? Qt.rgba(Theme.accent.r, Theme.accent.g, Theme.accent.b, 0.6) : Theme.line
        opacity: windows.length > 0 && windows.every(w => w.minimized) ? 0.55 : 1
        Behavior on color { ColorAnimation { duration: 110 } }
        MouseArea {
            id: wbMouse
            anchors.fill: parent
            hoverEnabled: true
            acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
            onClicked: e => wb.clicked(e)
        }
        readonly property bool tipOn: tip.length > 0 && wbMouse.containsMouse
        onTipOnChanged: root.showTip(wb, tip, tipOn)
    }

    Rectangle {
        id: footer
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: 54
        radius: 14
        color: Theme.dark ? Qt.rgba(1, 1, 1, 0.045) : Qt.rgba(0, 0, 0, 0.035)
        MouseArea { anchors.fill: parent; onClicked: winMenu.close() }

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

        // Ventanas abiertas (con la barra oculta es la forma de cambiar de ventana). Siempre se llega a todas:
        // si no caben, se estrechan; si aun así no caben, van juntas las de la misma aplicación (al pulsar
        // sale la lista); después quedan solo los iconos, y los que sobran van a la lista del botón «+N».
        ListView {
            id: openList
            readonly property int minNamed: 96   // más estrecho no se lee el título
            readonly property int minIcon: 34
            readonly property var windows: Apps.windows
            // Una ventana por aplicación, la primera que se abrió
            readonly property var leaders: {
                var seen = {}
                return windows.filter(w => { var k = Apps.appKey(w); return seen[k] ? false : (seen[k] = true) })
            }
            readonly property bool grouped: !fitNamed(windows.length)
            readonly property var entries: grouped ? leaders : windows
            readonly property bool compact: !fitNamed(entries.length)   // solo iconos
            // Ancho máximo con título: recorta solo las más largas, lo justo para que quepan todas
            readonly property real namedWidth: {
                if (compact) return 0
                var left = entries.length, free = width - spacing * (left - 1)
                var sizes = entries.map(w => naturalWidth(w)).sort((a, b) => a - b)
                for (var i = 0; i < sizes.length; i++, left--) {
                    if (sizes[i] * left > free) return Math.floor(free / left)
                    free -= sizes[i]
                }
                return 190
            }
            readonly property int iconSlots: Math.max(1, Math.floor((width + spacing) / (minIcon + spacing)))
            readonly property bool overflow: compact && entries.length > iconSlots
            readonly property var shown: overflow ? entries.slice(0, iconSlots - 1) : entries
            readonly property var rest: {
                if (!overflow) return []
                var keys = shown.map(w => Apps.appKey(w))
                return windows.filter(w => keys.indexOf(Apps.appKey(w)) < 0)
            }
            readonly property real iconWidth: {
                var n = shown.length + (overflow ? 1 : 0)
                return Math.max(minIcon, Math.min(44, Math.floor((width + spacing) / Math.max(1, n)) - spacing))
            }
            // Algo por encima de lo que ocupa de verdad: solo sirve para saber si caben
            function naturalWidth(win) { return Math.min(190, Math.ceil(labelMetrics.advanceWidth(labelOf(win))) + 48) }
            function labelOf(win) { return grouped && sameApp(win).length > 1 ? Apps.nameOf(win) : Apps.titleOf(win) }
            function fitNamed(n) { return n * (minNamed + spacing) - spacing <= width }
            function sameApp(win) { var k = Apps.appKey(win); return windows.filter(w => Apps.appKey(w) === k) }

            anchors { left: who.right; leftMargin: 18; right: actions.left; rightMargin: 12; top: parent.top; bottom: parent.bottom; topMargin: 9; bottomMargin: 9 }
            orientation: ListView.Horizontal
            spacing: 6
            clip: true
            interactive: false   // cabe siempre
            model: ScriptModel { values: openList.shown }
            FontMetrics { id: labelMetrics; font.family: Theme.font; font.pixelSize: 12 }
            delegate: WinBtn {
                id: winChip
                required property var modelData
                windows: openList.grouped ? openList.sameApp(modelData) : [modelData]
                width: openList.compact ? openList.iconWidth : Math.min(openList.namedWidth, fullLabel.implicitWidth + 48)
                height: openList.height
                tip: windows.length === 1 && (openList.compact || winLabel.truncated) ? Apps.titleOf(modelData)
                   : openList.compact ? Apps.nameOf(modelData) : ""
                onClicked: e => {
                    if (windows.length > 1) winMenu.toggle(winChip, Apps.appKey(modelData), e.button === Qt.RightButton)
                    else if (e.button === Qt.RightButton) closeMenu.show(modelData, winChip, e.x, -14)
                    else if (e.button === Qt.MiddleButton) root.closeWindows([modelData])
                    else { Apps.toggle(modelData); root.open = false }
                }
                IconImage {
                    id: winIcon
                    x: openList.compact ? Math.round((parent.width - width) / 2) : 8
                    anchors.verticalCenter: parent.verticalCenter
                    implicitSize: 22
                    source: Apps.iconOf(winChip.modelData)
                }
                Txt {
                    id: winLabel
                    visible: !openList.compact
                    anchors { left: winIcon.right; leftMargin: 8; right: parent.right; rightMargin: 10; verticalCenter: parent.verticalCenter }
                    text: openList.labelOf(winChip.modelData)
                    font.pixelSize: 12
                }
                Txt { id: fullLabel; visible: false; elide: Text.ElideNone; text: winLabel.text; font.pixelSize: 12 }   // da el ancho sin recortar
                Row {   // un punto por ventana, hasta tres
                    visible: winChip.windows.length > 1
                    anchors { horizontalCenter: parent.horizontalCenter; bottom: parent.bottom; bottomMargin: 2 }
                    spacing: 2
                    Repeater {
                        model: Math.min(3, winChip.windows.length)
                        Rectangle { width: 4; height: 4; radius: 2; color: Theme.accent }
                    }
                }
            }
        }
        WinBtn {
            id: moreBtn
            visible: openList.overflow
            windows: openList.rest
            x: openList.x + openList.shown.length * (width + openList.spacing)
            y: openList.y
            width: openList.iconWidth
            height: openList.height
            onClicked: winMenu.toggle(moreBtn, "", false)
            Txt { anchors.centerIn: parent; text: "+" + openList.rest.length; font.pixelSize: 12; font.weight: Font.DemiBold }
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
                onClicked: { Quickshell.execDetached(["oliba-control"]); root.open = false }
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
        // Nombre al pasar el ratón por los botones del pie
        ToolTip {
            id: tipBox
            closePolicy: Popup.NoAutoClose
            delay: 600
            padding: 6
            leftPadding: 10
            rightPadding: 10
            background: Rectangle { color: Theme.card; radius: 8; border.color: Theme.line; border.width: 1 }
            contentItem: Txt { text: tipBox.text; font.pixelSize: 12 }
        }
        // Lista de ventanas de una aplicación, o de las que no caben en el pie
        Popup {
            id: winMenu
            property string appKey   // vacío: las que no caben
            readonly property var windows: !visible ? [] : appKey ? openList.windows.filter(w => Apps.appKey(w) === appKey) : openList.rest
            property bool offerCloseAll: false   // con el botón derecho
            function toggle(button, key, closeAll) {
                if (visible && appKey === key && offerCloseAll === closeAll) { close(); return }
                offerCloseAll = closeAll
                tipBox.close()
                var p = button.mapToItem(footer, button.width / 2, 0)
                appKey = key
                x = Math.round(Math.max(0, Math.min(p.x - width / 2, footer.width - width)))
                open()
            }
            onWindowsChanged: if (opened && windows.length === 0) close()
            parent: footer   // los clics en el pie no la cierran solos: el mismo botón la abre y la cierra
            y: -height - 5
            width: 300
            padding: 6
            modal: false
            closePolicy: Popup.CloseOnPressOutsideParent
            background: Rectangle {
                color: Theme.card
                radius: 14
                border.color: Theme.line
                border.width: 1
            }
            contentItem: Column {
                spacing: 2
                ListView {
                    id: winRows
                    width: parent.width
                    height: Math.min(contentHeight, 8.5 * 38)   // media fila: se nota que hay más
                    clip: true
                    spacing: 2
                    boundsBehavior: Flickable.StopAtBounds
                    model: ScriptModel { values: winMenu.windows }
                    ScrollBar.vertical: ScrollBar { policy: winRows.contentHeight > winRows.height ? ScrollBar.AlwaysOn : ScrollBar.AsNeeded }
                    delegate: WinBtn {
                        id: winRow
                        required property var modelData
                        windows: [modelData]
                        width: winRows.width
                        height: 36
                        border.width: 0
                        tip: rowLabel.truncated ? Apps.titleOf(modelData) : ""
                        onClicked: e => {
                            if (e.button === Qt.RightButton) { closeMenu.show(modelData, winRow, e.x, e.y); return }
                            if (e.button === Qt.MiddleButton) { root.closeWindows([modelData]); return }
                            winMenu.close()
                            Apps.toggle(modelData)
                            root.open = false
                        }
                        IconImage {
                            id: rowIcon
                            x: 8; anchors.verticalCenter: parent.verticalCenter
                            implicitSize: 22
                            source: Apps.iconOf(winRow.modelData)
                        }
                        Txt {
                            id: rowLabel
                            anchors { left: rowIcon.right; leftMargin: 10; right: rowClose.left; rightMargin: 4; verticalCenter: parent.verticalCenter }
                            text: Apps.titleOf(winRow.modelData)
                        }
                        Rectangle {
                            id: rowClose
                            anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
                            width: 24; height: 24; radius: 12
                            color: rowCloseMouse.containsMouse ? Theme.hover : "transparent"
                            Glyph { anchors.centerIn: parent; name: "window-close-symbolic"; implicitSize: 14; tint: Theme.dim }
                            MouseArea {
                                id: rowCloseMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                onClicked: root.closeWindows([winRow.modelData])
                            }
                        }
                    }
                }
                Rectangle { visible: winMenu.offerCloseAll; width: parent.width; height: 1; color: Theme.line }
                MenuRow {
                    visible: winMenu.offerCloseAll
                    icon: "window-close-symbolic"
                    text: "Cerrar todas"
                    onTriggered: { var all = winMenu.windows; winMenu.close(); root.closeWindows(all) }
                }
            }
        }
        // Botón derecho sobre una ventana
        Popup {
            id: closeMenu
            property var win: null
            property real bottomY: 0
            function show(w, item, px, py) {   // sale justo encima de ese punto
                var p = item.mapToItem(ctxHost, px, py)
                win = w
                tipBox.close()
                x = Math.max(0, Math.min(p.x, ctxHost.width - width))
                bottomY = p.y
                open()
            }
            y: Math.max(0, bottomY - height)
            width: 160
            padding: 6
            modal: false
            closePolicy: Popup.CloseOnPressOutside
            background: Rectangle {
                color: Theme.card
                radius: 14
                border.color: Theme.line
                border.width: 1
            }
            contentItem: Column {
                MenuRow {
                    icon: "window-close-symbolic"
                    text: "Cerrar"
                    onTriggered: { var w = closeMenu.win; closeMenu.close(); if (w) root.closeWindows([w]) }
                }
            }
        }
        // Con el estilo del escritorio (como el menú de sesión o los ajustes rápidos)
        Popup {
            id: ctxMenu
            property var targetApp: null
            readonly property bool pinned: targetApp !== null && Apps.pinned.indexOf(targetApp.id) >= 0
            width: 230
            padding: 6
            modal: false
            closePolicy: Popup.CloseOnPressOutside
            background: Rectangle {
                color: Theme.card
                radius: 14
                border.color: Theme.line
                border.width: 1
            }
            enter: Transition {
                NumberAnimation { property: "opacity"; from: 0; to: 1; duration: 110 }
                NumberAnimation { property: "scale"; from: 0.96; to: 1; duration: 130; easing.type: Easing.OutCubic }
            }
            exit: Transition { NumberAnimation { property: "opacity"; to: 0; duration: 90 } }
            contentItem: Column {
                spacing: 2
                MenuRow {
                    icon: ctxMenu.pinned ? "non-starred-symbolic" : "starred-symbolic"
                    text: ctxMenu.pinned ? "Quitar de favoritos" : "Añadir a favoritos"
                    onTriggered: {
                        if (ctxMenu.targetApp) Apps.togglePin(ctxMenu.targetApp.id)
                        ctxMenu.close()
                    }
                }
                Rectangle { width: parent.width; height: 1; color: Theme.line }
                MenuRow {
                    icon: "user-trash-symbolic"
                    text: "Desinstalar"
                    onTriggered: {
                        if (ctxMenu.targetApp) {
                            var appId = ctxMenu.targetApp.id
                            Quickshell.execDetached([Quickshell.env("HOME") + "/.local/share/qt-desktop/bin/oliba-app-remove", appId])
                        }
                        ctxMenu.close()
                    }
                }
            }
        }
    }
}
