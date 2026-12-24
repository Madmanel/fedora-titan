import QtQuick
import Quickshell
import Quickshell.Services.UPower

Sheet {
    id: root
    centered: false
    cardWidth: 320
    cardHeight: col.implicitHeight + 28
    onOpened: { Backlight.refresh(); col.forceActiveFocus() }

    function run(cmd) { open = false; Quickshell.execDetached(cmd) }

    Column {
        id: col
        width: parent.width
        spacing: 8
        Level { width: parent.width; visible: Audio.available; icon: Audio.icon; value: Audio.muted ? 0 : Audio.volume
                onMoved: v => Audio.set(v); onIconClicked: Audio.toggleMute() }
        Level { width: parent.width; visible: Backlight.available; icon: "display-brightness-symbolic"; value: Backlight.value
                onMoved: v => Backlight.set(v) }
        Rectangle { width: parent.width; height: 1; color: Theme.line }
        MenuSwitch { icon: "weather-clear-night-symbolic"; text: "Modo oscuro"; checked: Theme.dark; onTriggered: Theme.setDark(!Theme.dark) }
        MenuRow { icon: Net.icon; text: "Red"; detail: Net.label; onTriggered: root.run(["qt-net-tray", "--window"]) }
        MenuRow { icon: "audio-speakers-symbolic"; text: "Sonido"; onTriggered: root.run([Quickshell.env("HOME") + "/.local/share/qt-desktop/bin/titan-volume"]) }
        MenuRow { visible: Movil.emparejado; icon: "phone-symbolic"; text: "Móvil"; detail: Movil.resumen
                  onTriggered: { root.open = false; Movil.abrir() } }
        MenuRow { icon: "preferences-desktop-appearance-symbolic"; text: "Centro de control"
                  onTriggered: root.run([Quickshell.env("HOME") + "/.local/share/qt-desktop/bin/titan-control"]) }
        Txt {
            readonly property var bat: UPower.displayDevice
            visible: !!bat && bat.ready && bat.isLaptopBattery
            width: parent.width; topPadding: 4; leftPadding: 10; font.pixelSize: 12; color: Theme.dim
            function time(s) { var h = Math.floor(s / 3600), min = Math.round(s % 3600 / 60); return (h ? h + " h " : "") + min + " min" }
            text: !bat ? "" : "Batería " + Math.round(bat.percentage * 100) + " %"
                + (UPower.onBattery ? (bat.timeToEmpty > 0 ? " · quedan " + time(bat.timeToEmpty) : "")
                                    : (bat.timeToFull > 0 ? " · completa en " + time(bat.timeToFull) : " · enchufada"))
        }
    }
}
