"""Read the staged donor's real platform evidence; never use the ROM name as a GPU guess."""

# The guest's vendor is the host vendor, so inspect only safe system prop files.
# No source from the actual /vendor, /odm, device nodes or host /system is used.
# Conflicting facts are explicitly "mixed"; absent ones are "unknown".
DONOR_SCAN = r'''    A05_DONOR_SCAN=0
    A05_DONOR_CPU=unknown; A05_DONOR_GPU=unknown; A05_DONOR_IMAGE=unknown
    A05_DONOR_OPLUS=0; A05_DONOR_VIVO=0; A05_DONOR_RETRY=0
    A05_HOST_GPU=unknown
    case "${ONEOS_PROFILE:-}" in
        a05-f|a05-m)
            A05_DONOR_SCAN=1
            a05_root=$(readlink -f "$ROOTFS" 2>/dev/null)
            # Only allow the canonical staged tree. Refuse absolute links that
            # resolve into One UI, including system/system_ext -> /system_ext.
            a05_guest_file() {
                [ -n "$a05_root" ] && [ "$a05_root" != / ] || return 1
                [ -f "$ROOTFS/$1" ] || return 1
                local path
                path=$(readlink -f "$ROOTFS/$1" 2>/dev/null)
                case "$path" in "$a05_root"/*) [ -f "$path" ] ;; *) return 1 ;; esac
            }
            a05_donor_props() {
                for f in system/build.prop system/etc/build.prop \
                         system/system_ext/etc/build.prop system_ext/etc/build.prop \
                         system/product/etc/build.prop product/etc/build.prop \
                         system/mi_ext/etc/build.prop mi_ext/etc/build.prop \
                         my_product/build.prop my_product/etc/build.prop; do
                    a05_guest_file "$f" && head -c 262144 "$ROOTFS/$f" && printf '\n'
                done
            }
            a05_detected=$(a05_donor_props | awk '
                function cpu(v) {
                    if (v ~ /^(qcom|qti|qualcomm|snapdragon|sm[0-9]+|sdm[0-9]+|msm[0-9]+|apq[0-9]+|kalama|pineapple|sun|taro|kona|lahaina|bengal|holi|parrot|volcano)([^a-z0-9]|$)/) return "qualcomm"
                    if (v ~ /^(mediatek|mtk|mt[0-9]+|dimensity|helio)([^a-z]|$)/ || v ~ /^mt[0-9]+[a-z0-9]*$/) return "mediatek"
                    if (v ~ /^(exynos|s5e[0-9]+|universal[0-9]+)([^a-z0-9]|$)/) return "exynos"
                    if (v ~ /^(tensor|gs[0-9]+|zuma|zumapro|gs101|gs201)([^a-z0-9]|$)/) return "tensor"
                    if (v ~ /^(xring|xr[0-9]+)([^a-z0-9]|$)/) return "xring"
                    if (v ~ /^(unisoc|spreadtrum|ums[0-9]+|sc[0-9]+)([^a-z0-9]|$)/) return "unisoc"
                    if (v ~ /^(kirin|hisilicon)([^a-z]|$)/) return "kirin"
                    return ""
                }
                function gpu(v) {
                    if (v ~ /(^|[^a-z])adreno([^a-z]|$)/ || v ~ /^qcom$/) return "adreno"
                    if (v ~ /(^|[^a-z])mali([^a-z]|$)/ || v ~ /(^|[^a-z])immortalis([^a-z]|$)/) return "mali"
                    if (v ~ /(^|[^a-z])xclipse([^a-z]|$)/) return "xclipse"
                    if (v ~ /(^|[^a-z])powervr([^a-z]|$)/ || v ~ /^pvr$/) return "powervr"
                    return ""
                }
                function merge(old, v) {
                    if (v == "") return old
                    if (old == "" || old == v) return v
                    return "mixed"
                }
                {
                    i=index($0,"="); if (i<2) next
                    k=substr($0,1,i-1); v=tolower(substr($0,i+1))
                    sub(/^[ \t]+/,"",k); sub(/[ \t\r]+$/,"",k)
                    sub(/^[ \t]+/,"",v); sub(/[ \t\r]+$/,"",v)
                    if (k ~ /^(ro\.soc\.(manufacturer|model)|ro\.board\.platform|ro\.hardware|ro\.vendor\.soc\.(manufacturer|model)|ro\.mi\.os\.soc\.vendor|ro\.mediatek\.platform|ro\.vendor\.mediatek\.platform)$/)
                        c=merge(c,cpu(v))
                    if (k ~ /^(ro\.hardware\.(egl|vulkan)|ro\.gpu\.model|ro\.opengles\.renderer|ro\.vendor\.gpu\.model|ro\.gfx\.driver\.[01])$/)
                        g=merge(g,gpu(v))
                    if (k == "persist.sys.renderengine.retry" && (v == "1" || v == "true")) retry=1
                }
                END { print (c==""?"unknown":c), (g==""?"unknown":g), retry+0 }
            ')
            read -r A05_DONOR_CPU A05_DONOR_GPU A05_DONOR_RETRY <<A05PROFILE
$a05_detected
A05PROFILE
            # Framework marker proves the relevant implementation, not the
            # donor CPU or graphics chip. Distinguish these facts.
            a05_guest_file system/framework/oplus-services.jar && A05_DONOR_OPLUS=1
            a05_guest_file system/framework/vivo-services.jar && A05_DONOR_VIVO=1
            if [ "$A05_DONOR_OPLUS" = 1 ]; then A05_DONOR_RETRY=1; fi
            a05_img=$(sed -n 's/^[[:space:]]*"image":[[:space:]]*"\([a-zA-Z0-9._-]*\)"[[:space:]]*,\{0,1\}[[:space:]]*$/\1/p' "$STAGE/.oneos_stage" 2>/dev/null | head -n 1)
            [ -z "$a05_img" ] || A05_DONOR_IMAGE=$a05_img
            if [ -f /vendor/lib64/egl/libGLES_mali.so ] && [ ! -e /sys/class/kgsl/kgsl-3d0/gpu_model ]; then
                A05_HOST_GPU=mali
            fi
            echo "A05 donor profile: image=$A05_DONOR_IMAGE cpu=$A05_DONOR_CPU gpu=$A05_DONOR_GPU host_gpu=$A05_HOST_GPU oplus=$A05_DONOR_OPLUS vivo=$A05_DONOR_VIVO retry=$A05_DONOR_RETRY"
            ;;
    esac
'''

# Real hardware remains accelerated. Unknown/other donors keep their own
# existing upstream backend policy (including the Oplus SF-specific one).
# OriginOS exact guest is the only default GL *trial* backed by our A05
# session report; it is not proof all Vulkan paths fail.
HWUI_SELECTION = r'''            a05_hwui_request=${ONEOS_GUEST_A05_HWUI_GL:-auto}
            A05_HWUI_GL_WANTED=0
            case "$a05_hwui_request" in
                1) A05_HWUI_GL_WANTED=1 ;;
                auto)
                    if [ "$A05_DONOR_IMAGE" = originos7-pd2609ma ] && [ "$A05_DONOR_VIVO" = 1 ]; then
                        A05_HWUI_GL_WANTED=1
                    fi
                    ;;
            esac
            echo "A05 GPU selection: image=$A05_DONOR_IMAGE donor=$A05_DONOR_GPU host=$A05_HOST_GPU hwui_gl_trial=$A05_HWUI_GL_WANTED"
'''
