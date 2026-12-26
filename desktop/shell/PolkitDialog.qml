import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
import Quickshell.Services.Polkit

// Agente PolicyKit de Oliba dentro del shell (sustituye a oliba-polkit-agent en Python,
// que tenía PySide6 cargado todo el rato solo para pedir contraseñas de vez en cuando).
PanelWindow {
    id: win

    PolkitAgent { id: agent }

    readonly property var flow: agent.flow
    readonly property bool open: agent.isActive && flow !== null
    property string password: ""
    property string error: ""
    property bool busy: false
    property string motivo: ""      // por qué se pide, con la traducción que trae el paquete que lo pide
    Process {
        id: buscar
        stdout: StdioCollector { onStreamFinished: win.motivo = text.trim() }
    }

    visible: open || card.opacity > 0
    color: "transparent"
    anchors { top: true; bottom: true; left: true; right: true }
    exclusionMode: ExclusionMode.Ignore
    WlrLayershell.namespace: "oliba-polkit"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: open ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.None

    function traducir(msg) {
        msg = (msg || "").trim()
        if (!msg) return "Se necesita autenticación para continuar."
        var m = msg.match(/Authentication (?:is needed|is required) to run [`'](.+?)['`] as the super ?user/i)
        if (m) return "Se necesita autenticación para ejecutar «" + m[1] + "» como administrador."
        m = msg.match(/Authentication (?:is needed|is required) to (.+?)\.?$/i)
        if (m) return "Se necesita autenticación para " + m[1] + "."
        return msg
    }
    function aceptar() {
        if (!flow || busy || !flow.isResponseRequired) return
        busy = true
        error = ""
        flow.submit(password)
        password = ""
    }
    function cancelar() {
        if (flow) flow.cancelAuthenticationRequest()
        password = ""; error = ""; busy = false
    }

    onFlowChanged: {
        password = ""; error = ""; busy = false; motivo = ""
        buscar.running = false
        if (!flow) return
        buscar.command = ["python3", "-s", "-m", "oliba_idioma", "permiso", flow.message, flow.actionId]
        buscar.running = true
    }
    Connections {
        target: win.flow
        ignoreUnknownSignals: true
        function onAuthenticationFailed() {
            win.busy = false
            win.error = "Contraseña incorrecta. Inténtalo de nuevo."
            input.forceActiveFocus()
        }
        function onIsResponseRequiredChanged() {
            if (win.flow && win.flow.isResponseRequired) { win.busy = false; input.forceActiveFocus() }
        }
        function onAuthenticationSucceeded() { win.busy = false }
    }

    // Fondo atenuado; pulsar fuera no cierra (hay que aceptar o cancelar)
    Rectangle {
        anchors.fill: parent
        color: Qt.rgba(0, 0, 0, win.open ? 0.28 : 0)
        Behavior on color { ColorAnimation { duration: Theme.fast } }
        MouseArea { anchors.fill: parent }
    }

    Rectangle {
        id: card
        width: 440
        height: col.implicitHeight + 48
        anchors.centerIn: parent
        radius: Theme.radius
        color: Theme.card
        border.color: Theme.line
        opacity: win.open ? 1 : 0
        scale: win.open ? 1 : 0.97
        Behavior on opacity { NumberAnimation { duration: Theme.fast; easing.type: Easing.OutCubic } }
        Behavior on scale { NumberAnimation { duration: Theme.fast; easing.type: Easing.OutCubic } }

        Column {
            id: col
            anchors { left: parent.left; right: parent.right; top: parent.top; margins: 24 }
            spacing: 14

            Row {
                spacing: 12
                Glyph {
                    name: "dialog-password-symbolic"
                    tint: Theme.accent
                    implicitSize: 28
                    anchors.verticalCenter: parent.verticalCenter
                }
                Txt {
                    text: "Autenticación requerida"
                    font.pixelSize: 18
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
            Txt {
                width: parent.width
                text: win.flow ? win.traducir(win.motivo || win.flow.message) : ""
                opacity: win.motivo || !buscar.running ? 1 : 0     // un momento, para que no se vea cambiar
                wrapMode: Text.Wrap
                elide: Text.ElideNone
                color: Theme.dim
            }
            Row {
                spacing: 10
                Rectangle {
                    width: 30; height: 30; radius: 15
                    color: Theme.selected
                    Txt {
                        anchors.centerIn: parent
                        text: (Quickshell.env("USER") || "?").charAt(0).toUpperCase()
                        color: Theme.accent
                    }
                }
                Txt {
                    text: Quickshell.env("USER") || ""
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
            Rectangle {
                width: parent.width
                height: 40
                radius: 10
                color: Theme.hover
                border.color: input.activeFocus ? Theme.accent : Theme.line
                TextInput {
                    id: input
                    anchors { fill: parent; leftMargin: 14; rightMargin: 14 }
                    verticalAlignment: TextInput.AlignVCenter
                    font.family: Theme.font
                    font.pixelSize: 14
                    color: Theme.cardText
                    selectionColor: Theme.accent
                    enabled: !win.busy
                    focus: win.open
                    echoMode: (win.flow && win.flow.responseVisible) ? TextInput.Normal : TextInput.Password
                    inputMethodHints: Qt.ImhSensitiveData | Qt.ImhNoPredictiveText
                    text: win.password
                    onTextEdited: { win.password = text; win.error = "" }
                    onAccepted: win.aceptar()
                    Keys.onEscapePressed: win.cancelar()
                    Connections {
                        target: win
                        function onPasswordChanged() { if (input.text !== win.password) input.text = win.password }
                        function onOpenChanged() { if (win.open) input.forceActiveFocus() }
                    }
                    Txt {
                        anchors.verticalCenter: parent.verticalCenter
                        visible: !input.text.length
                        text: "Escribe tu contraseña"
                        color: Theme.dim
                    }
                }
            }
            Txt {
                width: parent.width
                visible: text.length > 0
                wrapMode: Text.Wrap
                elide: Text.ElideNone
                font.pixelSize: 12
                text: win.busy ? "Comprobando…"
                      : (win.error || (win.flow && win.flow.supplementaryMessage) || "")
                color: (win.error || (win.flow && win.flow.supplementaryIsError)) ? "#e5484d" : Theme.dim
            }
            Row {
                anchors.right: parent.right
                spacing: 10
                Rectangle {
                    width: 110; height: 36; radius: 10
                    color: cancelArea.containsMouse ? Theme.hover : "transparent"
                    border.color: Theme.line
                    Txt { anchors.centerIn: parent; text: "Cancelar" }
                    MouseArea { id: cancelArea; anchors.fill: parent; hoverEnabled: true; onClicked: win.cancelar() }
                }
                Rectangle {
                    width: 110; height: 36; radius: 10
                    color: Theme.accent
                    opacity: (win.busy || !(win.flow && win.flow.isResponseRequired)) ? 0.55 : (okArea.containsMouse ? 0.9 : 1)
                    Txt { anchors.centerIn: parent; text: "Aceptar"; color: "#ffffff" }
                    MouseArea { id: okArea; anchors.fill: parent; hoverEnabled: true; onClicked: win.aceptar() }
                }
            }
        }
    }
}
