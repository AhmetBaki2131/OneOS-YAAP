"""Preboot repair of stale generated OriginOS palette records, not user themes."""

# Android OverlayManagerSettings v4 persists a flat <overlays>/<item> table.
# Report d62f78: three obsolete SystemUI FRROs threw 2,273 missing-idmap
# reads; SystemUI then registered new neutral/accent/dynamic FRROs at boot.
# Only remove a stale generated registration before zygote caches it.
OVERLAY_REPAIR = r'''a05_repair_palette() (
    case "${ONEOS_PROFILE:-}" in a05-f|a05-m) ;; *) exit 0 ;; esac
    [ -f "$ROOTFS/system/framework/vivo-services.jar" ] || exit 0
    grep -Eq '^[[:space:]]*"image":[[:space:]]*"originos7-pd2609ma"[[:space:]]*,?[[:space:]]*$' "$STAGE/.oneos_stage" || exit 0
    a05_oc="$STAGE/data/resource-cache"
    a05_os="$STAGE/data/system"
    a05_db="$a05_os/overlays.xml"
    [ -s "$a05_db" ] && [ ! -L "$a05_db" ] || exit 0
    # Never bypass an unfinished AtomicFile transaction.
    for f in "$a05_db.bak" "$a05_db.new" "$a05_os/overlays-backup.xml"; do
        [ ! -e "$f" ] && [ ! -L "$f" ] || exit 0
    done
    # guest_prepare already refuses any mounted subtree in stage/data.
    # Check canonical paths and hard link count too before modifying a file.
    for d in "$STAGE" "$STAGE/data" "$a05_os" "$a05_oc" "$STAGE/tmp"; do
        [ -d "$d" ] && [ ! -L "$d" ] && [ "$(readlink -f "$d")" = "$d" ] || exit 0
    done
    [ "$(stat -c %u:%a "$STAGE/tmp" 2>/dev/null)" = 0:700 ] || exit 0
    [ "$(stat -c %h "$a05_db" 2>/dev/null)" = 1 ] || exit 0
    [ "$(stat -c %s "$a05_db")" -le 4194304 ] || exit 0
    command -v abx2xml >/dev/null 2>&1 && command -v xml2abx >/dev/null 2>&1 || exit 0
    a05_work=$($BB mktemp -d "$STAGE/tmp/a05-palette.XXXXXX") || exit 0
    a05_new=""
    trap 'rm -rf "$a05_work"; [ -z "$a05_new" ] || rm -f "$a05_new"' EXIT
    a05_format=$(head -c 3 "$a05_db")
    case "$a05_format" in
        ABX) timeout 8 abx2xml "$a05_db" "$a05_work/in.xml" >/dev/null 2>&1 || exit 0 ;;
        '<?x') cp "$a05_db" "$a05_work/in.xml" || exit 0 ;;
        *) exit 0 ;;
    esac
    # Fail closed for any other serializer/schema. Each candidate must be
    # the native theme engine's user-0, framework-targeted fabricated record,
    # and must point at the exact generated basename matching its overlayName.
    awk '
        function attr(s, k, r) {
            r="(^|[[:space:]])" k "=\"[^\"]*\""
            if (match(s,r)) return substr(s,RSTART,RLENGTH)
            return ""
        }
        function value(s,k, t) {
            t=attr(s,k)
            sub(/^[[:space:]]*/,"",t)
            sub(/^[^=]*="/,"",t); sub(/"$/,"",t)
            return t
        }
        /^[[:space:]]*$/ {next}
        /^[[:space:]]*<\?xml[^<>]*\?>[[:space:]]*$/ {if (root || closed) bad=1; next}
        /^[[:space:]]*<overlays[[:space:]]+version="4"[[:space:]]*>[[:space:]]*$/ {if (root || closed) bad=1; root=1; next}
        /^[[:space:]]*<\/overlays>[[:space:]]*$/ {if (!root || closed) bad=1; closed=1; next}
        /^[[:space:]]*<item[[:space:]]+[^<>]*\/>[[:space:]]*$/ {
            if (!root || closed) {bad=1; next}
            n=value($0,"overlayName"); p=value($0,"baseCodePath")
            if (value($0,"packageName")=="com.android.systemui" && value($0,"targetPackageName")=="android" &&
                value($0,"userId")=="0" && value($0,"fabricated")=="true" && value($0,"isStatic")=="false" &&
                n ~ /^(neutral|accent|dynamic)$/ &&
                p ~ ("^/data/resource-cache/com[.]android[.]systemui-" n "-[A-Za-z0-9_-]+[.]frro$")) {
                sub(/^\/data\/resource-cache\//,"",p)
                print NR,p
            }
            next
        }
        {bad=1}
        END {if (!root || !closed || bad) exit 1}
    ' "$a05_work/in.xml" > "$a05_work/candidates" || exit 0
    [ -s "$a05_work/candidates" ] || exit 0
    : > "$a05_work/drop"
    while read -r row frro; do
        idmap="data@resource-cache@$frro@idmap"
        # Do not touch the FRRO/image, only a broken registration. Existing
        # valid generated overlays and all non-SystemUI overlays stay intact.
        [ ! -L "$a05_oc/$frro" ] && [ ! -L "$a05_oc/$idmap" ] || continue
        if [ ! -s "$a05_oc/$frro" ] || [ ! -s "$a05_oc/$idmap" ]; then
            printf '%s\n' "$row" >> "$a05_work/drop"
        fi
    done < "$a05_work/candidates"
    [ -s "$a05_work/drop" ] || exit 0
    awk 'NR==FNR {drop[$1]=1;next} !(FNR in drop)' "$a05_work/drop" "$a05_work/in.xml" > "$a05_work/out.xml" || exit 0
    # Validate both input and filtered output with Android's real XML parser.
    timeout 8 xml2abx "$a05_work/in.xml" "$a05_work/in.abx" >/dev/null 2>&1 || exit 0
    timeout 8 xml2abx "$a05_work/out.xml" "$a05_work/out.abx" >/dev/null 2>&1 || exit 0
    [ -s "$a05_work/out.abx" ] || exit 0
    # Save the exact original in root-private staging; replace atomically on
    # the same filesystem with original ownership/mode. SELinux relabel is
    # applied to staged /data later by guest_prepare. Never change host files.
    cp -p "$a05_db" "$a05_work/original" || exit 0
    a05_new=$($BB mktemp "$a05_os/.oneos-palette.XXXXXX") || exit 0
    cp -p "$a05_work/original" "$a05_new" || exit 0
    if [ "$a05_format" = ABX ]; then
        cat "$a05_work/out.abx" > "$a05_new" || exit 0
    else
        cat "$a05_work/out.xml" > "$a05_new" || exit 0
    fi
    # Retain the backup in its unique root-only directory, not AtomicFile's
    # own .bak path. No stale backup is ever read as live settings.
    mv -f "$a05_new" "$a05_db" || exit 0
    a05_new=""
    echo "A05 OriginOS: removed $(wc -l < "$a05_work/drop") stale generated SystemUI palette registrations; existing theme settings retained"
    rm -f "$a05_work/in.xml" "$a05_work/in.abx" "$a05_work/out.xml" "$a05_work/out.abx" "$a05_work/candidates" "$a05_work/drop"
    trap - EXIT
)
a05_repair_palette || true

'''

def patch_prepare(source):
    anchor = "# One UI's side of the resource-cache bridge (bridges.sh): One UI's idmap2"
    if source.count(anchor) != 1 or OVERLAY_REPAIR in source:
        raise ValueError("A05 overlay policy anchor mismatch")
    return source.replace(anchor, OVERLAY_REPAIR + anchor, 1)
