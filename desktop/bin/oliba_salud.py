"""Salud de los discos para «Particiones»: lo que cuenta el propio disco (SMART), buscar sectores
dañados y recuperar un disco escribiéndolo entero. Lo usa el ayudante, como administrador.

Un disco solo cambia un sector dañado por uno de reserva cuando se escribe en él: por eso
recuperar() borra el disco entero y después lo lee para comprobarlo."""
import errno
import glob
import hashlib
import json
import mmap
import os
import random
import subprocess
import time
import uuid

import oliba_particiones as tp

BLOQUE = 4 * tp.MIB           # lectura y escritura normales
TROZO = 64 * 1024             # al fallar un bloque se repite por trozos de este tamaño
LENTO = 2.0                   # segundos: un bloque que tarda más es señal de reintentos del disco
ANOTAR = 30.0                 # segundos entre apuntes de por dónde va una recuperación
REPASO = 64 * tp.MIB          # al seguir se repite este trozo, por si lo último no llegó a guardarse
SEGUIDOS = 64                 # bloques enteros sin responder antes de darlo por perdido


class Parado(Exception):
    """El usuario ha pulsado Parar."""


class Desconectado(tp.Fallo):
    """El disco ha dejado de estar."""


# ------------------------------------------------------------------ SMART

def leer_salud(ruta):
    """Lo que dice el disco de sí mismo, ya interpretado."""
    return interpretar(_smartctl(ruta, "-a"))


def _smartctl(ruta, que):
    """El JSON de smartctl. Muchas cajas USB solo responden pidiéndoselo como «sat»."""
    j = {}
    for extra in ([], ["-d", "sat"]):
        try:
            r = subprocess.run(["smartctl", "-j", que, *extra, ruta], capture_output=True, text=True,
                               errors="replace", stdin=subprocess.DEVNULL, env=tp.ENTORNO, timeout=60)
            j = json.loads(r.stdout)
        except FileNotFoundError:
            raise tp.Fallo("Falta la herramienta «smartctl» (paquete smartmontools).")
        except (subprocess.TimeoutExpired, ValueError):
            continue
        if "model_name" in j or "smart_status" in j:
            break
    return j


def interpretar(j):
    """Del JSON de smartctl a: estado (bien, riesgo, fallando, sin_datos), motivos y cifras."""
    at = {a["id"]: a for a in (j.get("ata_smart_attributes") or {}).get("table", [])}
    nv = j.get("nvme_smart_health_information_log") or {}
    pasa = (j.get("smart_status") or {}).get("passed")
    if not at and not nv and pasa is None:
        return {"estado": "sin_datos", "motivos": ["El disco o su caja USB no informa de su estado."], "datos": {}}

    def bruto(i):
        return at[i]["raw"]["value"] if i in at else None
    d = {"horas": (j.get("power_on_time") or {}).get("hours"),
         "grados": (j.get("temperature") or {}).get("current"),
         "cambiados": bruto(5), "pendientes": bruto(197), "ilegibles": bruto(198), "cable": bruto(199),
         "errores": nv.get("media_errors"), "desgaste": nv.get("percentage_used")}
    d = {k: v for k, v in d.items() if v is not None}
    mal, ojo = [], []
    if pasa is False:
        mal.append("El propio disco avisa de que está fallando.")
    if nv.get("critical_warning"):
        mal.append("El disco ha activado su aviso de fallo grave.")
    for clave, uno, varios in (("cambiados", "sector ya cambiado por uno de reserva", "sectores ya cambiados por otros de reserva"),
                               ("pendientes", "sector dudoso, pendiente de revisar", "sectores dudosos, pendientes de revisar"),
                               ("ilegibles", "sector que no se ha podido leer", "sectores que no se han podido leer"),
                               ("errores", "error de lectura o escritura", "errores de lectura o escritura")):
        n = d.get(clave)
        if n:
            ojo.append(f"{n} {uno if n == 1 else varios}.")
    if d.get("desgaste", 0) >= 90:
        ojo.append(f"Ha gastado el {d['desgaste']} % de su vida útil.")
    estado = "fallando" if mal else "riesgo" if ojo else "bien"
    return {"estado": estado, "motivos": mal + ojo, "datos": d}


# ------------------------------------------------------------------ recorrer el disco

class Recorrido:
    """Lee o escribe el disco de principio a fin. Un error se anota y se sigue."""

    def __init__(self, ruta, sector, avisar, parar):
        self.ruta, self.avisar, self.parar = ruta, avisar, parar
        self.paso = max(TROZO, sector)
        self.fd = -1
        self.buf = mmap.mmap(-1, BLOQUE)        # alineado, como pide O_DIRECT
        self.ultimo = 0.0

    def __enter__(self):
        return self

    def __exit__(self, *_):
        if self.fd >= 0:
            os.close(self.fd)
        self.buf = None         # sin close(): un error en curso aún puede apuntar a él y taparía ese error

    def abrir(self, modo):
        self.fd = os.open(self.ruta, modo | os.O_DIRECT | os.O_CLOEXEC)

    def _uno(self, fn, pos, n):
        v = memoryview(self.buf)[:n]
        try:
            tp._todo(fn, v, pos)
            return True
        except OSError as e:
            if e.errno in (errno.ENODEV, errno.ENXIO, errno.ENOMEDIUM) or not self._sigue_ahi():
                raise Desconectado("El disco se ha desconectado a mitad del trabajo.")
            if e.errno not in (errno.EIO, errno.EREMOTEIO, errno.ENODATA, errno.EILSEQ, errno.ETIMEDOUT):
                raise
            return False
        finally:
            v.release()

    def _sigue_ahi(self):
        # tras no contestar, Linux puede dejarlo «offline»: sigue en la lista, pero ya no lee ni escribe nada
        estado = _lee(f"/sys/class/block/{os.path.basename(self.ruta)}/device/state")
        try:
            return "offline" not in estado and os.lseek(self.fd, 0, os.SEEK_END) > 0 and os.path.exists(self.ruta)
        except OSError:
            return False

    def pasar(self, tamano, fase, escribir=False, comprobar=False, antes=None, anotar=None):
        """Recorre el disco. Devuelve zonas malas [inicio, fin), cuántos bloques lentos y cuántos distintos.
        antes es el apunte desde el que se sigue; anotar(pos, malas, lentos, distintos) guarda uno nuevo."""
        fn = (lambda x, p: os.pwritev(self.fd, x, p)) if escribir else (lambda x, p: os.preadv(self.fd, x, p))
        malas, lentos, distintos, seguidos, pos, t0 = [], 0, 0, 0, 0, time.monotonic()
        if antes:
            pos = max(0, antes["pos"] - REPASO) // BLOQUE * BLOQUE
            malas = [[a, min(b, pos)] for a, b in antes["malas"] if a < pos]
            lentos, distintos = antes["lentos"], antes["distintos"]
        desde, apunte = pos, t0

        def apuntar():
            if anotar and pos > desde:
                try:
                    os.fsync(self.fd)       # solo cuenta lo que ya está guardado en el disco
                except OSError:
                    return
                anotar(pos, malas, lentos, distintos)
        ceros = bytes(BLOQUE)

        def mala(a, b):
            if malas and malas[-1][1] == a:
                malas[-1][1] = b
            else:
                malas.append([a, b])
        while pos < tamano:
            if self.parar():
                apuntar()
                raise Parado()
            if time.monotonic() - apunte >= ANOTAR:
                apuntar()
                apunte = time.monotonic()
            n = min(BLOQUE, tamano - pos)
            if escribir:
                self.buf[:n] = ceros[:n]
            t = time.monotonic()
            bien = self._uno(fn, pos, n)
            if not bien:
                alguno = False
                for i in range(0, n, self.paso):
                    if self.parar():
                        raise Parado()
                    k = min(self.paso, n - i)
                    if self._uno(fn, pos + i, k):
                        alguno = True
                        if comprobar and self.buf[:k] != ceros[:k]:
                            distintos += 1
                    else:
                        mala(pos + i, pos + i + k)
                    self._decir(fase, pos + i, tamano, malas, t0, desde=desde)
                seguidos = 0 if alguno else seguidos + 1
                if seguidos >= SEGUIDOS:
                    raise tp.Fallo("El disco ha dejado de responder en una zona muy grande. No tiene arreglo por programa.")
            else:
                seguidos = 0
                lentos += time.monotonic() - t > LENTO
                if comprobar and self.buf[:n] != ceros[:n]:
                    distintos += 1
            pos += n
            self._decir(fase, pos, tamano, malas, t0, pos == tamano, desde)
        return malas, lentos, distintos

    def _decir(self, fase, pos, tamano, malas, t0, ya=False, desde=0):
        t = time.monotonic()
        if ya or t - self.ultimo >= 0.5:
            self.ultimo = t
            queda = (t - t0) * (tamano - pos) / (pos - desde) if pos > desde and t - t0 > 5 else None
            if queda is not None and fase == "escribir":     # después hay que leerlo entero, a un ritmo parecido
                queda += (t - t0) * tamano / (pos - desde)
            self.avisar(fase=fase, avance=round(pos / tamano * 100, 2), malo=sum(b - a for a, b in malas), queda=queda)


def superficie(motor, ruta, parar):
    """Lee el disco entero sin escribir nada."""
    d = motor.disco(ruta)
    with Recorrido(ruta, d["sector"], motor.avisar, parar) as r:
        r.abrir(os.O_RDONLY)
        malas, lentos, _ = r.pasar(d["tamano"], "leer")
    tocadas = [p["ruta"] for p in d["partes"] if not p["extendida"]
               and any(a < p["inicio"] + p["tamano"] and b > p["inicio"] for a, b in malas)]
    return {"malo": sum(b - a for a, b in malas), "zonas": len(malas), "lentos": lentos, "partes": tocadas}


# ------------------------------------------------------------------ velocidad

PUNTOS = 40                   # sitios del disco donde se mide la lectura, del principio al final
SEGUNDOS = 0.25               # en cada sitio
OTRAS = 3.0                   # segundos para el tiempo de respuesta, y otros tantos para la escritura
PRUEBA = 1024 * tp.MIB        # lo que ocupa como mucho el archivo de la prueba de escritura


def velocidad(motor, ruta, parar):
    """Mide el disco sin borrar nada: la lectura, en el propio disco; la escritura, en un archivo
    temporal de una partición montada. Todo sin caché (O_DIRECT)."""
    d = motor.disco(ruta)
    puntos = min(PUNTOS, d["tamano"] // BLOQUE)
    if puntos < 2:
        raise tp.Fallo("El disco es demasiado pequeño para medirlo.")
    total = puntos * SEGUNDOS + 2 * OTRAS
    info = _smartctl(ruta, "-i")
    con = conexion(d["dev"], info)
    motor.avisar(fase="v_leer", avance=0, conexion=con)
    buf = mmap.mmap(-1, BLOQUE)
    ultimo = [0.0]

    def paso(fase, antes, t, **mas):
        if parar():
            raise Parado()
        if time.monotonic() - ultimo[0] >= 0.2:
            ultimo[0] = time.monotonic()
            motor.avisar(fase=fase, avance=round(min(100, (antes + t) / total * 100), 1), **mas)

    def ritmo(fn, seg, fase, antes, tope):
        """Bytes por segundo repitiendo fn(posición) durante seg segundos o hasta tope bytes."""
        t0, hecho = time.monotonic(), 0
        while (t := time.monotonic() - t0) < seg and hecho + BLOQUE <= tope:
            paso(fase, antes, t, **({"escritura": hecho / t} if fase == "v_escribir" and hecho else {}))
            fn(hecho)
            hecho += BLOQUE
        return hecho / max(time.monotonic() - t0, 1e-6)
    fd = os.open(ruta, os.O_RDONLY | os.O_DIRECT | os.O_CLOEXEC)
    try:
        def leer(pos, n):
            with memoryview(buf)[:n] as v:
                tp._todo(lambda x, p: os.preadv(fd, x, p), v, pos)
        lecturas = []
        tramo = d["tamano"] // puntos // BLOQUE * BLOQUE
        for i in range(puntos):
            ini = (d["tamano"] - tramo) * i // (puntos - 1) // BLOQUE * BLOQUE
            leer(ini, 4096)                     # llevar la cabeza hasta aquí no cuenta como lectura
            lecturas.append(ritmo(lambda h: leer(ini + h, BLOQUE), SEGUNDOS, "v_leer", i * SEGUNDOS, tramo))
            motor.avisar(fase="v_leer", avance=round((i + 1) * SEGUNDOS / total * 100, 1), lectura=lecturas[-1],
                         de=puntos)
        k, t0, veces = max(4096, d["sector"]), time.monotonic(), 0
        while (t := time.monotonic() - t0) < OTRAS:
            paso("v_azar", puntos * SEGUNDOS, t)
            leer(random.randrange(d["tamano"] // k) * k, k)
            veces += 1
        r = {"lectura": sum(lecturas) / puntos, "lecturas": lecturas, "respuesta": t / veces * 1000, "escritura": None,
             "mecanico": mecanico(info.get("rotation_rate"), tp._sys(d["dev"], "queue/rotational"), t / veces), "conexion": con}
    except OSError as e:
        if e.errno in (errno.EIO, errno.EREMOTEIO, errno.ENODATA, errno.EILSEQ, errno.ETIMEDOUT):
            raise tp.Fallo("El disco ha dado errores al leer y no se puede medir. Busca antes los sectores dañados.")
        raise
    finally:
        os.close(fd)
    donde = next((m for p in d["partes"] for m in p["usos"] if _sirve(m)), None)
    if donde:
        buf[:] = os.urandom(BLOQUE)             # al azar: hay sistemas que comprimen
        nombre = os.path.join(donde, f".prueba-velocidad-{uuid.uuid4().hex}")
        fw = -1
        try:
            fw = os.open(nombre, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_DIRECT | os.O_CLOEXEC, 0o600)
            os.unlink(nombre)                   # sin nombre desde ya: si algo se corta, no queda nada

            def escribir(pos):
                with memoryview(buf) as v:
                    tp._todo(lambda x, p: os.pwritev(fw, x, p), v, pos)
                os.fdatasync(fw)                # que esté en el disco, no en su memoria
            r["escritura"] = ritmo(escribir, OTRAS, "v_escribir", puntos * SEGUNDOS + OTRAS, PRUEBA)
        except OSError as e:
            if e.errno in (errno.EIO, errno.EREMOTEIO):
                raise tp.Fallo("El disco ha dado errores al escribir. No te fíes de él.")
            # este sistema de archivos no deja escribir así: se queda sin medir
        finally:
            if fw >= 0:
                os.close(fw)
    return r


def mecanico(vueltas, gira, respuesta):
    """¿Es un disco de platos? El núcleo dice que sí también de muchos lápices USB: si el disco no da
    sus revoluciones, decide lo que tarda en encontrar un dato (los platos, varios milisegundos)."""
    return vueltas > 0 if vueltas is not None else bool(gira) and respuesta > 0.004


def _lee(ruta):
    try:
        with open(ruta, encoding="ascii") as fh:
            return fh.read().strip()
    except (OSError, ValueError):
        return ""


# lo que da cada conexión en MB/s, ya descontada la codificación con que viajan los datos
USB = {12: ("USB 1.1", 1.5), 480: ("USB 2.0", 60), 5000: ("USB 3 a 5 Gb/s", 500), 10000: ("USB 3 a 10 Gb/s", 1212),
       20000: ("USB 3 a 20 Gb/s", 2424), 40000: ("USB4 a 40 Gb/s", 4848)}
SATA = {15: ("SATA a 1,5 Gb/s", 150), 30: ("SATA a 3 Gb/s", 300), 60: ("SATA a 6 Gb/s", 600)}
PCIE = {"2.5": 250, "5.0": 500, "8.0": 985, "16.0": 1969, "32.0": 3938}       # por carril
GEN = {"2.5": 1, "5.0": 2, "8.0": 3, "16.0": 4, "32.0": 5}


def conexion(dev, smart=None, raiz="/sys"):
    """Lo máximo que permite la conexión: {"nombre", "limite" en bytes/s, "aviso"}, o None si no se sabe.
    smart es el JSON de smartctl, que dice a qué velocidad SATA va y cuál admite el disco."""
    r = os.path.realpath(f"{raiz}/class/block/{dev}")
    if "/nvme-subsystem/" in r:         # disco «virtual»: la conexión es la de su controlador
        ctl = sorted(glob.glob(os.path.dirname(r) + "/nvme*/device") or [r])
        r = os.path.realpath(next((x for x in ctl if os.path.exists(x + "/current_link_width")), ctl[0]))
    usb = None
    while len(r) > len(os.path.realpath(raiz)) and not usb:
        v = _lee(r + "/speed") if os.path.exists(r + "/idVendor") else ""
        if v:
            usb = USB.get(int(float(v)))
            # un aparato USB 3 en un puerto USB 2.0 se presenta como versión 2.10; uno USB 2.0, como 2.00
            es_usb3 = _lee(r + "/version") >= "2.10"
        ancho, vel = _lee(r + "/current_link_width"), _lee(r + "/current_link_speed").split(" ")[0]
        if dev.startswith("nvme") and ancho.isdigit() and vel in PCIE:
            def pcie(v, n):
                return f"PCIe {GEN[v]}.0 x{n}", PCIE[v] * int(n)
            nombre, mb = pcie(vel, ancho)
            max_v, max_n = _lee(r + "/max_link_speed").split(" ")[0], _lee(r + "/max_link_width")
            aviso = ""
            if max_v in PCIE and max_n.isdigit() and pcie(max_v, max_n)[1] > mb:
                aviso = f"El disco admite {pcie(max_v, max_n)[0]}: en otra ranura puede ir más rápido."
            return {"nombre": nombre, "limite": mb * 1e6, "aviso": aviso}
        r = os.path.dirname(r)
    v = (smart or {}).get("interface_speed") or {}
    ahora, tope = (SATA.get(round(x.get("units_per_second", 0) * x.get("bits_per_unit", 0) / 1e8))
                   for x in (v.get("current") or {}, v.get("max") or {}))
    if usb:
        # manda lo más lento: el puerto USB o el disco que hay dentro de la caja
        dentro = ahora or tope
        nombre, mb = dentro if dentro and dentro[1] < usb[1] else usb
        aviso = "" if usb[1] > 60 else "En un puerto USB 3 puede ir más rápido." if es_usb3 else \
            "El límite es del propio disco o de su caja: en otro puerto no irá más rápido."
        return {"nombre": nombre, "limite": mb * 1e6, "aviso": aviso}
    if ahora:
        aviso = f"El disco admite {tope[0]}: puede ir más rápido en otro puerto o con otro cable." \
            if tope and tope[1] > ahora[1] else ""
        return {"nombre": ahora[0], "limite": ahora[1] * 1e6, "aviso": aviso}
    return None


def usb_uas(dev, raiz="/sys"):
    """«fabricante:producto» si el disco va por USB en modo UAS (varias órdenes a la vez), o ''."""
    r, uas = os.path.realpath(f"{raiz}/class/block/{dev}"), False
    while len(r) > len(os.path.realpath(raiz)):
        uas = uas or os.path.basename(os.path.realpath(r + "/driver")) == "uas"
        if os.path.exists(r + "/idVendor"):
            return f"{_lee(r + '/idVendor')}:{_lee(r + '/idProduct')}" if uas else ""
        r = os.path.dirname(r)
    return ""


def sin_uas(aparato, archivo="/sys/module/usb_storage/parameters/quirks"):
    """Hasta reiniciar, ese aparato se conectará en el modo USB de siempre: algunas cajas (por ejemplo
    con el chip Realtek RTL9201) se quedan sin responder con UAS. True si se ha podido poner."""
    try:
        ya = [x for x in _lee(archivo).split(",") if x]
        if not any(x.startswith(aparato + ":") for x in ya):
            with open(archivo, "w", encoding="ascii") as fh:
                fh.write(",".join(ya + [aparato + ":u"]))
        return True
    except OSError:
        return False


def _sirve(m):
    """¿Se puede poner aquí el archivo de la prueba?"""
    try:
        s = os.statvfs(m)
    except OSError:
        return False
    return os.path.isdir(m) and not s.f_flag & os.ST_RDONLY and s.f_bavail * s.f_frsize > 2 * PRUEBA


# ------------------------------------------------------------------ recuperar

def identidad(d):
    """Quién es el disco, aunque cambie de puerto o de nombre. '' si no lo dice: entonces no se puede seguir."""
    serie = _smartctl(d["ruta"], "-i").get("serial_number") or \
        tp.orden(["lsblk", "-dno", "SERIAL", d["ruta"]]).stdout.strip()
    return f"{d['tamano']}-{hashlib.sha256(serie.encode()).hexdigest()[:20]}" if serie.strip("0 ") else ""


def _apunte(quien):
    return os.path.join(tp.ESTADO, f"recuperar-{quien}.json")


def _guardar(quien, j):
    os.makedirs(tp.ESTADO, mode=0o755, exist_ok=True)
    with open(_apunte(quien) + ".nuevo", "w", encoding="utf-8") as fh:
        json.dump(j, fh)
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(fh.name, _apunte(quien))


def a_medias(d):
    """El apunte de una recuperación sin terminar de este disco, o None. Si después se ha usado para
    otra cosa (tiene particiones o algo escrito al principio) ya no vale."""
    quien = identidad(d)
    try:
        with open(_apunte(quien), encoding="utf-8") as fh:
            j = json.load(fh)
    except (OSError, ValueError):
        return None
    if d["partes"] or d["usos"] or d["solo_lectura"]:
        return None
    try:
        with open(d["ruta"], "rb") as fh:
            # lo de más allá del apunte puede ser todavía lo que había antes
            return j if not any(fh.read(tp.MIB if j["fase"] == "comprobar" else min(tp.MIB, j["pos"]))) else None
    except OSError:
        return None


def resumen(j):
    """Lo que necesita la ventana de un apunte."""
    return j and {"paso": 1 if j["fase"] == "escribir" else 2, "avance": round(j["pos"] / j["tamano"] * 100, 1)}


def recuperar(motor, ruta, huella, parar, seguir=False):
    """BORRA el disco: lo escribe entero, lo lee entero y compara su salud de antes y de después.
    Con seguir=True continúa la que se quedó a medias."""
    if tp.movimiento_pendiente():
        raise tp.Fallo("Antes hay que terminar el movimiento que quedó a medias.")
    d = motor.disco(ruta)
    if d["huella"] != huella:
        raise tp.Fallo("El disco ha cambiado desde que abriste esta ventana. No se ha tocado nada.")
    if d["solo_lectura"]:
        raise tp.Fallo("El disco es de solo lectura.")
    if d["usos"] or any(p["usos"] for p in d["partes"]):
        raise tp.Fallo("El disco está en uso. Desmonta antes todas sus particiones.")
    j = a_medias(d) if seguir else None
    if seguir and not j:
        raise tp.Fallo("Ya no se puede seguir donde se quedó: hay que empezar de cero.")
    quien = identidad(d)
    if not j:
        j = {"fase": "escribir", "pos": 0, "tamano": d["tamano"], "malas": [], "lentos": 0, "distintos": 0,
             "escritas": [], "cortes": 0, "antes": leer_salud(ruta)}
        if quien and os.path.exists(_apunte(quien)):
            os.unlink(_apunte(quien))
    antes = j["antes"]

    def anotar(pos, malas, lentos, distintos):
        j.update(pos=pos, malas=malas, lentos=lentos, distintos=distintos)
        if quien:
            _guardar(quien, j)
    motor._respaldo(d)
    uas = usb_uas(d["dev"])
    try:
        malas, lentos, distintos = _recuperar(motor, d, j, anotar, parar)
    except Desconectado:
        modo = " La próxima vez que lo conectes usará un modo USB más compatible." if uas and sin_uas(uas) else ""
        if not quien or (j["fase"] == "escribir" and not j["pos"]):
            raise Desconectado("El disco se ha desconectado a mitad del trabajo. Conéctalo otra vez, mejor en otro puerto o "
                               "con otro cable." + modo)
        j["cortes"] += 1
        _guardar(quien, j)
        raise Desconectado("El disco se ha desconectado a mitad del trabajo. Conéctalo otra vez, mejor en otro puerto "
                           "o con otro cable, y vuelve a abrir esta ventana: podrás seguir donde se quedó." + modo)
    except Parado:
        motor.quitar_particiones(ruta)
        raise
    despues = leer_salud(ruta)
    motor.quitar_particiones(ruta)
    if quien and os.path.exists(_apunte(quien)):
        os.unlink(_apunte(quien))
    escritas = j["escritas"]
    return dict(veredicto(antes, despues, escritas, malas, distintos, j["cortes"]), malo=sum(b - a for a, b in malas),
                sin_escribir=sum(b - a for a, b in escritas), lentos=lentos, distintos=distintos,
                antes=antes, despues=despues)


def _recuperar(motor, d, j, anotar, parar):
    ruta = d["ruta"]
    with Recorrido(ruta, d["sector"], motor.avisar, parar) as r:
        try:
            r.abrir(os.O_RDWR | os.O_EXCL)          # el núcleo lo niega si alguien lo está usando
        except OSError as e:
            if e.errno == errno.EBUSY:
                raise tp.Fallo("El disco está en uso. Desmonta antes todas sus particiones.")
            raise
        if j["fase"] == "escribir":
            escritas, _, _ = r.pasar(d["tamano"], "escribir", escribir=True, antes=j, anotar=anotar)
            try:
                os.fsync(r.fd)
            except OSError:
                pass                                # lo que no se haya guardado saldrá al leer
            j.update(fase="comprobar", escritas=escritas)
            anotar(0, [], 0, 0)
        tp._vaciar(ruta)
        return r.pasar(d["tamano"], "comprobar", comprobar=True, antes=j, anotar=anotar)


def veredicto(antes, despues, escritas, malas, distintos, cortes=0):
    """¿Se puede volver a usar? «si», «ojo» o «no», y por qué."""
    a, b = antes["datos"], despues["datos"]
    if escritas or malas or distintos:
        return {"vale": "no", "por": "Sigue teniendo zonas que no guardan bien los datos."}
    if despues["estado"] == "fallando":
        return {"vale": "no", "por": "Todo se ha escrito y leído bien, pero el propio disco avisa de que está fallando."}
    if b.get("pendientes") or b.get("ilegibles", 0) > a.get("ilegibles", 0) or b.get("errores", 0) > a.get("errores", 0):
        return {"vale": "no", "por": "Han aparecido errores nuevos durante la prueba."}
    nuevos = b.get("cambiados", 0) - a.get("cambiados", 0)
    if nuevos > 0:
        return {"vale": "ojo", "por": f"Ha cambiado {nuevos} {'sector' if nuevos == 1 else 'sectores'} por los de reserva. "
                                      "Repite la prueba: si vuelve a cambiar más, no te fíes de él."}
    if cortes:
        return {"vale": "ojo", "por": "Todo se ha escrito y leído bien, pero se ha desconectado durante la prueba. Puede ser el "
                                      "puerto, el cable o el propio disco: si le pasa también en otro puerto, no te fíes de él."}
    if despues["estado"] == "riesgo":
        return {"vale": "ojo", "por": "Todo se ha escrito y leído bien y los daños que ya tenía no han aumentado. "
                                      "Úsalo solo para cosas que tengas también en otro sitio."}
    if despues["estado"] == "sin_datos":
        return {"vale": "ojo", "por": "Todo se ha escrito y leído bien, pero no se puede saber qué dice el propio disco."}
    return {"vale": "si", "por": "Todo se ha escrito y leído bien y no hay daños nuevos."}
