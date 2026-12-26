"""Qué hardware tiene el equipo, qué driver lleva cada cosa y qué le falta. Sin Qt y sin permisos.

Solo lee /sys, los nombres de hwdata y la base de datos de paquetes: no deja nada en marcha.
Vale para Fedora y para Debian: lo que cambia (nombres de paquetes y driver de NVIDIA) lo pone «elegir»."""
import functools
import glob
import json
import os
import re
import subprocess

RAIZ = "/"                                  # las pruebas ponen aquí un /sys de mentira
REINICIAR = "run/oliba-hardware-reiniciar"  # lo deja el ayudante; al reiniciar desaparece solo
AYUDANTE = "/usr/libexec/oliba-hardware-helper"

NVIDIA, BROADCOM = "10de", "14e4"
# Tarjetas que lleva el driver «wl» de Broadcom (lista de su README)
WL = {0x4311, 0x4312, 0x4313, 0x4315, 0x4727, 0x4328, 0x4329, 0x432a, 0x432b, 0x432c, 0x432d, 0x4331, 0x4353,
      0x4357, 0x4358, 0x4359, 0x4365, 0x43a0, 0x43b1}
MARCAS = {"8086": "Intel", "8087": "Intel", "10de": "NVIDIA", "1002": "AMD", "1022": "AMD", "14e4": "Broadcom",
          "10ec": "Realtek", "0bda": "Realtek", "168c": "Qualcomm Atheros", "17cb": "Qualcomm", "14c3": "MediaTek",
          "0e8d": "MediaTek", "1af4": "Virtio", "11ab": "Marvell", "1969": "Qualcomm Atheros"}
# Firmware de Fedora que necesita cada driver (comienzo del nombre del driver)
FIRMWARE = (
    ("iwlwifi", ("iwlwifi-mvm-firmware", "iwlwifi-mld-firmware", "iwlwifi-dvm-firmware")),
    ("iwl3945", ("iwlegacy-firmware",)), ("iwl4965", ("iwlegacy-firmware",)),
    ("ath9k_htc", ("atheros-firmware",)), ("ath10k", ("atheros-firmware",)), ("ath11k", ("atheros-firmware",)),
    ("ath12k", ("atheros-firmware",)), ("brcmfmac", ("brcmfmac-firmware",)), ("mt7", ("mt7xxx-firmware",)),
    ("rtw88", ("realtek-firmware",)), ("rtw89", ("realtek-firmware",)), ("rtl8", ("realtek-firmware",)),
    ("amdgpu", ("amd-gpu-firmware",)), ("radeon", ("amd-gpu-firmware",)), ("i915", ("intel-gpu-firmware",)),
    ("xe", ("intel-gpu-firmware",)), ("nouveau", ("nvidia-gpu-firmware",)),
    ("sof-audio-pci", ("alsa-sof-firmware",)),
)
FIRMWARE_BLUETOOTH = {"8087": "iwlbluetooth-firmware", "0bda": "realtek-firmware", "0e8d": "mt7xxx-firmware"}
FEDORA = FIRMWARE, FIRMWARE_BLUETOOTH, ("akmod-nvidia", "akmod-nvidia-580xx"), "akmod-wl"

# En Debian cada paquete de firmware abarca más
FIRMWARE_DEBIAN = (
    ("iwl", ("firmware-iwlwifi",)), ("ath9k_htc", ("firmware-ath9k-htc",)), ("ath10k", ("firmware-atheros",)),
    ("ath11k", ("firmware-atheros",)), ("ath12k", ("firmware-atheros",)), ("brcmfmac", ("firmware-brcm80211",)),
    ("brcmsmac", ("firmware-brcm80211",)), ("mt7", ("firmware-mediatek",)), ("rtw88", ("firmware-realtek",)),
    ("rtw89", ("firmware-realtek",)), ("rtl8", ("firmware-realtek",)), ("amdgpu", ("firmware-amd-graphics",)),
    ("radeon", ("firmware-amd-graphics",)), ("i915", ("firmware-intel-graphics",)),
    ("xe", ("firmware-intel-graphics",)), ("nouveau", ("firmware-nvidia-graphics",)),
    ("sof-audio-pci", ("firmware-sof-signed",)),
)
BLUETOOTH_DEBIAN = {"8087": "firmware-iwlwifi", "0bda": "firmware-realtek", "0e8d": "firmware-mediatek"}
EN_DEBIAN = FIRMWARE_DEBIAN, BLUETOOTH_DEBIAN, ("nvidia-driver",), "broadcom-sta-dkms"
# Clases PCI que sin driver son un problema (el resto suele no necesitarlo)
CLASES = {"01": ("disco", "Disco"), "02": ("red", "Red por cable"), "03": ("grafica", "Gráfica"),
          "04": ("sonido", "Sonido")}


def elegir(debian):
    """Pone los nombres de paquetes de la distribución."""
    global DEBIAN, FIRMWARE, FIRMWARE_BLUETOOTH, OFICIAL_NVIDIA, OFICIAL_WL, PAQUETES, OFICIALES
    DEBIAN = debian
    FIRMWARE, FIRMWARE_BLUETOOTH, OFICIAL_NVIDIA, OFICIAL_WL = EN_DEBIAN if debian else FEDORA
    PAQUETES = sorted({p for _, ps in FIRMWARE for p in ps} | set(FIRMWARE_BLUETOOTH.values()))
    OFICIALES = (*OFICIAL_NVIDIA, OFICIAL_WL)


elegir(os.path.exists("/usr/libexec/oliba-apt-helper"))


def ruta(*p):
    return os.path.join(RAIZ, *p)


def leer(*p):
    try:
        with open(ruta(*p), encoding="utf-8", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def orden(*args, espera=20):
    """Salida de una orden, aunque acabe mal; vacía si no existe o se cuelga."""
    # En Debian, modprobe está donde un usuario normal no busca
    camino = os.environ.get("PATH", "/usr/bin") + ":/usr/sbin"
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=espera, stdin=subprocess.DEVNULL,
                              env=dict(os.environ, LC_ALL="C", PATH=camino)).stdout
    except (OSError, subprocess.SubprocessError):
        return ""


def instalados(paquetes):
    """Los que están instalados. Si no se puede saber, None: no se puede decir que falte nada."""
    if DEBIAN:                               # se pregunta también por dpkg, que está siempre: así hay respuesta
        out = orden("dpkg-query", "-W", "-f", "${db:Status-Status} ${Package}\n", "dpkg", *paquetes)
        return {x[10:] for x in out.split("\n") if x.startswith("installed ")} - {"dpkg"} if out.strip() else None
    out = orden("rpm", "-q", "--qf", "%{NAME}\n", *paquetes)
    return {x for x in out.split("\n") if x in paquetes} if out.strip() else None


def candidato(modalias):
    """El driver que Linux tiene para un dispositivo, aunque no esté puesto."""
    return (orden("modprobe", "--resolve-alias", modalias).split() or [""])[0] if modalias else ""


@functools.lru_cache(maxsize=1)
def arranque_seguro():
    try:
        with open(glob.glob(ruta("sys/firmware/efi/efivars/SecureBoot-*"))[0], "rb") as fh:
            return fh.read()[4:5] == b"\x01"
    except (IndexError, OSError):
        return False


def en_vivo():
    return "rd.live.image" in leer("proc/cmdline").split()


# ------------------------------------------------------------------ nombres

def nombres(ids):
    """{(marca, modelo): nombre} de hwdata, en una sola pasada."""
    out, marca = {}, ""
    marcas = {m for m, _ in ids}
    try:
        with open(ruta("usr/share/hwdata/pci.ids"), encoding="utf-8", errors="replace") as fh:
            for ln in fh:
                if ln[0] not in "\t#\n":
                    if ln.startswith("C 00"):
                        break
                    marca = ln[:4] if ln[:4] in marcas else ""
                    if marca:
                        out[marca, ""] = ln[4:].strip()
                elif marca and ln[0] == "\t" and ln[1] != "\t" and (marca, ln[1:5]) in ids:
                    out[marca, ln[1:5]] = ln[5:].strip()
    except OSError:
        pass
    return out


def bonito(marca, modelo, tabla, grafica=False):
    m = MARCAS.get(marca) or re.sub(r"[ ,]+(Inc|Corp|Corporation|Co|Ltd|Limited|Technology|Technologies|Semiconductor)"
                                    r"\b.*", "", re.sub(r"\s*\[.*", "", tabla.get((marca, ""), "")))
    n = tabla.get((marca, modelo), "")
    entre = re.search(r"\[(.+)\]\s*$", n)
    if grafica and entre:                    # «AD107M [GeForce RTX 4060 Max-Q / Mobile]»: lo comercial
        n = entre.group(1)
    n = re.sub(r"\s+(Wireless )?Network (Adapter|Connection)$", "", n)
    n = n or f"Modelo {marca}:{modelo}"
    return n if not m or n.lower().startswith(m.lower()) else f"{m} {n}"


# ------------------------------------------------------------------ dispositivos

def rama_nvidia(modelo):
    """El driver oficial que le toca. Los anteriores a la 495 (Kepler, Fermi) no tienen GBM y dejarían
    a Wayfire sin arrancar: para esas gráficas no se ofrece."""
    n = int(modelo, 16)
    if DEBIAN:                               # un solo driver, el 550: sin las RTX 50, que son posteriores
        return "nvidia" if 0x1340 <= n <= 0x28f8 else ""
    return "nvidia" if n >= 0x1e00 else "nvidia-580xx" if n >= 0x1340 else ""


def _driver(d):
    return os.path.basename(os.path.realpath(os.path.join(d, "driver"))) \
        if os.path.exists(os.path.join(d, "driver")) else ""


def _inalambricas():
    """Dónde cuelga cada Wi-Fi que ya funciona."""
    return [os.path.realpath(p) for p in glob.glob(ruta("sys/class/net/*")) if os.path.exists(p + "/phy80211")]


def firmware_de(driver):
    return next((ps for ini, ps in FIRMWARE if driver.startswith(ini)), ()) if driver else ()


def listar():
    """Una entrada por dispositivo: tipo, titulo, nombre, driver, estado, detalle, accion e id.

    estado: bien, falta (no funciona o le falta algo), mejor (va, pero hay un driver que rinde más),
    reiniciar, clave (Arranque seguro no deja cargarlo) o sin (Linux no tiene driver)."""
    crudos, vistos = [], set()
    for d in sorted(glob.glob(ruta("sys/bus/pci/devices/*"))):
        clase = leer(d, "class")[2:]
        tipo = CLASES.get(clase[:2])
        sitio, funcion = os.path.basename(d).rsplit(".", 1)
        if not tipo or (clase[:2] == "03" and funcion != "0"):     # las Intel viejas repiten la gráfica
            continue
        if clase[:2] == "03":
            vistos.add(sitio)
        if clase[:4] == "0280":
            tipo = ("wifi", "Wi-Fi")
        crudos.append((d, sitio, tipo, leer(d, "vendor")[2:], leer(d, "device")[2:]))
    # El sonido que va por el cable de la pantalla no es una tarjeta de sonido aparte
    crudos = [c for c in crudos if not (c[2][0] == "sonido" and c[1] in vistos)]
    tabla = nombres({c[3:5] for c in crudos})
    paquetes = instalados([*PAQUETES, *OFICIALES])
    aire = _inalambricas()
    pendiente = os.path.exists(ruta(REINICIAR))

    out = []
    for d, _sitio, (tipo, titulo), marca, modelo in crudos:
        driver = _driver(d)
        va = bool(driver)
        if tipo == "wifi":
            va = va and any(a.startswith(os.path.realpath(d) + "/") for a in aire)
        x = _mirar(tipo, marca, modelo, leer(d, "modalias"), driver, va, paquetes, pendiente)
        if tipo == "disco" and x["estado"] == "bien":
            continue                         # los discos se ven en Particiones: aquí solo si fallan
        out.append(dict(x, tipo=tipo, titulo=titulo, id=f"{marca}:{modelo}",
                        nombre=bonito(marca, modelo, tabla, tipo == "grafica")))
    out += _usb(paquetes, aire)
    for c in sorted(glob.glob(ruta("sys/class/video4linux/*"))):
        nombre = leer(c, "name").split(":")[0].strip()
        if leer(c, "index") == "0" and nombre:
            out.append(dict(tipo="camara", titulo="Cámara", nombre=nombre, id=nombre,
                            driver=_driver(os.path.join(c, "device")), estado="bien", detalle="", accion=""))
    orden_tipos = ("grafica", "wifi", "red", "bluetooth", "sonido", "camara", "disco")
    return sorted(out, key=lambda x: orden_tipos.index(x["tipo"]))


def _mirar(tipo, marca, modelo, modalias, driver, va, paquetes, pendiente):
    posible = driver or candidato(modalias)

    def res(estado, detalle="", accion=""):
        return dict(estado=estado, detalle=detalle, accion=accion, driver=driver, posible=posible)

    def oficial(paquete, modulo):
        """Con el driver de fuera ya instalado: por qué no está puesto todavía."""
        if driver == modulo and va:
            return res("bien")
        if pendiente:
            return res("reiniciar", "El driver ya está instalado. Reinicia para empezar a usarlo.")
        if arranque_seguro():
            return res("clave", "El driver está instalado, pero el Arranque seguro no lo deja cargar hasta que "
                                "apruebes su clave.", "clave")
        return res("falta", "El driver está instalado, pero no ha podido cargarse. Vuelve a prepararlo.", paquete)

    puesto = paquetes or set()
    if tipo == "grafica" and marca == NVIDIA:
        rama = rama_nvidia(modelo)
        if puesto & set(OFICIAL_NVIDIA):
            return oficial("nvidia", "nvidia")
        if rama and paquetes is not None:
            return res("mejor" if va else "falta",
                       "Funciona con el driver libre. El oficial de NVIDIA rinde más en juegos y vídeo."
                       if va else "Necesita el driver oficial de NVIDIA.", "nvidia")
    if tipo == "wifi" and marca == BROADCOM and int(modelo, 16) in WL and paquetes is not None:
        if OFICIAL_WL in puesto:
            return oficial("broadcom", "wl")
        if not va:
            return res("falta", "Necesita el driver de Broadcom para funcionar.", "broadcom")
    fw = firmware_de(posible)
    # iwlwifi reparte el firmware en tres paquetes y cada tarjeta usa uno: solo cuenta si no funciona
    if fw and paquetes is not None and (not puesto & set(fw) or (not va and not set(fw) <= puesto)):
        return res("falta", "Le falta su firmware para funcionar bien." if va else
                   "Le falta su firmware para funcionar.", "firmware")
    if va:
        return res("bien")
    if not posible:
        return res("sin", "Linux todavía no tiene driver para este modelo.")
    return res("falta", "Linux tiene su driver, pero no ha podido ponerla en marcha.")


def _usb(paquetes, aire):
    """Bluetooth y Wi-Fi por USB."""
    out, hechos = [], set()
    for i in sorted(glob.glob(ruta("sys/bus/usb/devices/*:*"))):
        padre = i.rsplit(":", 1)[0]
        marca, modelo, producto = (leer(padre, f) for f in ("idVendor", "idProduct", "product"))
        clase = leer(i, "bInterfaceClass") + leer(i, "bInterfaceSubClass") + leer(i, "bInterfaceProtocol")
        driver = _driver(i)
        real = os.path.realpath(i)
        wifi = any(a.startswith(real + "/") for a in aire)
        bt = clase == "e00101"
        if padre + str(bt) in hechos or not (bt or wifi or (
                not driver and re.search(r"wi-?fi|wlan|wireless.*(adapter|lan|nic)|802\.11", producto, re.I))):
            continue
        hechos.add(padre + str(bt))
        m = MARCAS.get(marca, "")
        nombre = producto or ("Bluetooth" if bt and m else f"Modelo {marca}:{modelo}")
        if m and not nombre.lower().startswith(m.lower()):
            nombre = f"{m} {nombre}"
        if bt:
            va = bool(driver)
            fw = FIRMWARE_BLUETOOTH.get(marca)
            falta = fw and paquetes is not None and fw not in paquetes
            x = dict(estado="falta", detalle="Le falta su firmware para funcionar.", accion="firmware") if falta \
                else dict(estado="bien" if va else "sin", accion="",
                          detalle="" if va else "Linux todavía no tiene driver para este modelo.")
            x["driver"] = driver
        else:
            x = _mirar("wifi", marca, modelo, leer(i, "modalias"), driver, wifi, paquetes, False)
        out.append(dict(x, tipo="bluetooth" if bt else "wifi", titulo="Bluetooth" if bt else "Wi-Fi",
                        nombre=nombre, id=f"usb:{marca}:{modelo}"))
    return out


def firmware_que_falta(lista=None):
    """Paquetes de firmware que hay que instalar para lo que hay en el equipo."""
    paquetes = instalados([*PAQUETES, *OFICIALES]) or set()
    out = set()
    for x in lista if lista is not None else listar():
        if x["accion"] != "firmware":
            continue
        if x["tipo"] == "bluetooth":
            out.add(FIRMWARE_BLUETOOTH[x["id"].split(":")[1]])
        else:
            out.update(firmware_de(x["posible"]))
    return sorted(out - paquetes)


# ------------------------------------------------------------------ firmware de la placa y los accesorios

PROBLEMAS = {"require-ac-power": "Conecta el cargador para poder actualizarlo.",
             "system-power-too-low": "Carga la batería para poder actualizarlo.",
             "power-too-low": "Su batería está muy baja. Cárgalo para poder actualizarlo.",
             "lid-is-closed": "Abre la tapa del portátil para poder actualizarlo.",
             "update-pending": "Ya está preparado. Se instalará al reiniciar."}


def leer_firmware(texto):
    """De la salida de «fwupdmgr get-updates --json» a [{id, nombre, de, a, reiniciar, problema}]."""
    try:                                     # puede llevar avisos delante o detrás
        datos = json.JSONDecoder().raw_decode(texto[max(texto.find("{"), 0):])[0].get("Devices") or []
    except ValueError:
        return []
    out = []
    for d in datos:
        nuevas = d.get("Releases") or []
        if not nuevas or not re.fullmatch(r"[0-9a-f]{40}", d.get("DeviceId") or ""):
            continue
        nombre, marca = d.get("Name") or "Dispositivo", d.get("Vendor") or ""
        problemas = d.get("Problems") or []
        out.append(dict(id=d["DeviceId"], nombre=nombre if nombre.startswith(marca) else f"{marca} {nombre}",
                        de=d.get("Version") or "", a=nuevas[0].get("Version") or "",
                        reiniciar=bool({"needs-reboot", "needs-shutdown"} & set(d.get("Flags") or [])),
                        problema=next((PROBLEMAS.get(p, "Ahora mismo no se puede actualizar.") for p in problemas),
                                      "")))
    return out


def buscar_firmware():
    """Lista de novedades, o None si no se ha podido mirar. fwupd se despierta para esto y se duerme solo."""
    orden("fwupdmgr", "refresh", espera=120)
    texto = orden("fwupdmgr", "get-updates", "--json", espera=120)
    return leer_firmware(texto) if '"Devices"' in texto else None


# ------------------------------------------------------------------ aviso al entrar en la sesión

def avisar():
    """Una notificación por cada cosa que no funciona y tiene arreglo, una sola vez. Y termina."""
    if en_vivo():
        return
    marca = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"),
                         "oliba", "hardware-avisado")
    try:
        with open(marca, encoding="utf-8") as fh:
            antes = set(fh.read().split("\n")) - {""}
    except OSError:
        antes = set()
    # Lo que ya funciona se olvida: si vuelve a fallar, vuelve a avisar
    ahora = {x["id"]: x for x in listar() if x["estado"] in ("falta", "clave") and x["accion"]}
    nuevos = [x for i, x in ahora.items() if i not in antes]
    if set(ahora) != antes:
        try:
            os.makedirs(os.path.dirname(marca), exist_ok=True)
            with open(marca, "w", encoding="utf-8") as fh:
                fh.write("\n".join(sorted(ahora)))
        except OSError:
            return                           # sin poder apuntarlo avisaría en cada inicio
    for x in nuevos:
        orden("notify-send", "-a", "Centro de control", "-i", "oliba-control", f"{x['titulo']}: {x['nombre']}",
              x["detalle"] + " Se arregla en Centro de control, Hardware.")


if __name__ == "__main__":
    avisar()
