pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Services.Notifications

// Servidor de notificaciones e historial de la sesión
Singleton {
    id: root
    property bool quiet: false
    property int unread: 0
    property string latestTitle: ""
    property string latestApp: ""
    readonly property var popups: server.trackedNotifications
    property alias history: log
    ListModel { id: log }
    function markRead() { unread = 0 }
    function clear() { log.clear(); unread = 0; latestTitle = ""; latestApp = "" }

    NotificationServer {
        id: server
        actionsSupported: true
        imageSupported: true
        onNotification: n => {
            if (!n.transient) {
                log.insert(0, { app: n.appName, title: n.summary, body: n.body, when: Qt.formatTime(new Date(), "HH:mm"),
                    // las imágenes propias desaparecen con la notificación; los iconos no
                    icon: n.image.startsWith("image://icon/") ? n.image : Quickshell.iconPath(n.appIcon || "dialog-information", "dialog-information") })
                if (log.count > 30) log.remove(30, log.count - 30)
                root.unread += 1
                root.latestTitle = n.summary || n.appName || "Notificación"
                root.latestApp = n.appName || ""
            }
            if (!root.quiet || n.urgency === NotificationUrgency.Critical) n.tracked = true
        }
    }
}
