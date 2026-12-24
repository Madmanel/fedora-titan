/* Motor VNC: libvncclient (LibVNCServer) sin ventana propia. Ver motor.h. */
#include "motor.h"
#include <poll.h>
#include <rfb/rfbclient.h>

static rfbClient *cl;
static bool sin_clave, clave_rechazada, conectado;
static char ultimo_error[512];
static int rx, ry, botones, resto_v, resto_h;

/* Un hilo solo: durante la conexión se leen aquí las respuestas de la ventana. */
static bool pedir_clave(bool con_usuario)
{
    bool usuario = !con_usuario || (con.usuario && *con.usuario), clave = con.clave && *con.clave;
    if (usuario && clave)
        return true;
    avisar("pide_clave %d", con_usuario);
    char *o;
    while ((o = esperar_orden())) {
        orden_de_datos(o);
        if (es(o, "clave"))
            return true;
    }
    sin_clave = true;
    return false;
}

static char *dar_clave(rfbClient *c)
{
    (void)c;
    return pedir_clave(false) ? strdup(con.clave) : NULL;
}

static rfbCredential *dar_credencial(rfbClient *c, int tipo)
{
    (void)c;
    rfbCredential *r = calloc(1, sizeof *r);
    if (!r)
        return NULL;
    if (tipo == rfbCredentialTypeUser) {
        if (!pedir_clave(true)) {
            free(r);
            return NULL;
        }
        r->userCredential.username = strdup(con.usuario ? con.usuario : "");
        r->userCredential.password = strdup(con.clave);
    }
    return r;               /* X509: sin autoridad propia; se usan las del sistema */
}

static rfbBool imagen_nueva(rfbClient *c)
{
    if (imagen)
        munmap(imagen, n_imagen);
    imagen = NULL;
    c->frameBuffer = crear_imagen(c->width, c->height);
    if (!c->frameBuffer)
        return FALSE;
    c->updateRect.x = c->updateRect.y = 0;
    c->updateRect.w = c->width;
    c->updateRect.h = c->height;
    if (!conectado) {
        conectado = true;
        avisar("conectado");
    }
    avisar_imagen(c->width, c->height);
    return TRUE;
}

static void cambio(rfbClient *c, int x, int y, int an, int al)
{
    (void)c;
    juntar_zona(x, y, an, al);
}

static void cuadro_listo(rfbClient *c)
{
    (void)c;
    soltar_zona(false);
}

static void texto_utf8(rfbClient *c, const char *t, int n)
{
    (void)c;
    if (con.portapapeles && n > 0 && n <= MAX_TEXTO)
        avisar_texto("texto", t, strnlen(t, (size_t)n));
}

static void texto_latin1(rfbClient *c, const char *t, int n)
{
    if (n <= 0 || n > MAX_TEXTO)
        return;
    char *u = malloc((size_t)n * 2), *p = u;
    if (!u)
        return;
    for (int i = 0; i < n; i++) {
        uint8_t b = (uint8_t)t[i];
        if (b < 128)
            *p++ = (char)b;
        else
            *p++ = (char)(0xC0 | b >> 6), *p++ = (char)(0x80 | (b & 63));
    }
    texto_utf8(c, u, (int)(p - u));
    free(u);
}

static void puntero(rfbClient *c, int px, int py, int an, int al, int bpp)
{
    if (bpp != 4 || an <= 0 || al <= 0 || an > 512 || al > 512 || !c->rcSource || !c->rcMask) {
        if (!an || !al)
            avisar("puntero 0");
        return;
    }
    size_t n = (size_t)an * (size_t)al;
    uint8_t *p = malloc(n * 4);
    if (!p)
        return;
    for (size_t i = 0; i < n; i++) {
        uint32_t v;
        memcpy(&v, c->rcSource + i * 4, 4);
        v = c->rcMask[i] ? v | 0xff000000u : 0;
        memcpy(p + i * 4, &v, 4);
    }
    char *b = a_base64(p, n * 4);
    if (b)
        avisar("puntero %d %d %d %d %s", an, al, px, py, b);
    free(b);
    free(p);
}

static void apuntar_error(const char *fmt, ...)
{
    va_list a;
    va_start(a, fmt);
    vsnprintf(ultimo_error, sizeof ultimo_error, fmt, a);
    va_end(a);
    fputs(ultimo_error, stderr);
    if (strcasestr(ultimo_error, "authentication fail") || strcasestr(ultimo_error, "password check failed") ||
        strcasestr(ultimo_error, "too many authentication"))
        clave_rechazada = true;
}

/* Código de tecla de Linux (evdev) al de VNC extendido: código XT, con 0x80 en las «extendidas». */
static uint32_t codigo_xt(int k)
{
    static const uint8_t ext[128] = {
        [96] = 0x9c, [97] = 0x9d, [98] = 0xb5, [99] = 0x54, [100] = 0xb8, [102] = 0xc7, [103] = 0xc8,
        [104] = 0xc9, [105] = 0xcb, [106] = 0xcd, [107] = 0xcf, [108] = 0xd0, [109] = 0xd1, [110] = 0xd2,
        [111] = 0xd3, [113] = 0xa0, [114] = 0xae, [115] = 0xb0, [117] = 0x59, [119] = 0xc6, [125] = 0xdb,
        [126] = 0xdc, [127] = 0xdd,
    };
    return k <= 0 || k >= 128 ? 0 : k <= 88 ? (uint32_t)k : ext[k];
}

static void clics(int *resto, int delta, int mas, int menos)
{
    *resto += delta;
    while (abs(*resto) >= 120) {
        int b = *resto > 0 ? mas : menos;
        SendPointerEvent(cl, rx, ry, botones | b);
        SendPointerEvent(cl, rx, ry, botones);
        *resto -= *resto > 0 ? 120 : -120;
    }
}

static void atender(const char *o)
{
    const char *a;
    int n[4] = { 0 };
    if ((a = es(o, "raton"))) {
        if (sscanf(a, "%d %d %d", &n[0], &n[1], &n[2]) == 3) {
            rx = n[0], ry = n[1];
            botones = n[2] & 7;         /* izquierdo, central y derecho coinciden con VNC */
            SendPointerEvent(cl, rx, ry, botones);
        }
    } else if ((a = es(o, "rueda"))) {
        if (sscanf(a, "%d %d %d %d", &n[0], &n[1], &n[2], &n[3]) == 4) {
            rx = n[0], ry = n[1];
            clics(&resto_v, n[2], rfbButton4Mask, rfbButton5Mask);
            clics(&resto_h, n[3], 1 << 5, 1 << 6);
        }
    } else if ((a = es(o, "tecla"))) {
        unsigned ks = 0;
        if (sscanf(a, "%d %u %d", &n[0], &ks, &n[1]) == 3) {
            uint32_t xt = codigo_xt(n[0]);
            if (!(xt && SendExtendedKeyEvent(cl, ks, xt, n[1] != 0)) && ks)
                SendKeyEvent(cl, ks, n[1] != 0);
        }
    } else if ((a = es(o, "texto"))) {
        if (!con.portapapeles)
            return;
        char *t = de_base64(a);
        int largo = (int)strlen(t);
        if (!SendClientCutTextUTF8(cl, t, largo)) {     /* servidor antiguo: solo Latin-1 */
            char *l = malloc((size_t)largo + 1), *p = l;
            for (const uint8_t *q = (uint8_t *)t; l && *q; q++) {
                if (*q < 128)
                    *p++ = (char)*q;
                else if ((*q == 0xC2 || *q == 0xC3) && q[1])
                    *p++ = (char)((*q & 3) << 6 | (q[1] & 63)), q++;
                else if (*q >= 0xC0)
                    *p++ = '?';
            }
            if (l)
                SendClientCutText(cl, l, (int)(p - l));
            free(l);
        }
        free(t);
    } else if ((a = es(o, "tamano"))) {
        if (sscanf(a, "%d %d", &n[0], &n[1]) == 2 && n[0] >= 200 && n[1] >= 200 && n[0] < 16384 && n[1] < 16384)
            SendExtDesktopSize(cl, (uint16_t)n[0], (uint16_t)n[1]);     /* no hace nada si no lo admite */
    } else if (es(o, "listo"))
        soltar_zona(true);
    else
        orden_de_datos(o);
}

int main(void)
{
    preparar_motor();
    rfbClientLog = rfbClientErr = apuntar_error;
    if (!leer_datos())
        return 1;
    cl = rfbGetClient(8, 3, 4);
    if (!cl)
        return 1;
    cl->format.redShift = 16;               /* como QImage.Format_RGB32 */
    cl->format.greenShift = 8;
    cl->format.blueShift = 0;
    cl->canHandleNewFBSize = TRUE;
    cl->connectTimeout = 12;
    cl->appData.useRemoteCursor = TRUE;
    cl->appData.encodingsString = "tight zrle ultra copyrect hextile zlib corre rre raw";
    cl->appData.compressLevel = 4;
    cl->appData.qualityLevel = 8;
    cl->MallocFrameBuffer = imagen_nueva;
    cl->GotFrameBufferUpdate = cambio;
    cl->FinishedFrameBufferUpdate = cuadro_listo;
    cl->GetPassword = dar_clave;
    cl->GetCredential = dar_credencial;
    cl->GotXCutText = texto_latin1;
    cl->GotXCutTextUTF8 = texto_utf8;
    cl->GotCursorShape = puntero;
    cl->serverHost = strdup(con.equipo);
    cl->serverPort = con.puerto ? con.puerto : 5900;

    if (!rfbInitClient(cl, NULL, NULL)) {   /* en caso de fallo ya libera cl */
        if (sin_clave)
            return 0;
        bool red = strcasestr(ultimo_error, "connect") || strcasestr(ultimo_error, "host");
        fallo(clave_rechazada ? "clave" : red ? "red" : "otro", ultimo_error);
        return 1;
    }
    for (;;) {
        struct pollfd p[2] = { { .fd = STDIN_FILENO, .events = POLLIN }, { .fd = cl->sock, .events = POLLIN } };
        if (!cl->buffered && poll(p, 2, -1) < 0 && errno != EINTR)
            break;
        if (p[0].revents) {
            if (!leer_ordenes())
                return 0;                   /* la ventana se ha cerrado */
            char *o;
            while ((o = orden_lista()))
                atender(o);
        }
        int hay = cl->buffered || p[1].revents ? WaitForMessage(cl, 0) : 0;
        if (hay < 0 || (hay && !HandleRFBServerMessage(cl)))
            break;
    }
    avisar("fin");
    return 0;
}
