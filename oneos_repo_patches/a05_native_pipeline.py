"""Guest-only native CPU/GPU pipeline compatibility for the verified A05 donor."""

FEATURE_KEYS = (
    "android.hardware.vulkan.version",
    "android.hardware.vulkan.level",
    "android.hardware.vulkan.compute",
    "android.software.vulkan.deqp.level",
    "android.software.opengles.deqp.level",
    "android.hardware.opengles.aep",
)

# Only read the running host, before framework teardown. No invented CPU counts,
# GPU capabilities, cgroups, virtual GPU, or scheduler/thermal overrides.
HOST_CAPTURE = r'''# A05 native CPU/GPU pipeline: capture the actual host before its services stop.
ONEOS_A05_NATIVE_SF_GROUP=''
ONEOS_A05_NATIVE_GPU_FEATURES=''
case "${ONEOS_PROFILE:-}" in
    a05-f|a05-m)
        if [ -f /vendor/lib64/egl/libGLES_mali.so ] &&
           [ ! -e /sys/class/kgsl/kgsl-3d0/gpu_model ]; then
            if a05_snapshot=$(timeout 6 /system/bin/pm list features 2>/dev/null) &&
               printf '%s\n' "$a05_snapshot" | grep -qx 'feature:android.hardware.touchscreen' &&
               printf '%s\n' "$a05_snapshot" | grep -qE '^feature:reqGlEsVersion=0x[0-9a-fA-F]+$'; then
                ONEOS_A05_NATIVE_GPU_FEATURES=$(printf '%s\n' "$a05_snapshot" |
                    grep -E '^feature:(android\.hardware\.vulkan\.(version|level|compute)|android\.software\.(vulkan|opengles)\.deqp\.level|android\.hardware\.opengles\.aep)(=[0-9]+)?$')
                ONEOS_A05_NATIVE_GPU_FEATURES="verified
$ONEOS_A05_NATIVE_GPU_FEATURES"
            fi
            unset a05_snapshot
            a05_sf_pid=$(pidof surfaceflinger 2>/dev/null)
            case "$a05_sf_pid" in
                ''|*[!0-9]*) ;;
                *)
                    if [ "$(readlink /proc/$a05_sf_pid/exe 2>/dev/null)" = /system/bin/surfaceflinger ] &&
                       [ "$(readlink /proc/$a05_sf_pid/ns/mnt 2>/dev/null)" = "$INIT_NS" ]; then
                        a05_sf_group=$(cat /proc/$a05_sf_pid/cpuset 2>/dev/null)
                        for a05_task in /proc/$a05_sf_pid/task/*; do
                            case "$(cat "$a05_task/comm" 2>/dev/null)" in
                                RenderEngine|RenderEngineTh|RenderEngineThr)
                                    a05_render_group=$(cat "$a05_task/cpuset" 2>/dev/null)
                                    case "$a05_render_group" in
                                        /sf|/foreground|/top-app|/system-background) a05_sf_group=$a05_render_group; break ;;
                                    esac
                                    ;;
                            esac
                        done
                        case "$a05_sf_group" in
                            /sf|/foreground|/top-app|/system-background)
                                if [ -r "/dev/cpuset$a05_sf_group/cpus" ] &&
                                   [ -e "/dev/cpuset$a05_sf_group/tasks" ] &&
                                   grep -qE '^[0-9,-]+$' "/dev/cpuset$a05_sf_group/cpus"; then
                                    ONEOS_A05_NATIVE_SF_GROUP=${a05_sf_group#/}
                                fi
                                ;;
                        esac
                    fi
                    ;;
            esac
            echo "A05 native pipeline: current host SF cpuset=${ONEOS_A05_NATIVE_SF_GROUP:-unverified}"
            printf '%s\n' "$ONEOS_A05_NATIVE_GPU_FEATURES" | grep '^feature:' | sed 's/^/A05 native GPU: /'
        fi
        ;;
esac
export ONEOS_A05_NATIVE_SF_GROUP ONEOS_A05_NATIVE_GPU_FEATURES
'''

# The log specifically shows a missing SFAsyncThreadedPolicy. Add one valid
# JoinCgroup action using the host's *observed* existing SurfaceFlinger group.
# All other task profiles remain byte-for-byte unchanged. Never create cgroups.
TASK_PROFILE_FUNCTION = r'''a05_add_sf_task_profile() {
    local source="$1" dest="$2" group="$3"
    case "$group" in sf|foreground|top-app|system-background) ;; *) return 1 ;; esac
    # Require an unambiguous nonempty standard Profiles array.
    # Reject an existing definition and unusual layout rather than guessing.
    awk -v g="$group" '
        /"SFAsyncThreadedPolicy"/ {duplicate=1}
        # Track JSON container depth while ignoring quoted text. Only the
        # top-level Profiles member is a task profile array; aggregates have
        # their own nested Profiles arrays.
        {
            d=depth; quoted=0; escaped=0
            for (j=1;j<=length($0);j++) {
                c=substr($0,j,1)
                if (quoted) {
                    if (escaped) escaped=0
                    else if (c=="\\") escaped=1
                    else if (c=="\"") quoted=0
                } else if (c=="\"") quoted=1
                else if (c=="{" || c=="[") depth++
                else if (c=="}" || c=="]") depth--
            }
            if (quoted || depth<0) bad=1
        }
        d==1 && /^[[:space:]]*"Profiles"[[:space:]]*:[[:space:]]*\[[[:space:]]*$/ {
            candidates++; pending=1; print; next
        }
        pending {
            if ($0 !~ /^[[:space:]]*\{[[:space:]]*$/) bad=1
            print "    {"
            print "      \"Name\": \"SFAsyncThreadedPolicy\","
            print "      \"Actions\": [{\"Name\": \"JoinCgroup\", \"Params\": {\"Controller\": \"cpuset\", \"Path\": \"" g "\"}}]"
            print "    },"
            pending=0
        }
        {print}
        END {if (candidates!=1 || duplicate || bad || pending || depth!=0) exit 1}
    ' "$source" > "$dest"
}
'''

# Exact allowlist with anchored XML tags. Unknown or multiline target
# declarations abort the entire reconciliation before any overlay is mounted.
GRAPHICS_FEATURE_FUNCTIONS = r'''a05_graphics_feature_pattern='android[.]hardware[.]vulkan[.](version|level|compute)|android[.]software[.](vulkan|opengles)[.]deqp[.]level|android[.]hardware[.]opengles[.]aep'
a05_graphics_filter_xml() {
    awk -v keys="$a05_graphics_feature_pattern" '
        $0 ~ "(" keys ")" {
            if ($0 !~ "^[[:space:]]*<(feature|unavailable-feature)[[:space:]]+name=\"(" keys ")\"([[:space:]]+version=\"[0-9]+\")?[[:space:]]*/>[[:space:]]*$") bad=1
            else removed++
            next
        }
        {print}
        END {if (bad || !removed) exit 1}
    ' "$1" > "$2"
}
a05_graphics_feature_lines() {
    # PM reports features without a version as version 0. Refuse malformed
    # duplicates, values or unverified captures.
    printf '%s\n' "$ONEOS_A05_NATIVE_GPU_FEATURES" | awk -v keys="$a05_graphics_feature_pattern" '
        NR==1 {if ($0!="verified") bad=1; next}
        /^$/ {next}
        {
            line=$0; sub(/^feature:/,"",line)
            n=split(line,p,"="); k=p[1]; v=(n==1?0:p[2])
            if ($0 !~ /^feature:/ || k !~ "^(" keys ")$" || n>2 ||
                v !~ /^[0-9]+$/ || v>2147483647 || k in seen) {bad=1; next}
            seen[k]=v
        }
        END {
            if (NR<1 || bad) exit 1
            split("android.hardware.vulkan.version android.hardware.vulkan.level android.hardware.vulkan.compute android.software.vulkan.deqp.level android.software.opengles.deqp.level android.hardware.opengles.aep", all, " ")
            for (i=1;i<=6;i++) {
                k=all[i]
                if (k in seen) printf "    <feature name=\"%s\" version=\"%s\" />\n", k, seen[k]
                else printf "    <unavailable-feature name=\"%s\" />\n", k
            }
        }
    '
}
'''

PREPARE = r'''# Native A05 pipeline: repair a missing guest scheduler profile and advertise
# only the real host GPU's features to apps. Never replace vendor binaries.
case "${ONEOS_PROFILE:-}" in
    a05-f|a05-m)
        if [ -f "$ROOTFS/system/framework/vivo-services.jar" ] &&
           grep -Eq '^[[:space:]]*"image":[[:space:]]*"originos7-pd2609ma"' "$STAGE/.oneos_stage"; then
''' + TASK_PROFILE_FUNCTION + GRAPHICS_FEATURE_FUNCTIONS + r'''
            a05_native_work=$(mktemp -d "$STAGE/tmp/a05-native.XXXXXX")
            a05_sf_db="$ROOTFS/system/etc/task_profiles.json"
            if [ -n "$a05_native_work" ] &&
               debloat_real_dirs /system/etc &&
               [ -f "$a05_sf_db" ] && [ ! -L "$a05_sf_db" ] &&
               [ -n "$ONEOS_A05_NATIVE_SF_GROUP" ] &&
               [ -r "/dev/cpuset/$ONEOS_A05_NATIVE_SF_GROUP/cpus" ] &&
               [ -e "/dev/cpuset/$ONEOS_A05_NATIVE_SF_GROUP/tasks" ]; then
                a05_sf_exists=0
                for a05_db in "$a05_sf_db" "$ROOTFS"/system/etc/task_profiles/task_profiles_*.json /vendor/etc/task_profiles.json; do
                    [ -f "$a05_db" ] || continue
                    grep -q '"SFAsyncThreadedPolicy"' "$a05_db" && a05_sf_exists=1
                done
                if [ "$a05_sf_exists" = 0 ] &&
                   a05_add_sf_task_profile "$a05_sf_db" "$a05_native_work/task_profiles.json" "$ONEOS_A05_NATIVE_SF_GROUP" &&
                   chmod 644 "$a05_native_work/task_profiles.json" &&
                   "$BB" chcon "$(ls -Z "$a05_sf_db" | awk '{print $1}')" "$a05_native_work/task_profiles.json" &&
                   "$BB" mount --bind "$a05_native_work/task_profiles.json" "$a05_sf_db"; then
                    if cmp -s "$a05_sf_db" "$a05_native_work/task_profiles.json"; then
                        echo "A05 native CPU/GPU: SFAsyncThreadedPolicy -> $ONEOS_A05_NATIVE_SF_GROUP (real host cgroup)"
                    else
                        "$BB" umount -l "$a05_sf_db"
                    fi
                fi
            fi
            # The preceding hardware policy creates this guest-only file.
            # Reconcile existing donor feature versions first: SystemConfig
            # otherwise takes the maximum version from all declarations.
            a05_feature_xml="$ROOTFS/system/etc/permissions/oneos-a05-unavailable.xml"
            if [ -n "$a05_native_work" ] &&
               debloat_real_dirs /system/etc/permissions &&
               [ -f "$a05_feature_xml" ] && [ ! -L "$a05_feature_xml" ] &&
               a05_graphics_feature_lines > "$a05_native_work/feature-lines.xml"; then
                a05_plan="$a05_native_work/plan"
                : > "$a05_plan"; a05_n=0; a05_valid=1
                for a05_dir in /system/etc/permissions /system/etc/sysconfig \
                    /system/system_ext/etc/permissions /system/system_ext/etc/sysconfig \
                    /system_ext/etc/permissions /system_ext/etc/sysconfig \
                    /system/product/etc/permissions /system/product/etc/sysconfig \
                    /product/etc/permissions /product/etc/sysconfig \
                    /my_product/etc/permissions /my_product/etc/sysconfig; do
                    debloat_real_dirs "$a05_dir" || continue
                    for a05_xml in "$ROOTFS$a05_dir"/*.xml; do
                        [ -f "$a05_xml" ] || continue
                        [ "$a05_xml" != "$a05_feature_xml" ] || continue
                        grep -qE "$a05_graphics_feature_pattern" "$a05_xml" || continue
                        [ ! -L "$a05_xml" ] || { a05_valid=0; break; }
                        case "$a05_xml" in *[!a-zA-Z0-9._/+-]*) a05_valid=0; break ;; esac
                        a05_n=$((a05_n+1))
                        [ "$a05_n" -le 64 ] &&
                        a05_graphics_filter_xml "$a05_xml" "$a05_native_work/f$a05_n" &&
                        chmod 644 "$a05_native_work/f$a05_n" &&
                        "$BB" chcon "$(ls -Z "$a05_xml" | awk '{print $1}')" "$a05_native_work/f$a05_n" ||
                            { a05_valid=0; break; }
                        printf '%s %s\n' "$a05_n" "$a05_xml" >> "$a05_plan"
                    done
                    [ "$a05_valid" = 1 ] || break
                done
                if [ "$a05_valid" = 1 ] &&
                   [ "$(grep -c '^</permissions>$' "$a05_feature_xml")" = 1 ] &&
                   { sed '/^<\/permissions>$/d' "$a05_feature_xml"; cat "$a05_native_work/feature-lines.xml"; echo '</permissions>'; } > "$a05_native_work/features.xml" &&
                   chmod 644 "$a05_native_work/features.xml" &&
                   "$BB" chcon "$(ls -Z "$a05_feature_xml" | awk '{print $1}')" "$a05_native_work/features.xml"; then
                    a05_bound="$a05_native_work/bound"
                    : > "$a05_bound"
                    while read -r a05_i a05_xml; do
                        if "$BB" mount --bind "$a05_native_work/f$a05_i" "$a05_xml"; then
                            printf '%s\n' "$a05_xml" >> "$a05_bound"
                            cmp -s "$a05_xml" "$a05_native_work/f$a05_i" || { a05_valid=0; break; }
                        else
                            a05_valid=0; break
                        fi
                    done < "$a05_plan"
                    if [ "$a05_valid" = 1 ] &&
                       "$BB" mount --bind "$a05_native_work/features.xml" "$a05_feature_xml"; then
                        printf '%s\n' "$a05_feature_xml" >> "$a05_bound"
                        cmp -s "$a05_feature_xml" "$a05_native_work/features.xml" || a05_valid=0
                    else
                        a05_valid=0
                    fi
                    if [ "$a05_valid" = 1 ]; then
                        echo "A05 native GPU: synchronized $a05_n guest feature XMLs with real host Vulkan/OpenGL ES"
                    else
                        # No partially applied capabilities: rollback only
                        # our own individual bind layers, in reverse order.
                        sort -r "$a05_bound" | while read -r a05_xml; do "$BB" umount -l "$a05_xml"; done
                        echo "!!! A05 native GPU: feature bind failed; restored original guest XML"
                    fi
                else
                    echo "A05 native GPU: unrecognized donor feature XML; no graphics feature overlay"
                fi
            fi
        fi
        ;;
esac

'''
