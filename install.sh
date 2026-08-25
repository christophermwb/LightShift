#!/usr/bin/env bash
# Install LightShift for the current user.
#
# No virtualenv and no pip. PySide6 and Kirigami come from the distribution,
# and LightShift is pure Python, so this just drops a launcher and a desktop
# entry that run the checkout where it stands. Move or delete the checkout and
# the launcher stops working; run ./install.sh again after moving it.

set -euo pipefail

source_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
bin_dir="${XDG_BIN_HOME:-$HOME/.local/bin}"
app_dir="${XDG_DATA_HOME:-$HOME/.local/share}/applications"

python3 -c 'import PySide6' 2>/dev/null || {
    echo "PySide6 not found. On Arch/CachyOS:" >&2
    echo "  sudo pacman -S --needed pyside6 kirigami kirigami-addons breeze-icons" >&2
    exit 1
}

mkdir -p "$bin_dir" "$app_dir"

cat > "$bin_dir/lightshift" <<LAUNCHER
#!/usr/bin/env bash
cd "$source_dir" && exec python3 -m lightshift "\$@"
LAUNCHER
chmod +x "$bin_dir/lightshift"

sed "s|^Exec=.*|Exec=$bin_dir/lightshift|" \
    "$source_dir/data/org.kde.lightshift.desktop" \
    > "$app_dir/org.kde.lightshift.desktop"

command -v update-desktop-database >/dev/null && \
    update-desktop-database -q "$app_dir" 2>/dev/null || true

echo "Installed:"
echo "  $bin_dir/lightshift"
echo "  $app_dir/org.kde.lightshift.desktop"
case ":$PATH:" in
    *":$bin_dir:"*) echo "Run 'lightshift', or find it in the application launcher." ;;
    *) echo "Note: $bin_dir is not on your PATH; the launcher entry will still work." ;;
esac
