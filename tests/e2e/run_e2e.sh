#!/bin/sh
# Prepare a Chrome profile + fake %APPDATA%, then run the E2E test (Linux, google-chrome required).
set -e
HERE=$(cd "$(dirname "$0")" && pwd); ROOT=$(cd "$HERE/../.." && pwd)
W=$(mktemp -d /tmp/bfi-e2e.XXXX)
PY=${PYTHON:-python3}
$PY -c "import sys; sys.path.insert(0,'$ROOT/tests'); from conftest import make_tree; make_tree('$W/appdata')" 2>/dev/null || \
  $PY - <<PYEOF
import sys, types; sys.modules['pytest'] = types.SimpleNamespace(fixture=lambda f: f)
sys.path.insert(0, '$ROOT/tests'); from conftest import make_tree; make_tree('$W/appdata')
PYEOF
mkdir -p "$W/profile/NativeMessagingHosts"
cat > "$W/run_host.sh" <<SH
#!/bin/sh
export BFI_STUDIO_DIR=$W/appdata/BambuStudio BFI_DATA_DIR=$W/data
exec python3 -B $ROOT/host/bambu_host.py "\$@"
SH
chmod +x "$W/run_host.sh"
printf '{"name":"com.bapt.bambu_filament_injector","description":"e2e","path":"%s","type":"stdio","allowed_origins":["chrome-extension://lffegheepcpkmcjjidmgldlhdajpalcm/"]}' "$W/run_host.sh" > "$W/profile/NativeMessagingHosts/com.bapt.bambu_filament_injector.json"
node "$HERE/chrome_e2e.mjs" "$W/profile" "$W/appdata/BambuStudio"
