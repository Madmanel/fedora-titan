# Apps de SuiteKey adaptadas (RPM)

Scripts que copian las apps de `/run/media/manel/SuitKey/Sistema` (sin SteGo), las adaptan
al escritorio (tema claro/oscuro desde `~/.config/qt-shell/theme.json`, decoración nativa
de Wayfire, sin negritas, Adwaita Sans, datos en `~/.local/share/<app>`) y construyen 17 RPM:
`titan-suite-common` + 16 apps.

- Nombres visibles y lanzadores limpios: `music`, `radio`, `podcast`, `tube`, `agenda`,
  `mail`, `chat`, `git`, `torrent`, `visorstl`, `connorai`, `python`, `medianas`,
  `pdfparade`, `taskora` y `visor-imagenes`.
- **Visor de imágenes** sustituye a Fotos: usa el nombre y el icono del antiguo visor,
  es el predeterminado para todos los formatos de imagen y la app antigua se retira.
- Los diálogos estándar de Qt (mensajes, archivos, entrada, color) siguen el tema de Titan
  y se traducen al español; GTK/portal usan `titan-gtk-theme`.
- Los lanzadores quedan en `/usr/libexec/<app>`, las entradas en
  `/usr/share/applications/<app>.desktop` y los datos en `~/.local/share/<app>`.

## Reconstruir

```sh
./construir_todo.sh
sudo dnf reinstall -y --disablerepo='*' $(find /tmp/opencode/titan-suite-rpms -name '*.rpm')
./15_visor_predeterminado.sh
```

Dependencias: `python3-pyside6`, `python3-cryptography`, `python3-keyring`, `python3-mutagen`,
`python3-feedparser`, `python3-beautifulsoup4`, `python3-podcastparser`, `mpv-libs`,
`python3-jedi`, `python3-autopep8`, `python3-pyflakes`, `rb_libtorrent-python3`, `yt-dlp`.
Los RPM quedan en `/tmp/opencode/titan-suite-rpms/x86_64/`.
