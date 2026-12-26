pragma Singleton
import QtQuick
import Quickshell
import Quickshell.Io

// Móvil Android: lee los avisos de kcd (protocolo KDE Connect) y le manda las respuestas.
// Sin un móvil emparejado no se conecta a nada, así que kcd no llega a arrancar.
Singleton {
    id: root
    property bool emparejado: false
    property var dispositivos: ({})
    readonly property var dev: {
        var l = Object.values(dispositivos).filter(d => d.state === "PAIRED")
        return l.find(d => d.connected) || l[0] || null
    }
    readonly property bool conectado: !!dev && !!dev.connected
    readonly property string bateria: dev && dev.battery && dev.battery.charge >= 0 ? dev.battery.charge + " %" : ""
    readonly property bool cargando: conectado && bateria !== "" && dev.battery.charging === true
    readonly property string resumen: !dev ? "" : !conectado ? "Sin conexión" : bateria || "Conectado"

    property alias tarjetas: lista         // lo que se ve ahora en pantalla
    property bool escribiendo: false       // hay una respuesta a medias: la ventana necesita el teclado
    ListModel { id: lista }

    readonly property string ruta: Quickshell.env("XDG_RUNTIME_DIR") + "/kcd/kcd.sock"
    readonly property var tipos: ["device.added", "device.removed", "device.connected", "device.disconnected",
        "battery.update", "notification", "notification.canceled", "pair.requested", "pair.accepted", "pair.rejected",
        "telephony.ringing", "telephony.talking", "telephony.missed", "telephony.canceled",
        "share.complete", "share.text"]

    function abrir() { Quickshell.execDetached(["oliba-movil"]) }

    // -------------------------------------------------- tarjetas
    function buscar(clave) {
        for (var i = 0; i < lista.count; i++) if (lista.get(i).clave === clave) return i
        return -1
    }
    function quitar(clave) { var i = buscar(clave); if (i >= 0) lista.remove(i) }
    function poner(t) {
        var d = Object.assign({ clave: "", tipo: "aviso", app: "", titulo: "", texto: "", dato: "", disp: "", manos: false }, t)
        var i = buscar(d.clave)
        if (i >= 0) lista.set(i, d); else lista.insert(0, d)
        while (lista.count > 4 && !escribiendo) lista.remove(lista.count - 1)
    }
    function anotar(app, titulo, texto, icono) {
        var h = Notifs.history
        // Android repite el mismo aviso cada vez que lo actualiza
        for (var i = 0; i < Math.min(5, h.count); i++) {
            var x = h.get(i)
            if (x.app === app && x.title === titulo && x.body === texto) return
        }
        h.insert(0, { app: app, title: titulo, body: texto, when: Qt.formatTime(new Date(), "HH:mm"), icon: icono })
        if (h.count > 30) h.remove(30, h.count - 30)
        Notifs.unread += 1
        Notifs.latestTitle = titulo || app
        Notifs.latestApp = app
    }
    function icono(app) {
        return Quickshell.iconPath(String(app).toLowerCase().replace(/ /g, "-"), "oliba-movil")
    }

    // -------------------------------------------------- órdenes
    Component {
        id: orden
        Socket {
            id: s
            property string linea
            property var fin: null
            path: root.ruta
            connected: true
            onConnectionStateChanged: { if (connected) { write(linea + "\n"); flush() } else destroy() }
            onError: destroy()
            parser: SplitParser {
                onRead: l => {
                    var r = {}
                    try { r = JSON.parse(l) } catch (e) {}
                    if (s.fin) s.fin(!!r.ok, r.ok ? r.data : r.error)
                    s.connected = false
                }
            }
        }
    }
    function pedir(cmd, disp, datos, fin) {
        orden.createObject(root, { linea: JSON.stringify({ cmd: cmd, payload: Object.assign({ deviceId: disp }, datos || {}) }), fin: fin || null })
    }
    function fallo(texto) { poner({ clave: "fallo", tipo: "info", app: "Móvil", titulo: "Móvil", texto: texto }) }

    function responder(t, texto) {
        var disp = t.disp, clave = t.clave
        pedir("notify_reply", disp, { replyId: t.dato, message: texto }, (ok, e) => {
            if (ok) pedir("notify_dismiss", disp, { notificationId: clave })
            else fallo("No se ha podido enviar la respuesta.")
        })
        quitar(clave)
    }
    function descartar(t) {
        if (t.tipo === "aviso") pedir("notify_dismiss", t.disp, { notificationId: t.clave })
        quitar(t.clave)
    }
    function silenciar(t) { pedir("call_mute", t.disp); quitar(t.clave) }
    function emparejar(t, si) { pedir(si ? "pair" : "unpair", t.disp); quitar(t.clave) }

    // Llamadas por Bluetooth: solo se ofrece contestar si PipeWire tiene el móvil como manos libres
    Process {
        id: llamada
        property string accion: "estado"
        command: ["oliba-movil-llamada", accion]
        stdout: StdioCollector {
            onStreamFinished: {
                var r = {}
                try { r = JSON.parse(text) } catch (e) {}
                var i = root.buscar("llamada")
                if (llamada.accion === "estado") { if (i >= 0) lista.setProperty(i, "manos", !!r.disponible) }
                else if (!r.ok) root.fallo("No se ha podido " + llamada.accion + " la llamada desde el PC.")
            }
        }
    }
    function telefono(accion) {
        if (llamada.running) return
        llamada.accion = accion
        llamada.running = true
    }

    // -------------------------------------------------- eventos
    Process {   // el archivo recibido: kcd no dice dónde lo guarda ni si iba o venía
        id: recibido
        property string nombre
        command: ["sh", "-c", 'd=$(xdg-user-dir DOWNLOAD); find "$d" -maxdepth 1 -type f -newerct "5 seconds ago" -printf "%C@ %p\\n" | sort -rn | cut -d" " -f2-']
        stdout: StdioCollector {
            onStreamFinished: {
                var base = recibido.nombre.replace(/\.[^.]*$/, "")
                var f = text.split("\n").find(x => x.split("/").pop().startsWith(base))
                if (!f) return      // era un envío del PC: de eso informa la app
                root.poner({ clave: "archivo:" + f, tipo: "archivo", app: "Móvil", titulo: "Archivo recibido", texto: f.split("/").pop(), dato: f })
                root.anotar("Móvil", "Archivo recibido", f.split("/").pop(), root.icono("oliba-movil"))
            }
        }
    }

    function cambiar(id, datos) {
        var d = Object.assign({}, dispositivos)
        d[id] = Object.assign({ id: id }, d[id] || {}, datos)
        dispositivos = d
    }
    function quien(p) { return p.contactName || p.phoneNumber || "Número oculto" }

    function evento(tipo, id, p) {
        switch (tipo) {
        case "state.snapshot":
            var d = {}; (p.devices || []).forEach(x => d[x.id] = x)
            dispositivos = d
            return
        case "device.added": cambiar(p.id || id, p); return
        case "device.removed": var c = Object.assign({}, dispositivos); delete c[id]; dispositivos = c; return
        case "device.connected": cambiar(id, { connected: true }); return
        case "device.disconnected": cambiar(id, { connected: false }); quitar("llamada"); return
        case "battery.update": cambiar(id, { battery: p }); return
        case "pair.accepted": cambiar(id, { state: "PAIRED" }); quitar("par:" + id); return
        case "pair.rejected": cambiar(id, { state: "UNPAIRED" }); quitar("par:" + id); return
        case "pair.requested":
            if (p.direction !== "outgoing")
                poner({ clave: "par:" + id, tipo: "emparejar", app: "Móvil", disp: id, titulo: "«" + (p.name || "Un móvil") + "» quiere emparejarse",
                        texto: "Acepta solo si en el móvil ves este código:", dato: p.verificationKey || "" })
            return
        }
        if (!dev || id !== dev.id) return      // de aquí en adelante, solo el móvil emparejado
        switch (tipo) {
        case "notification":
            if (!p.id || !(p.title || p.text)) return
            // los que ya estaban al conectar llegan como «silent»: se ven en la app
            if (p.silent) return
            var v = lista.get(Math.max(0, buscar(p.id)))
            if (buscar(p.id) >= 0 && (escribiendo || v.texto === (p.text || ""))) return
            anotar(p.appName || "Móvil", p.title || "", p.text || "", icono(p.appName))
            if (!Notifs.quiet)
                poner({ clave: p.id, tipo: "aviso", app: p.appName || "Móvil", titulo: p.title || p.appName || "", texto: p.text || "", dato: p.requestReplyId || "", disp: id })
            return
        case "notification.canceled": if (!escribiendo) quitar(p.id); return
        case "telephony.ringing":
            poner({ clave: "llamada", tipo: "llamada", app: "Llamada entrante", titulo: quien(p), disp: id })
            telefono("estado")
            return
        case "telephony.talking":
            var i = buscar("llamada")
            if (i >= 0 && lista.get(i).manos) lista.setProperty(i, "tipo", "hablando")
            else quitar("llamada")
            return
        case "telephony.canceled": quitar("llamada"); return
        case "telephony.missed":
            quitar("llamada")
            anotar("Teléfono", "Llamada perdida", quien(p), Quickshell.iconPath("call-stop-symbolic", "oliba-movil"))
            return
        case "share.complete":
            if (p.success) { recibido.nombre = p.file || ""; recibido.running = true }
            return
        case "share.text":      // kcd ya lo ha copiado (y los enlaces los abre él en el navegador)
            poner({ clave: "texto", tipo: "info", app: "Móvil", titulo: "Texto copiado del móvil", texto: p.text || "" })
            return
        }
    }

    // -------------------------------------------------- conexión
    FileView {
        path: Quickshell.env("HOME") + "/.config/qt-shell/movil.json"
        watchChanges: true
        printErrors: false
        onFileChanged: reload()
        onLoaded: {
            try { root.emparejado = JSON.parse(text()).emparejado === true } catch (e) { root.emparejado = false }
        }
    }
    onEmparejadoChanged: {
        espera.interval = 1000
        if (emparejado) arrancar.running = true
        else { escucha.connected = false; dispositivos = ({}); lista.clear() }
    }
    Process {
        id: arrancar
        command: ["systemctl", "--user", "start", "kcd.socket"]
        onExited: escucha.connected = root.emparejado
    }
    Socket {
        id: escucha
        path: root.ruta
        onConnectionStateChanged: {
            if (connected) {
                espera.interval = 1000
                write(JSON.stringify({ cmd: "watch", payload: { events: root.tipos, handles: ["notifications"] } }) + "\n")
                flush()
            } else if (root.emparejado) espera.restart()
        }
        onError: if (root.emparejado) espera.restart()
        parser: SplitParser {
            onRead: l => {
                var e = null
                try { e = JSON.parse(l) } catch (x) { return }
                if (e && e.type) root.evento(e.type, e.deviceId || "", e.payload || {})
            }
        }
    }
    Timer {   // si se corta, se reintenta cada vez más despacio (1 s … 1 min)
        id: espera
        interval: 1000
        onTriggered: {
            interval = Math.min(interval * 2, 60000)
            if (root.emparejado && !escucha.connected) arrancar.running = true
        }
    }
}
