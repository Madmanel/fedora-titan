import QtQuick
import Quickshell
import Quickshell.Widgets

// Tarjetas del móvil (avisos con respuesta, llamadas, emparejar y lo recibido), encima de las del PC
Column {
    id: col
    spacing: 8
    visible: repetidor.count > 0

    component Boton: Rectangle {
        id: boton
        property string texto
        property color fondo: Theme.hover
        property color letra: Theme.cardText
        signal pulsado()
        width: t.implicitWidth + 22; height: 27; radius: 9
        color: fondo
        Rectangle { anchors.fill: parent; radius: parent.radius; color: zona.containsMouse ? Theme.hover : "transparent" }
        Txt { id: t; anchors.centerIn: parent; text: boton.texto; color: boton.letra; font.pixelSize: 12 }
        MouseArea { id: zona; anchors.fill: parent; hoverEnabled: true; onClicked: boton.pulsado() }
    }

    Repeater {
        id: repetidor
        model: Movil.tarjetas
        Rectangle {
            id: card
            required property string clave
            required property string tipo
            required property string app
            required property string titulo
            required property string texto
            required property string dato
            required property string disp
            required property bool manos
            readonly property bool llamada: tipo === "llamada" || tipo === "hablando"
            property bool respondiendo: false
            readonly property var ficha: ({ clave: clave, tipo: tipo, dato: dato, disp: disp })
            function pasar(orden) { Quickshell.execDetached(orden); Movil.quitar(clave) }
            function enviar() {
                var x = campo.text.trim()
                if (!x) return
                Movil.escribiendo = false
                Movil.responder(ficha, x)
            }
            function dejar() { respondiendo = false; Movil.escribiendo = false }
            Component.onDestruction: if (respondiendo) Movil.escribiendo = false

            width: col.width
            height: cuerpo.implicitHeight + 24
            radius: 14
            color: Theme.card
            border.color: Theme.line
            NumberAnimation on opacity { from: 0; to: 1; duration: Theme.fast }
            Timer {   // las llamadas y las peticiones de emparejar se quedan hasta que acaben
                running: !card.llamada && card.tipo !== "emparejar" && !card.respondiendo && !zonaCard.containsMouse
                interval: card.tipo === "aviso" ? 7000 : 12000
                onTriggered: Movil.quitar(card.clave)
            }
            MouseArea {
                id: zonaCard
                anchors.fill: parent
                hoverEnabled: true
                onClicked: if (card.tipo === "aviso" && !card.respondiendo) { Movil.abrir(); Movil.quitar(card.clave) }
            }
            IconImage {
                x: 12; y: 12; implicitSize: 32
                source: card.tipo === "aviso" ? Movil.icono(card.app) : Quickshell.iconPath("titan-movil", "phone")
            }
            Column {
                id: cuerpo
                x: 56; y: 12
                width: parent.width - 68
                spacing: 3
                Txt { width: parent.width; text: card.tipo === "hablando" ? "En llamada" : card.app; visible: card.tipo === "aviso" || card.llamada
                      color: Theme.dim; font.pixelSize: 11 }
                Txt { width: parent.width; text: card.titulo; font.weight: Font.Normal }
                Txt { width: parent.width; text: card.texto; visible: text.length > 0; color: Theme.dim; font.pixelSize: 13
                      wrapMode: Text.Wrap; maximumLineCount: 4 }
                Txt { text: card.dato; visible: card.tipo === "emparejar" && text.length > 0; font.pixelSize: 20; font.letterSpacing: 2 }
                Rectangle {
                    visible: card.respondiendo
                    width: parent.width; height: 32; radius: 8
                    color: Theme.hover
                    border.color: campo.activeFocus ? Theme.accent : Theme.line
                    TextInput {
                        id: campo
                        anchors { fill: parent; leftMargin: 10; rightMargin: 10 }
                        verticalAlignment: TextInput.AlignVCenter
                        clip: true
                        font.family: Theme.font; font.pixelSize: 13
                        color: Theme.cardText; selectionColor: Theme.accent
                        onAccepted: card.enviar()
                        Keys.onEscapePressed: card.dejar()
                        Txt { anchors.verticalCenter: parent.verticalCenter; text: "Respuesta"; color: Theme.dim; visible: campo.text === "" }
                    }
                }
                Row {
                    spacing: 6
                    topPadding: 5
                    Boton { visible: card.tipo === "aviso" && card.dato !== "" && !card.respondiendo; texto: "Responder"
                            onPulsado: { card.respondiendo = true; Movil.escribiendo = true; campo.forceActiveFocus() } }
                    Boton { visible: card.respondiendo; texto: "Enviar"; fondo: Theme.accent; letra: "#ffffff"; onPulsado: card.enviar() }
                    Boton { visible: card.respondiendo; texto: "Cancelar"; onPulsado: card.dejar() }
                    Boton { visible: card.tipo === "aviso" && !card.respondiendo; texto: "Descartar"; onPulsado: Movil.descartar(card.ficha) }

                    Boton { visible: card.tipo === "llamada" && card.manos; texto: "Contestar"; fondo: "#2e9e5b"; letra: "#ffffff"
                            onPulsado: Movil.telefono("contestar") }
                    Boton { visible: card.llamada && card.manos; texto: "Colgar"; fondo: "#d64545"; letra: "#ffffff"
                            onPulsado: Movil.telefono("colgar") }
                    Boton { visible: card.tipo === "llamada"; texto: "Silenciar"; onPulsado: Movil.silenciar(card.ficha) }

                    Boton { visible: card.tipo === "emparejar"; texto: "Emparejar"; fondo: Theme.accent; letra: "#ffffff"
                            onPulsado: Movil.emparejar(card.ficha, true) }
                    Boton { visible: card.tipo === "emparejar"; texto: "Rechazar"; onPulsado: Movil.emparejar(card.ficha, false) }

                    Boton { visible: card.tipo === "archivo"; texto: "Abrir"
                            onPulsado: card.pasar(["xdg-open", card.dato]) }
                    Boton { visible: card.tipo === "archivo"; texto: "Ver en la carpeta"
                            onPulsado: card.pasar(["titan-files", card.dato.replace(/\/[^\/]*$/, "")]) }
                }
            }
        }
    }
}
