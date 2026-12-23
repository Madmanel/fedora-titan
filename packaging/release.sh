#!/bin/bash
# Construye una versión de Fedora Titan, genera el repositorio dnf y la publica
# en el NAS (y en GitHub si hay remoto configurado).
#
# Uso: packaging/release.sh [VERSION] [--iso] [--nas] [--push]
#   VERSION  versión nueva (por defecto la de VERSION); p. ej. 1.2
#   --iso    construye también la ISO (necesita new-squashfs.img de remaster_root.sh)
#   --nas    copia RPM, repo, ISO y README a /mnt/nube/Fedora Titan
#   --push   hace commit, tag, push a origin y publica el repo en la rama gh-pages
set -euo pipefail

REPO_DIR=$(cd "$(dirname "$0")/.." && pwd)
TITAN_GITHUB_USER="${TITAN_GITHUB_USER:-Madmanel}"
TITAN_GITHUB_REPO="${TITAN_GITHUB_REPO:-fedora-titan}"
BUILD_DIR="${TITAN_BUILD_DIR:-$(dirname "$REPO_DIR")/fedora-titan-build}"
export TITAN_BUILD_DIR="$BUILD_DIR"
RELEASE="${TITAN_RELEASE:-1}"
DIST="$REPO_DIR/dist"
NAS_ROOT="${TITAN_NAS_ROOT:-/mnt/nube/Fedora Titan}"
ISO_NAME="Fedora-Titan-45-x86_64.iso"

if [ $# -ge 1 ] && [ "${1#--}" = "$1" ]; then
    VERSION="${1#v}"
    shift
else
    VERSION="$(cat "$REPO_DIR/VERSION")"
fi
DO_ISO=0; DO_NAS=0; DO_PUSH=0
for a in "$@"; do
    case "$a" in
        --iso) DO_ISO=1 ;;
        --nas) DO_NAS=1 ;;
        --push) DO_PUSH=1 ;;
        *) echo "Opción desconocida: $a" >&2; exit 1 ;;
    esac
done

echo "==> Fedora Titan $VERSION"
echo "$VERSION" > "$REPO_DIR/VERSION"

# 1. Payload y RPM ----------------------------------------------------------
python3 "$REPO_DIR/packaging/build_payload.py" >/dev/null
# Las rutas con espacios (p. ej. capturas de pantalla) van entre comillas para rpmbuild
find "$BUILD_DIR/payload" \( -type f -o -type l \) | sed "s|^$BUILD_DIR/payload||" \
    | grep -v '^/etc/sddm.conf.d/titan.conf$' | sort \
    | sed '/[[:space:]]/s/.*/"&"/' > "$BUILD_DIR/rpmbuild/SOURCES/files.list"

rpmbuild --define "_topdir $BUILD_DIR/rpmbuild" \
         --define "titan_version $VERSION" --define "titan_release $RELEASE" \
         --define "titan_build_dir $BUILD_DIR" \
         -bb "$REPO_DIR/packaging/titan-desktop.spec" > "$BUILD_DIR/rpmbuild.log" 2>&1
RPM=$(ls "$BUILD_DIR"/rpmbuild/RPMS/x86_64/titan-desktop-"$VERSION"-"$RELEASE".fc45.x86_64.rpm)
echo "    RPM: $RPM"

# 2. Repositorio dnf --------------------------------------------------------
rm -rf "$DIST/repo"
mkdir -p "$DIST/repo"
cp -f "$RPM" "$DIST/repo/"
createrepo_c "$DIST/repo" >/dev/null

REPO_URLS="${TITAN_REPO_URL:-https://${TITAN_GITHUB_USER}.github.io/${TITAN_GITHUB_REPO}/repo/}
file:///mnt/nube/Fedora%20Titan/repo"
if [ -n "${TITAN_GITHUB_USER:-}" ] && [ -n "${TITAN_GITHUB_REPO:-}" ]; then
    REPO_URLS="$REPO_URLS
        https://${TITAN_GITHUB_USER}.github.io/${TITAN_GITHUB_REPO}/repo/"
fi
cat > "$DIST/titan.repo" <<EOF
[titan]
name=Fedora Titan (escritorio)
baseurl=$REPO_URLS
enabled=1
gpgcheck=0
skip_if_unavailable=1
EOF
echo "    Repo dnf: $DIST/repo ($(ls "$DIST/repo"/*.rpm | wc -l) paquete/s)"

# 3. ISO (opcional) ---------------------------------------------------------
if [ "$DO_ISO" = 1 ]; then
    "$REPO_DIR/packaging/build_iso.sh" "$VERSION"
    ls -la "$BUILD_DIR/$ISO_NAME"
fi

# 4. NAS (opcional) ---------------------------------------------------------
if [ "$DO_NAS" = 1 ]; then
    if ! mountpoint -q /mnt/nube; then
        echo "ERROR: /mnt/nube no está montado" >&2; exit 1
    fi
    mkdir -p "$NAS_ROOT/repo"
    rsync -a --delete "$DIST/repo/" "$NAS_ROOT/repo/"
    cp -f "$RPM" "$NAS_ROOT/"
    cp -f "$DIST/titan.repo" "$NAS_ROOT/"
    if [ "$DO_ISO" = 1 ]; then
        cp -f "$BUILD_DIR/$ISO_NAME" "$NAS_ROOT/"
        ( cd "$BUILD_DIR" && sha256sum "$ISO_NAME" > "$NAS_ROOT/$ISO_NAME.sha256" )
    fi
    if [ -f "$REPO_DIR/packaging/INSTALAR.txt" ]; then
        cp -f "$REPO_DIR/packaging/INSTALAR.txt" "$NAS_ROOT/LEEME.txt"
    fi
    echo "    Publicado en NAS: $NAS_ROOT"
fi

# 5. Git / GitHub (opcional) ------------------------------------------------
if [ "$DO_PUSH" = 1 ]; then
    cd "$REPO_DIR"
    git add -A
    if ! git diff --cached --quiet; then
        git commit -q -m "Fedora Titan $VERSION"
    fi
    if git rev-parse --verify "refs/tags/v$VERSION" >/dev/null 2>&1; then
        git tag -f "v$VERSION"
    else
        git tag "v$VERSION"
    fi
    if git remote get-url origin >/dev/null 2>&1; then
        git push origin HEAD --tags
        # Publicar el repositorio dnf en la rama gh-pages (GitHub Pages)
        TMP=$(mktemp -d)
        if git fetch -q origin gh-pages 2>/dev/null; then
            git worktree add -q "$TMP" gh-pages 2>/dev/null || git worktree add -q -B gh-pages "$TMP" origin/gh-pages
        else
            git worktree add -q --orphan -b gh-pages "$TMP" 2>/dev/null || true
        fi
        if [ -d "$TMP" ]; then
            rm -rf "$TMP/repo" "$TMP/index.html"
            mkdir -p "$TMP/repo"
            cp -a "$DIST/repo/." "$TMP/repo/"
            cp -a "$DIST/titan.repo" "$TMP/titan.repo"
            printf '<!doctype html><meta charset="utf-8"><title>Fedora Titan</title><h1>Fedora Titan</h1><p>Repositorio dnf: <a href="repo/">repo/</a></p>\n' > "$TMP/index.html"
            ( cd "$TMP" && git add -A && git commit -q -m "Repo dnf Fedora Titan $VERSION" || true && git push -q -f origin gh-pages )
            git worktree remove --force "$TMP" 2>/dev/null || rm -rf "$TMP"
        fi
    else
        echo "    Aviso: no hay remoto 'origin'; solo commit y tag locales"
    fi
    echo "    Git: $(git log --oneline -1)"
fi

echo "==> Listo Fedora Titan $VERSION"
