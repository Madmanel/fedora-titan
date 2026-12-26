# Apps de SuiteKey adaptadas (RPM)

Scripts que copian las apps de `/run/media/manel/SuitKey/Sistema` (sin SteGo), las adaptan
al escritorio (tema claro/oscuro desde `~/.config/qt-shell/theme.json`, decoración nativa
de Wayfire, sin negritas, Adwaita Sans, datos en `~/.local/share/<app>`) y construyen sus RPM:
`suitekey-comun` + uno por app. Los paquetes se llaman como la app original (`musickey`,
`gitkey`…): sin la marca del escritorio y sin chocar con paquetes de Fedora. La lista está en `rutas.py`.

- Nombres visibles y lanzadores limpios: `music`, `radio`, `podcast`, `tube`, `agenda`,
  `mail`, `chat`, `git`, `torrent`, `visorstl`, `connorai`, `python`, `medianas`,
  `pdfparade`, `taskora` y `visor-imagenes`.
- **Visor de imágenes** sustituye a Fotos: usa el nombre y el icono del antiguo visor,
  es el predeterminado para todos los formatos de imagen y la app antigua se retira.
- Los diálogos estándar de Qt (mensajes, archivos, entrada, color) siguen el tema de Oliba
  y se traducen al español; GTK/portal usan `oliba-gtk-theme`.
- Los lanzadores quedan en `/usr/libexec/<app>`, las entradas en
  `/usr/share/applications/<app>.desktop` y los datos en `~/.local/share/<app>`.

- `sesion.py` (en `suitekey-comun`): cada app se abre una sola vez y cambia de claro a oscuro, y de
  acento, sin reiniciarla. `12c_sesion_y_textos.py` la conecta en cada app.
- `12d_normas_escritorio.py`: sin selectores de tema ni de estilo, e iconos propios (`iconos/`, dibujados por
  `iconos/generar.py`).
- `12e_medianas.py`: recompila una copia de MediaNAS que sigue el modo y el acento (`medianas_tema.rs`).
- `12f_estetica.py` y `estilo_comun.py`: títulos, botones, listas, casillas y barras como en el Centro de control
  y Archivos, y arreglos propios de cada app.
- `12g_pestanas.py` y `pestanas_suite.py`: pestañas estilo Chrome con el componente común del escritorio
  (`oliba_common.BarraPestanas`). Por eso los RPM exigen `oliba-desktop >= 1.3-27`.
- `12h_sin_marca.py` (y sus partes en `12e_medianas.py` y `16_connorai.py`): dentro de la ventana no se repite el
  logo, el nombre, el lema ni la versión de la app.
- `12i_musica_archivos.py`: Música abre los archivos y carpetas que se le pasan y declara los tipos de audio.
- `connorai_sobria.py` (lo aplica `16_connorai.py`): la conversación en una columna centrada, sin marco ni colores de más,
  y una sola caja de escritura con el proveedor y el modelo dentro.
- `12j_ventanas_compactas.py`: Radio en ventana compacta.
- `12k_pdfparade_memoria.py`: PdfParade ya no se descomprime en `/tmp` (en memoria) cada vez que se abre: sus bibliotecas van en
  `_internal`. Necesita `objcopy` (`binutils`).
- PdfParade y Taskora ya vienen compiladas: solo se adapta su lanzador. PdfParade toma el modo al abrirse.
- `connorai_sesiones.py` (lo aplica `16_connorai.py`): los avisos de Codex ya no cortan la respuesta, y los errores de
  Claude, ChatGPT y Gemini dicen qué hacer (límite de uso, sesión caducada, modelo sin uso gratuito).
- `connorai_cuentas.py` y `cuentas.py` (los aplica `16_connorai.py`): en Proveedores se entra, se cambia de cuenta y se
  cierra sesión en Claude y ChatGPT. La sesión es propia de ConnorAi (`Datos/Cuentas`), aparte de Claude Code y Codex.
- `connorai_proyectos.py`, `proyectos.py` y `proyectos_ui.py`: proyectos de ConnorAi, cada uno en su pestaña. Instrucciones, memoria y
  archivos comunes a varias conversaciones, que llegan a cualquier proveedor.
  Se eliminan desde Inicio, su pestaña o dentro: solo se borra lo de `Datos/Proyectos`; los chats se quedan o van a la Papelera.
- `connorai_limites.py`, `limites.py` y `limites_ui.py`: lo que queda en cada proveedor de ConnorAi (límites de Claude y
  ChatGPT, saldo de DeepSeek y OpenRouter, peticiones de Groq), con consultas oficiales que no gastan.
- `connorai_inicio.py` e `inicio_ui.py`: pestaña Inicio de ConnorAi. Desde ahí se abre un chat con su título o un proyecto; sin ninguna IA
  conectada, explica cómo empezar.
- `connorai_archivos.py` y `puente_mcp.py`: Claude y ChatGPT, entrando con la cuenta, usan las herramientas de
  archivos de ConnorAi, con sus mismos permisos y carpetas.
- `connorai_corrector.py` (lo aplica `16_connorai.py`): el corrector ortográfico común del escritorio (`oliba_corrector.py`) en
  lugar del suyo, que queda de reserva si el escritorio instalado es anterior.
- `instalar_ia.py`: descarga con un botón los programas oficiales de Claude y ChatGPT, con su propio instalador.
- `16_connorai.py` hace el RPM de ConnorAi con una copia adaptada; `Proyectos/ConnorAi` no se toca.

## Reconstruir

```sh
./construir_todo.sh
sudo dnf install ../../../fedora-titan-build/rpms-locales/*.rpm   # con oliba-desktop 1.3-27 o posterior
```

Dependencias: `python3-pyside6`, `python3-cryptography`, `python3-keyring`, `python3-mutagen`,
`python3-feedparser`, `python3-beautifulsoup4`, `python3-podcastparser`, `mpv-libs`,
`python3-jedi`, `python3-autopep8`, `python3-pyflakes`, `rb_libtorrent-python3`, `yt-dlp`.

Por defecto se construyen las apps elegidas para la ISO; otras: `SUITE_APPS="tube mail" ./construir_todo.sh`
(o `todas`). Los RPM quedan en `fedora-titan-build/rpms-locales/`, de donde los coge la ISO.
`15_visor_predeterminado.sh` solo hace falta si se instala `fotoskey`.

**MediaNAS (`medianas`)**: el programa lleva dentro las direcciones del NAS de casa, así que su RPM no se
publica. La sesión nunca va en el paquete: se lee de `~/.config/medianas-cliente`.
