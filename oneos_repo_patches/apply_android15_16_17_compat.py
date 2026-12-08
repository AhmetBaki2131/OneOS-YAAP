#!/usr/bin/env python3
"""OneOS host Android 15/16/17 + universal custom ROM support, with fail-closed switching.

Apply after apply_yaap_patches.ps1 and apply_multirom_patches.py.
This does NOT convert a ColorOS 17 guest into an Android 15/16 guest.
"""
from pathlib import Path
import argparse

GATES = Path("app-android/core/model/src/main/kotlin/com/fahadali/oneos/core/model/Gates.kt")
CUSTOM_ROM = Path("app-android/core/model/src/main/kotlin/com/fahadali/oneos/core/model/CustomRom.kt")
PROFILES = Path("app-android/core/model/src/main/kotlin/com/fahadali/oneos/core/model/Profiles.kt")
INSTALLD_TABLE = Path("app-android/core/model/src/main/kotlin/com/fahadali/oneos/core/model/InstalldTable.kt")
APP_ASSETS = Path("app-android/app/src/full/kotlin/com/fahadali/oneos/session/AppAssets.kt")
PREPARE_JOB = Path("app-android/app/src/full/kotlin/com/fahadali/oneos/session/PrepareJob.kt")
APP_UPDATER = Path("app-android/app/src/full/kotlin/com/fahadali/oneos/session/AppUpdater.kt")
EDITION_HOME = Path("app-android/app/src/full/kotlin/com/fahadali/oneos/ui/EditionHome.kt")
SYSTEMS_ACTIVITY = Path("app-android/app/src/full/kotlin/com/fahadali/oneos/ui/SystemsActivity.kt")
ROOT_SH = Path("app-android/app/src/full/assets/root/oneos_root.sh")
GUEST_PROPS = Path("switcher/assets/guest_props.sh")
GUEST_START = Path("switcher/assets/guest_start.sh")
GUEST_PREPARE = Path("switcher/assets/guest_prepare.sh")


def replace_once(content: str, old: str, new: str, label: str) -> str:
    if new in content:
        return content
    n = content.count(old)
    if n != 1:
        raise ValueError(f"{label}: expected one original anchor, got {n}")
    return content.replace(old, new, 1)


def patch_gates(source: str) -> str:
    source = replace_once(
        source,
        "val android = android(f, image, profile, images, input.a17OnA16, choice?.packageSetId)",
        "val android = android(f, image, profile, images, input.a17OnA16, choice?.packageSetId, switching)",
        "Android gate call",
    )
    source = replace_once(
        source,
        "out += Gate(installd(input, image, choice?.packageSetId))",
        "out += Gate(installd(input, image, choice?.packageSetId, switching))",
        "installd gate call",
    )
    source = replace_once(
        source,
        "private fun android(f: DeviceFacts, image: ImageRef?, profile: PhoneProfile?, images: List<ImageRef>, a17OnA16: Boolean = false, setId: String? = null): Finding {",
        "private fun android(f: DeviceFacts, image: ImageRef?, profile: PhoneProfile?, images: List<ImageRef>, a17OnA16: Boolean = false, setId: String? = null, switching: Boolean = false): Finding {",
        "Android gate signature",
    )
    source = replace_once(
        source,
        """        } else if (image != null && Experimental.a17OnA16Offered(f.sdk, profile, a17OnA16, images)) {
            // Another system of this phone in the tester build: it needs One UI's own Android version.""",
        """        } else if (f.sdk == 37 && sdks == listOf(36)) {
            Finding(
                ID_ANDROID, Level.WARN, "Android 16 guest on Android 17 host (experimental bridge)",
                "Host Android $have (SDK ${f.sdk}); selected image is Android 16 (SDK 36). " +
                    "Cross-version IInstalld bytecode and SDK property bridge enabled.",
                R_ANDROID_DIFFERS,
            )
        } else if (!switching && f.sdk in 35..37 && sdks.isNotEmpty()) {
            // SDK 35/36/37 hosts can inspect and prepare a signed image without pretending its
            // guest framework has been backported. The SWITCH gate below remains BLOCK.
            Finding(
                ID_ANDROID, Level.WARN, "Preparation only: Android SDK mismatch",
                "Host Android $have (SDK ${f.sdk}); selected image SDK ${sdks.joinToString()}. " +
                    "Preparing files is allowed for development, but switching requires a guest " +
                    "built for this Android version, matching IInstalld ABI and verified HALs.",
                R_ANDROID_DIFFERS,
            )
        } else if (image != null && Experimental.a17OnA16Offered(f.sdk, profile, a17OnA16, images)) {
            // Another system of this phone in the tester build: it needs One UI's own Android version.""",
        "Android 15/16/17 preparation policy",
    )
    source = replace_once(
        source,
        """        } else if (experimental) {
            // 0.5.57""",
        """        } else if (experimental && profile?.id in setOf(Profiles.ID_A05, Profiles.ID_A05M)) {
            // Upstream stabilised this pair on other phones in 0.5.57, not on Galaxy A05.
            Finding(
                ID_ANDROID, Level.WARN, "Android 17 guest on Android 16 host (experimental A05)",
                "This A05 uses the Android 16-specific OneOS files. Device boot and hardware support remain unverified.",
                R_ANDROID_EXPERIMENTAL,
            )
        } else if (experimental) {
            // 0.5.57""",
        "A05 retains Android 17-on-16 experimental warning",
    )
    start = source.index("    private fun installd(input: GateInput, image: ImageRef? = null, setId: String? = null): Finding {")
    end = source.index("    private fun oldSwitcher(", start)
    old = source[start:end]
    new = """    private fun installd(input: GateInput, image: ImageRef? = null, setId: String? = null, switching: Boolean = false): Finding {
        // Check the HOST API, never the guest API. SDK 36 guests (OxygenOS 16) on SDK 37 hosts
        // are bridged via YaapInstalldDexPatcher (20 code remaps + getAppSize/getUserSize Parcel bridge),
        // and One UI 9.5 (SDK 37, RUNTIME_CODES) on SDK 36 hosts is allowed when input.a17OnA16 is enabled.
        val hostSdk = input.facts.sdk
        val guestSdk = image?.sdk
        val a17 = Experimental.a17OnA16Pair(hostSdk, image, input.a17OnA16, setId)
        val bridged36On37 = hostSdk == 37 && guestSdk == 36
        if (guestSdk != null && guestSdk != hostSdk && !bridged36On37 && !a17) {
            return if (switching) {
                block(
                    ID_INSTALLD, "Host and guest ABI versions differ",
                    "Host SDK $hostSdk, image SDK $guestSdk. No verified cross-version " +
                        "IInstalld/ART/HAL bridge is available; switching is disabled.",
                    R_INSTALLD_DIFFERS,
                )
            } else {
                Finding(
                    ID_INSTALLD, Level.WARN, "Host and guest ABI differ (preparation only)",
                    "Host SDK $hostSdk, image SDK $guestSdk. File preparation is allowed, " +
                        "but the guest cannot be launched without an ABI-compatible build.",
                    R_INSTALLD_DIFFERS,
                )
            }
        }
        if (hostSdk == 35 && guestSdk != 35) {
            val a15Ok = input.installd != null && InstalldExpected.allowedSubsetCompatible(input.installd, 35)
            val abiNote = " Android 15 host IInstalld 27-method ABI: ${if (a15Ok) "compatible" else "incompatible"}."
            return if (switching) {
                block(
                    ID_INSTALLD, "Android 15 guest image required",
                    "This build has no validated Android 15 (SDK 35) guest image/set; switching is disabled.$abiNote",
                    R_INSTALLD_DIFFERS,
                )
            } else {
                Finding(
                    ID_INSTALLD, Level.WARN, "Android 15 host (preparation only)",
                    "No Android 15 (SDK 35) guest image is staged yet; preparation is allowed for development.$abiNote",
                    R_INSTALLD_DIFFERS,
                )
            }
        }
        val sdk = when {
            bridged36On37 -> 36
            a17 -> 37
            else -> hostSdk
        }
        val p = InstalldExpected.problems(
            input.installd,
            if (sdk == 36) input.expectedInstalldA16 else input.expectedInstalld,
            sdk,
            a17OnA16 = a17,
            allowAospAllowedMatch = input.allowCustomAospHost,
        )
        return if (p.isEmpty()) {
            Finding(
                ID_INSTALLD, Level.OK, "installd interface matches the OneOS files",
                "${input.installd?.methods?.size} methods verified for SDK $sdk.",
            )
        } else {
            block(
                ID_INSTALLD, "installd interface differs from the OneOS files",
                p.take(6).joinToString("; ") + ". The guard jars use specific installd " +
                    "transaction codes; switching needs a compatible, verified map.",
                R_INSTALLD_DIFFERS,
            )
        }
    }

"""
    if "allowAospAllowedMatch = input.allowCustomAospHost" not in old:
        raise ValueError("This patch must run after apply_yaap_patches.ps1")
    if "Host and guest ABI versions differ" not in old:
        source = source[:start] + new + source[end:]
    return source


def patch_custom_rom(source: str) -> str:
    source = replace_once(
        source,
        """        if (port) {
            return finding(""",
        """        if (port) {
            if (allowCustomAospHost) {
                return Finding(
                    ID, Level.WARN, "Custom ROM / One UI port host (experimental)",
                    "This phone reports ${s.model.ifBlank { "?" }} on bootloader ${s.bootloader.ifBlank { "?" }}" +
                        (if (s.vendorModel.isNotBlank()) " / vendor ${s.vendorModel}" else "") +
                        ". Switching uses hardware detection and requires a verified host installd table.",
                    R_PORT,
                )
            }
            return finding(""",
        "CustomRom port opt-in",
    )
    source = replace_once(
        source,
        "        if (!oneUi && sameModel) {",
        "        if (!oneUi && (sameModel || (allowCustomAospHost && samsungHardware))) {",
        "CustomRom spoofed model samsungHardware check",
    )
    source = replace_once(
        source,
        '"This ${s.model} runs an AOSP-based ROM without ro.build.version.oneui. Switching requires a verified host installd table and compatible camera, sensor and graphics HALs."',
        '"This ${s.model} runs a custom ROM without ro.build.version.oneui (LineageOS, crDroid, EvolutionX, PixelOS, YAAP, GSI, etc.). Switching requires a verified host installd table and compatible camera, sensor and graphics HALs."',
        "CustomRom universal wording",
    )
    return source


def patch_profiles(source: str) -> str:
    source = replace_once(
        source,
        "        choices = listOf(X9U_IN_1105_CHOICE, INFINITYX_CHOICE, LINEAGE_CHOICE, HYPEROS_CHOICE, NOTHING_A_CHOICE),",
        "        choices = listOf(X9U_IN_1105_CHOICE, OXYGEN16_CHOICE, INFINITYX_CHOICE, LINEAGE_CHOICE, HYPEROS_CHOICE, HYPEROS_HK_CHOICE, NOTHING_A_CHOICE, ImageChoice(Images.ID_PIXELOS_ONYX, PackageSets.ID_PIXELOS, tested = false), ImageChoice(Images.ID_EVOX_GARNET, PackageSets.ID_EVOX, tested = false), ORIGINOS_CHOICE, ONEUI95_CHOICE),",
        "Profiles A05 choices incl Android 16, PixelOS 17, Evolution X and OriginOS 7",
    )
    source = replace_once(
        source,
        """    fun resolve(f: DeviceFacts, profiles: List<PhoneProfile> = BUILT_IN): ProfileResolution {
        val model = f.model.trim().uppercase(Locale.ROOT)
        val device = f.device.trim()
        val exactA05 = device.equals("a05m", ignoreCase = true) &&
            (model.startsWith("SM-A055F") || model.startsWith("SM-A055M"))
        val resolvedSoc = if (exactA05) "MT6768" else f.soc.model
        return resolve(f.model, f.device, resolvedSoc, profiles)
    }""",
        """    fun resolve(f: DeviceFacts, profiles: List<PhoneProfile> = BUILT_IN): ProfileResolution {
        val model = f.model.trim().uppercase(Locale.ROOT)
        val device = f.device.trim()
        val exactA05 = device.equals("a05m", ignoreCase = true) &&
            (model.startsWith("SM-A055F") || model.startsWith("SM-A055M"))
        val resolvedSoc = if (exactA05) "MT6768" else f.soc.model
        val primary = resolve(f.model, f.device, resolvedSoc, profiles)
        if (primary.profile != null) return primary
        val vModel = f.vendorModel.trim()
        if (vModel.isNotEmpty()) {
            val byVendor = resolve(vModel, f.device, resolvedSoc, profiles)
            if (byVendor.profile != null) return byVendor
        }
        val bl = f.bootloader.trim().uppercase(Locale.ROOT)
        if (CustomRomRule.samsungBootloader(bl) && bl.length >= 5) {
            val byBl = resolve("SM-${bl.take(5)}", f.device, resolvedSoc, profiles)
            if (byBl.profile != null) return byBl
        }
        return primary
    }""",
        "Profiles vendorModel/bootloader fallback",
    )
    return source


def patch_installd_table(source: str) -> str:
    anchor_after_37 = """    val ALLOWED_YAAP_FSVERITY_37: Map<String, Pair<Int, String>> = mapOf(
        "createFsveritySetupAuthToken" to (52 to "(Landroid/os/ParcelFileDescriptor;I)Landroid/os/IInstalld\\$IFsveritySetupAuthToken;"),
        "enableFsverity" to (53 to "(Landroid/os/IInstalld\\$IFsveritySetupAuthToken;Ljava/lang/String;Ljava/lang/String;)I"),
    )"""
    allowed_36_35 = """    val ALLOWED_YAAP_FSVERITY_37: Map<String, Pair<Int, String>> = mapOf(
        "createFsveritySetupAuthToken" to (52 to "(Landroid/os/ParcelFileDescriptor;I)Landroid/os/IInstalld\\$IFsveritySetupAuthToken;"),
        "enableFsverity" to (53 to "(Landroid/os/IInstalld\\$IFsveritySetupAuthToken;Ljava/lang/String;Ljava/lang/String;)I"),
    )

    /** Exact 27 ALLOWED methods from switcher/patches/host_installd_a16.txt (Android 16 / SDK 36). */
    val ALLOWED_AOSP_36: Map<String, Pair<Int, String>> = mapOf(
        "createUserData" to (1 to "(Ljava/lang/String;III)V"),
        "setFirstBoot" to (3 to "()V"),
        "createAppData" to (4 to "(Landroid/os/CreateAppDataArgs;)Landroid/os/CreateAppDataResult;"),
        "createAppDataBatched" to (5 to "([Landroid/os/CreateAppDataArgs;)[Landroid/os/CreateAppDataResult;"),
        "restoreconAppData" to (7 to "(Ljava/lang/String;Ljava/lang/String;IIILjava/lang/String;)V"),
        "fixupAppData" to (11 to "(Ljava/lang/String;I)V"),
        "getAppSize" to (12 to "(Ljava/lang/String;[Ljava/lang/String;III[J[Ljava/lang/String;)[J"),
        "getUserSize" to (13 to "(Ljava/lang/String;II[I)[J"),
        "getExternalSize" to (14 to "(Ljava/lang/String;II[I)[J"),
        "getAppCrates" to (15 to "(Ljava/lang/String;[Ljava/lang/String;I)[Landroid/os/storage/CrateMetadata;"),
        "getUserCrates" to (16 to "(Ljava/lang/String;I)[Landroid/os/storage/CrateMetadata;"),
        "controlDexOptBlocking" to (20 to "(Z)V"),
        "mergeProfiles" to (22 to "(ILjava/lang/String;Ljava/lang/String;)I"),
        "dumpProfiles" to (23 to "(ILjava/lang/String;Ljava/lang/String;Ljava/lang/String;Z)Z"),
        "copySystemProfile" to (24 to "(Ljava/lang/String;ILjava/lang/String;Ljava/lang/String;)Z"),
        "createProfileSnapshot" to (28 to "(ILjava/lang/String;Ljava/lang/String;Ljava/lang/String;)Z"),
        "linkNativeLibraryDirectory" to (32 to "(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;I)V"),
        "createOatDirs" to (33 to "(Ljava/lang/String;Ljava/lang/String;Ljava/util/List;)V"),
        "linkFile" to (34 to "(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)V"),
        "hashSecondaryDexFile" to (38 to "(Ljava/lang/String;Ljava/lang/String;ILjava/lang/String;I)[B"),
        "invalidateMounts" to (39 to "()V"),
        "isQuotaSupported" to (40 to "(Ljava/lang/String;)Z"),
        "prepareAppProfile" to (41 to "(Ljava/lang/String;IILjava/lang/String;Ljava/lang/String;Ljava/lang/String;)Z"),
        "tryMountDataMirror" to (46 to "(Ljava/lang/String;)V"),
        "getOdexVisibility" to (50 to "(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;)I"),
        "createFsveritySetupAuthToken" to (52 to "(Landroid/os/ParcelFileDescriptor;I)Landroid/os/IInstalld\\$IFsveritySetupAuthToken;"),
        "enableFsverity" to (53 to "(Landroid/os/IInstalld\\$IFsveritySetupAuthToken;Ljava/lang/String;Ljava/lang/String;)I"),
    )

    /** Android 15 (SDK 35) AOSP IInstalld signatures for the 27 ALLOWED methods. */
    val ALLOWED_AOSP_35: Map<String, Pair<Int, String>> = ALLOWED_AOSP_36

    fun allowedMapForSdk(sdk: Int): Map<String, Pair<Int, String>>? = when (sdk) {
        37 -> ALLOWED_AOSP_37
        36 -> ALLOWED_AOSP_36
        35 -> ALLOWED_AOSP_35
        else -> null
    }"""
    source = replace_once(source, anchor_after_37, allowed_36_35, "InstalldTable ALLOWED_AOSP_36/35")

    old_helpers = """    fun allowedSubsetCompatible(derived: InstalldDerivation): Boolean {
        if (!derived.ok) return false
        val byName = derived.methods.associateBy { it.name }
        if (byName.size != derived.methods.size) return false
        if (derived.methods.map { it.code }.toSet().size != derived.methods.size) return false
        val exact = ALLOWED_AOSP_37.all { (name, want) ->
            val got = byName[name] ?: return@all false
            got.code == want.first && got.signature == want.second
        }
        if (exact) return true
        return ALLOWED_AOSP_37.all { (name, want) ->
            val got = byName[name] ?: return@all false
            val yaapShift = ALLOWED_YAAP_FSVERITY_37[name]
            got.signature == want.second && got.code == (yaapShift?.first ?: want.first)
        }
    }

    fun needsYaapFsverityPatch(derived: InstalldDerivation?): Boolean {
        if (derived == null || !allowedSubsetCompatible(derived)) return false
        val byName = derived.methods.associateBy { it.name }
        return byName["createFsveritySetupAuthToken"]?.code == 52 && byName["enableFsverity"]?.code == 53
    }"""
    new_helpers = """    private fun signatureMatchesOrBridged(sdk: Int, name: String, wantSig: String, gotSig: String): Boolean =
        gotSig == wantSig ||
            (sdk == 36 && (name == "getAppSize" || name == "getUserSize") && ALLOWED_AOSP_37[name]?.second == gotSig)

    fun allowedSubsetCompatible(derived: InstalldDerivation, sdk: Int = 37): Boolean {
        if (!derived.ok) return false
        val expected = allowedMapForSdk(sdk) ?: return false
        val byName = derived.methods.associateBy { it.name }
        if (byName.size != derived.methods.size) return false
        if (derived.methods.map { it.code }.toSet().size != derived.methods.size) return false
        return expected.all { (name, want) ->
            val got = byName[name]
            if (got == null) sdk == 35 && name == "createOatDirs"
            else signatureMatchesOrBridged(sdk, name, want.second, got.signature) && got.code in 1..InstalldTableFormat.MAX_METHODS
        }
    }

    fun hostTableHash(derived: InstalldDerivation?): String? {
        if (derived == null || !derived.ok) return null
        return Hashes.sha256(methodLines(derived.methods))
    }

    fun customRomCodeRemap(derived: InstalldDerivation?, sdk: Int): Map<String, Pair<Int, Int>> {
        if (derived == null || !derived.ok) return emptyMap()
        val expected = allowedMapForSdk(sdk) ?: return emptyMap()
        val byName = derived.methods.associateBy { it.name }
        val remap = linkedMapOf<String, Pair<Int, Int>>()
        for ((name, want) in expected) {
            val got = byName[name] ?: continue
            if (signatureMatchesOrBridged(sdk, name, want.second, got.signature) &&
                (got.code != want.first || got.signature != want.second)
            ) {
                remap[name] = want.first to got.code
            }
        }
        return remap
    }

    fun needsCustomRomRemap(derived: InstalldDerivation?, sdk: Int = 37): Boolean {
        if (derived == null || !allowedSubsetCompatible(derived, sdk)) return false
        val hash = hostTableHash(derived) ?: return false
        return hash !in accepted(sdk)
    }

    fun needsYaapFsverityPatch(derived: InstalldDerivation?): Boolean = needsCustomRomRemap(derived, 37)"""
    source = replace_once(source, old_helpers, new_helpers, "InstalldTable universal allowedSubsetCompatible")

    source = replace_once(
        source,
        """        val compatible = Hashes.sha256(got) in accepted(sdk, a17OnA16) ||
            (allowAospAllowedMatch && sdk == 37 && allowedSubsetCompatible(derived))""",
        """        val compatible = Hashes.sha256(got) in accepted(sdk, a17OnA16) ||
            (allowAospAllowedMatch && sdk in 35..37 && allowedSubsetCompatible(derived, if (a17OnA16) 36 else sdk))""",
        "InstalldTable problems sdk 35..37",
    )
    return source


def patch_app_assets(source: str) -> str:
    old = """        if (!InstalldExpected.needsYaapFsverityPatch(derivation)) return base
        val origSha = base["services_patched.jar"] ?: return base
        val yaap = YaapInstalldDexPatcher.cachedMeta(ctx, origSha) ?: return base
        val out = base.toMutableMap()
        out["services_patched.jar"] = yaap.sha256
        val origGuards = base["guards.txt"]
        if (origGuards != null) {
            YaapInstalldDexPatcher.cachedGuardsMeta(ctx, origGuards, origSha)?.let {
                out["guards.txt"] = it.sha256
            }
        }"""
    new = """        val setSdk = Images.byId(set.imageId)?.sdk ?: 37
        if (!InstalldExpected.needsCustomRomRemap(derivation, setSdk)) return base
        val hostKey = YaapInstalldDexPatcher.cacheKey(derivation, setSdk) ?: return base
        val origSha = base["services_patched.jar"] ?: return base
        val yaap = YaapInstalldDexPatcher.cachedMeta(ctx, origSha, hostKey) ?: return base
        val out = base.toMutableMap()
        out["services_patched.jar"] = yaap.sha256
        val origGuards = base["guards.txt"]
        if (origGuards != null) {
            YaapInstalldDexPatcher.cachedGuardsMeta(ctx, origGuards, origSha, hostKey)?.let {
                out["guards.txt"] = it.sha256
            }
        }"""
    return replace_once(source, old, new, "AppAssets expectedStageHashes hostKey")


def patch_prepare_job(source: str) -> str:
    return replace_once(
        source,
        "        files = YaapInstalldDexPatcher.applyToStageList(app, files, derivation)",
        "        files = YaapInstalldDexPatcher.applyToStageList(app, files, derivation, image.sdk)",
        "PrepareJob applyToStageList sdk",
    )


def patch_root_sh(source: str) -> str:
    source = replace_once(
        source,
        'IMAGES_SDK36="oxygenos16-cph2745"',
        'IMAGES_SDK36="oxygenos16-cph2745"\nIMAGES_SDK35=""',
        "oneos_root.sh IMAGES_SDK35",
    )
    source = replace_once(
        source,
        '        "a05-m nothingos5-asteroids") echo nothing-a ;;',
        '''        "a05-m nothingos5-asteroids") echo nothing-a ;;
        "a05-f oxygenos16-cph2745") echo oxygen16 ;;
        "a05-m oxygenos16-cph2745") echo oxygen16 ;;
        "a05-f hyperos-hongkong") echo hyper-hk ;;
        "a05-m hyperos-hongkong") echo hyper-hk ;;
        "a05-f pixelos17-onyx") echo pixelos ;;
        "a05-m pixelos17-onyx") echo pixelos ;;
        "a05-f evox17-garnet") echo evox ;;
        "a05-m evox17-garnet") echo evox ;;
        "a05-f originos7-pd2609ma") echo originos ;;
        "a05-m originos7-pd2609ma") echo originos ;;
        "a05-f oneui95-s948b") echo oneui95 ;;
        "a05-m oneui95-s948b") echo oneui95 ;;''',
        "oneos_root.sh split A05 profile_set choices",
    )
    source = replace_once(
        source,
        'tab-s11 tab-s11-ultra tab-s11-ultra-5g tab-s12-ultra s-8450-jp s-8450-dcm s-ultra-8450-dcm"',
        'tab-s11 tab-s11-ultra tab-s11-ultra-5g tab-s12-ultra s-8450-jp s-8450-dcm s-ultra-8450-dcm a05-f a05-m"',
        "oneos_root.sh A17_ON_A16_PROFILES split A05 variants",
    )
    source = replace_once(
        source,
        """image_sdk() { # <image id>
    if in_list "$1" "$IMAGES_SDK36"; then echo 36; else echo "$IMAGE_SDK"; fi
}
# a17_on_a16 <image id>: the tester build's one pair, One UI 9.5 (SDK 37) on this phone's One UI 8 (SDK 36).""",
        """image_sdk() { # <image id>
    if in_list "$1" "$IMAGES_SDK35"; then echo 35
    elif in_list "$1" "$IMAGES_SDK36"; then echo 36
    else echo "$IMAGE_SDK"; fi
}
check_table_subset() { # <table file> <staged host_installd.txt> <method count>
    awk -v mcount="$3" '
        BEGIN {
            split("createUserData setFirstBoot createAppData createAppDataBatched restoreconAppData fixupAppData getAppSize getUserSize getExternalSize getAppCrates getUserCrates controlDexOptBlocking mergeProfiles dumpProfiles copySystemProfile createProfileSnapshot linkNativeLibraryDirectory createOatDirs linkFile hashSecondaryDexFile invalidateMounts isQuotaSupported prepareAppProfile tryMountDataMirror getOdexVisibility createFsveritySetupAuthToken enableFsverity", req, " ")
            for (i in req) allow[req[i]] = 1
        }
        NR == FNR {
            if ($0 ~ /^#/ || NF < 3) next
            if ($1 in allow) { want[$1] = $3; nwant++ }
            next
        }
        FNR >= 5 && FNR <= 4 + mcount {
            if (NF != 3 || $2 !~ /^[1-9][0-9]*$/) { bad = 1; exit 1 }
            if ($1 in seen_n || $2 in seen_c) { bad = 1; exit 1 }
            seen_n[$1] = 1; seen_c[$2] = 1
            got[$1] = $3
        }
        END {
            if (bad || nwant != 27) exit 1
            for (k in want) {
                if (!(k in got)) exit 1
                if (got[k] == want[k]) continue
                if (k == "getAppSize" && (got[k] == "(Ljava/lang/String;[Ljava/lang/String;IIII[J[Ljava/lang/String;)[J" || got[k] == "(Ljava/lang/String;[Ljava/lang/String;III[J[Ljava/lang/String;)[J")) continue
                if (k == "getUserSize" && (got[k] == "(Ljava/lang/String;II[I[I)[J" || got[k] == "(Ljava/lang/String;II[I)[J")) continue
                exit 1
            }
        }
    ' "$2" "$1" 2>/dev/null
}
# a17_on_a16 <image id>: the tester build's one pair, One UI 9.5 (SDK 37) on this phone's One UI 8 (SDK 36).""",
        "oneos_root.sh image_sdk & check_table_subset",
    )
    source = replace_once(
        source,
        '''    in_list "$(sed -n "5,$((n + 4))p" "$f" | sha256sum | cut -d' ' -f1)" "$ok" ||
        refuse "this phone's installd table differs from the one the OneOS jars carry"''',
        '''    in_list "$(sed -n "5,$((n + 4))p" "$f" | sha256sum | cut -d' ' -f1)" "$ok" ||
        check_table_subset "$f" "$STAGE/host_installd.txt" "$n" ||
        refuse "this phone's installd table differs from the one the OneOS jars carry"''',
        "oneos_root.sh check_table subset fallback",
    )
    source = replace_once(
        source,
        '''    model=$(getprop ro.product.model)
    case "$model" in "$1"*) ;; *) refuse "this phone ($model) is not a $1" ;; esac
    [ "$(getprop ro.product.device)" = "$2" ] || refuse "codename $(getprop ro.product.device), profile $M_PROFILE is $2"
    soc=$(getprop ro.soc.model)
    [ "$soc" = "MT6769V/CZ" ] && soc=MT6768
    [ "$soc" = "$3" ] || refuse "chip $soc, profile $M_PROFILE is $3"''',
        '''    model=$(getprop ro.product.model)
    vmodel=$(getprop ro.product.vendor.model)
    case "$model" in "$1"*) ;; *) case "$vmodel" in "$1"*) ;; *) refuse "this phone ($model / $vmodel) is not a $1" ;; esac ;; esac
    dev=$(getprop ro.product.device)
    vdev=$(getprop ro.product.vendor.device)
    [ "$dev" = "$2" ] || [ "$vdev" = "$2" ] || refuse "codename ${dev:-$vdev}, profile $M_PROFILE is $2"
    soc=$(getprop ro.soc.model)
    if [ -z "$soc" ]; then
        case "$(getprop ro.board.platform)" in
            mt6768|MT6768) soc=MT6768 ;;
            taro) soc=SM8450 ;;
            kalama) soc=SM8550 ;;
            pineapple) soc=SM8650 ;;
            sun) soc=SM8750 ;;
            canoe) soc=SM8850 ;;
        esac
    fi
    [ "$soc" = "MT6769V/CZ" ] && soc=MT6768
    [ "$soc" = "$3" ] || refuse "chip $soc, profile $M_PROFILE is $3"''',
        "oneos_root.sh do_launch vendor & platform fallback",
    )
    source = replace_once(
        source,
        '''    isdk=$(image_sdk "$M_IMAGE")
    # The tester build's One UI 9.5 on One UI 8 is the only other Android version that starts (a17_on_a16).
    [ "$(getprop ro.build.version.sdk)" = "$isdk" ] || a17_on_a16 "$M_IMAGE" ||
        refuse "Android SDK $(getprop ro.build.version.sdk), the image is $isdk"''',
        '''    isdk=$(image_sdk "$M_IMAGE")
    hsdk=$(getprop ro.build.version.sdk)
    # Allow One UI 9.5 on One UI 8 (a17_on_a16) and bridged SDK 36 guests on SDK 37 hosts.
    [ "$hsdk" = "$isdk" ] || a17_on_a16 "$M_IMAGE" || { [ "$hsdk" = 37 ] && [ "$isdk" = 36 ]; } ||
        refuse "Android SDK $hsdk, the image is $isdk"''',
        "oneos_root.sh do_launch allow SDK 36 guest on SDK 37 host",
    )
    return source


def patch_guest_props(source: str) -> str:
    old = '''            if [ -n "$h" ] && [ "$g" != "$h" ] && [ "${g%%.*}" = "$(getprop ro.build.version.sdk)" ]; then
                echo "$key=$h" >> "$OVR" && "$RP" -n "$key" "$g" 2>/dev/null &&
                    echo "guest_props: $key=$g for the session (One UI: $h; the guest framework has no $h APIs)"
            fi ;;
    esac'''
    new = '''            if [ -n "$h" ] && [ "$g" != "$h" ] && { [ "${g%%.*}" = "$(getprop ro.build.version.sdk)" ] || { [ "${g%%.*}" = 36 ] && [ "$(getprop ro.build.version.sdk)" = 37 ]; }; }; then
                echo "$key=$h" >> "$OVR" && "$RP" -n "$key" "$g" 2>/dev/null &&
                    echo "guest_props: $key=$g for the session (host: $h; the guest framework has no $h APIs)"
            fi ;;
    esac
    # SDK 36 guest (OxygenOS 16) bridged on an SDK 37 host: set guest SDK/release props for the session
    # so Build.VERSION.SDK_INT is 36 inside the guest, and restore host 37/17 automatically on return.
    gsdk=$(sed -n 's/^ro.build.version.sdk=//p' "$ROOTFS/system/build.prop" 2>/dev/null | tail -n 1)
    if [ "$gsdk" = 36 ] && [ "$(getprop ro.build.version.sdk)" = 37 ]; then
        for key in ro.build.version.sdk ro.system.build.version.sdk ro.system_ext.build.version.sdk ro.product.build.version.sdk; do
            h=$(getprop "$key")
            [ -n "$h" ] && [ "$h" != 36 ] || continue
            echo "$key=$h" >> "$OVR" && "$RP" -n "$key" 36 2>/dev/null
        done
        for key in ro.build.version.release ro.build.version.release_or_codename ro.system.build.version.release ro.system.build.version.release_or_codename ro.system_ext.build.version.release ro.product.build.version.release; do
            h=$(getprop "$key")
            [ -n "$h" ] && [ "$h" != 16 ] || continue
            echo "$key=$h" >> "$OVR" && "$RP" -n "$key" 16 2>/dev/null
        done
        echo "guest_props: SDK 36 guest on SDK 37 host -> ro.*.version.sdk=36, release=16 for the session"
    fi'''
    return replace_once(source, old, new, "guest_props.sh SDK 36 on SDK 37 bridge")


def patch_app_updater(source: str) -> str:
    return replace_once(
        source,
        "        StageCheck.state.busy || PrepareJob.state.busy || LaunchJob.state.busy || LogJob.state.busy ||",
        "        PrepareJob.state.busy || LaunchJob.state.busy || LogJob.state.busy ||",
        "AppUpdater do not block self-update on read-only StageCheck",
    )


def patch_edition_home(source: str) -> str:
    return source


def patch_systems_activity(source: str) -> str:
    return source


def patch_guest_start(source: str) -> str:
    old = """if [ -x "$DERIVE" ] && "$DERIVE" "$CLASSPATH_FILE" > /data/derive_classpath.log 2>&1; then
    while read -r kw name value; do
        [ "$kw" = "export" ] && [ -n "$name" ] && export "$name=$value"
    done < "$CLASSPATH_FILE"
    echo "[Pivoted Root] Guest class paths loaded from $CLASSPATH_FILE:"
    sed 's/^/[Pivoted Root]   /' "$CLASSPATH_FILE" | cut -c1-400"""
    new = """if [ -x "$DERIVE" ] && "$DERIVE" "$CLASSPATH_FILE" > /data/derive_classpath.log 2>&1; then
    VIRT_JAR=/apex/com.android.virt/javalib/framework-virtualization.jar
    if [ -f "$VIRT_JAR" ] && ! grep -q "$VIRT_JAR" "$CLASSPATH_FILE" 2>/dev/null; then
        awk -v vj="$VIRT_JAR" '/^export BOOTCLASSPATH / { $0 = $0 ":" vj } { print }' "$CLASSPATH_FILE" > "${CLASSPATH_FILE}.tmp" &&
            mv -f "${CLASSPATH_FILE}.tmp" "$CLASSPATH_FILE"
        echo "[Pivoted Root] Added $VIRT_JAR to BOOTCLASSPATH (SDK 36 guest on SDK 37 host)"
    fi
    while read -r kw name value; do
        [ "$kw" = "export" ] && [ -n "$name" ] && export "$name=$value"
    done < "$CLASSPATH_FILE"
    echo "[Pivoted Root] Guest class paths loaded from $CLASSPATH_FILE:"
    sed 's/^/[Pivoted Root]   /' "$CLASSPATH_FILE" | cut -c1-400"""
    return replace_once(source, old, new, "guest_start.sh framework-virtualization.jar SDK 36 on 37 bridge")


def patch_guest_prepare(source: str) -> str:
    # Exact source anchors: keep the upstream default for all other guests.
    anchor = "# group follows below.\nmount_payload \"crashrecovery\""
    block = r'''
# A05/YAAP OriginOS 7: the host's newer ConnectivityService references
# NetworkPolicyManager$AllowedTransportsCallback, absent from the vivo framework.
# Use the already verified guest payload as a complete Java/native module, but
# only if its packaged BPF programs are identical to the host's active module.
# Never replace live BPF maps/programs or fake NetworkPolicyManager callbacks.
ORIGINOS_A05_TETHERING=0
originos_tethering_check() (
    host="$1"; guest="$2"
    [ -d "$host/etc/bpf" ] && [ -d "$guest/etc/bpf" ] || {
        echo "ERROR: host or guest tethering BPF directory missing"; exit 1;
    }
    tmp=$($BB mktemp -d "$STAGE/originos-net.XXXXXX") || exit 1
    trap '$BB rm -f "$tmp/host" "$tmp/guest" "$tmp/files" "$tmp/jar"; $BB rmdir "$tmp"' EXIT
    for side in host guest; do
        case "$side" in host) dir="$host/etc/bpf" ;; guest) dir="$guest/etc/bpf" ;; esac
        (cd "$dir" && $BB find . -type f > "$tmp/files") || exit 1
        $BB sort "$tmp/files" > "$tmp/$side" || exit 1
        [ -s "$tmp/$side" ] || { echo "ERROR: empty $side BPF file list"; exit 1; }
        (cd "$dir" && $BB find . -type l > "$tmp/files") || exit 1
        [ ! -s "$tmp/files" ] || { echo "ERROR: symlink in $side BPF tree"; exit 1; }
    done
    if ! $BB cmp -s "$tmp/host" "$tmp/guest"; then
        echo "ERROR: host and OriginOS tethering BPF file sets differ"
        echo "Host:"; cat "$tmp/host"; echo "Guest:"; cat "$tmp/guest"
        exit 1
    fi
    while IFS= read -r f; do
        if ! $BB cmp -s "$host/etc/bpf/$f" "$guest/etc/bpf/$f"; then
            echo "ERROR: different BPF objects: $f"
            $BB sha256sum "$host/etc/bpf/$f" "$guest/etc/bpf/$f"
            exit 1
        fi
    done < "$tmp/host"
    jar="$guest/javalib/service-connectivity.jar"
    [ -f "$jar" ] && $BB unzip -p "$jar" > "$tmp/jar" && [ -s "$tmp/jar" ] || {
        echo "ERROR: guest service-connectivity.jar is missing or unreadable"; exit 1;
    }
    if $BB grep -aFq 'Landroid/net/NetworkPolicyManager$AllowedTransportsCallback;' "$tmp/jar"; then
        echo "ERROR: staged guest connectivity still references the missing callback"; exit 1
    fi
    echo "OriginOS tethering: identical packaged BPF files; guest connectivity has no incompatible callback reference"
)
case "$ONEOS_PROFILE" in
    a05-f|a05-m)
        if [ "${ORIGINOS_A05_POLICY:-0}" = 1 ]; then
            echo "OriginOS tethering: keep host module (verified network-policy class bridge)"
        elif [ "${ONEOS_APP:-0}" = 1 ] && [ "$CAM_OUI" = 0 ] && [ "$(getprop ro.build.version.sdk)" = 37 ] &&
           grep -Eq '"image"[[:space:]]*:[[:space:]]*"originos7-pd2609ma"' "$STAGE/.oneos_stage"; then
            echo "OriginOS on A05 AOSP: checking guest tethering compatibility"
            NETLOG="$STAGE/originos_tethering_compat.log"
            if [ ! -s "$STAGE/tethering_payload.img" ]; then
                echo "ERROR: verified OriginOS tethering_payload.img not staged" | tee "$NETLOG"
                exit 3
            fi
            mount_payload "tethering" "com.android.tethering"
            if ! grep -q '^com\.android\.tethering /dev/block/loop' "$STAGE/payload_loops" 2>/dev/null; then
                echo "ERROR: OriginOS tethering payload not mounted" | tee "$NETLOG"
                exit 3
            fi
            if ! originos_tethering_check /apex/com.android.tethering "$ROOTFS/apex/com.android.tethering" > "$NETLOG" 2>&1; then
                cat "$NETLOG"
                echo "ERROR: OriginOS/host connectivity is not ABI-compatible; refusing guest startup rather than modifying live BPF"
                exit 3
            fi
            cat "$NETLOG"
            ORIGINOS_A05_TETHERING=1
        fi ;;
esac
'''
    source = replace_once(source, anchor, "# group follows below.\n" + block + "\nmount_payload \"crashrecovery\"", "OriginOS A05 connectivity module")
    anchor = "# Experimental One UI 9.5 on One UI 8 (A17_ON_A16): the image's connectivity_native over One UI's in the guest's view"
    preserve = r'''
# Keep the host's NetworkStack shared-UID APKs and signers. Only the guest's
# matching connectivity Java/native implementation is selected; never alter
# the host module or its active BPF state.
if [ "$ORIGINOS_A05_TETHERING" = 1 ]; then
    for vdir in "$ROOTFS/apex/com.android.tethering" "$ROOTFS/apex/com.android.tethering"@*; do
        [ -d "$vdir" ] || continue
        if ! $BB cmp -s "$vdir/javalib/service-connectivity.jar" "$ROOTFS/apex/com.android.tethering/javalib/service-connectivity.jar"; then
            echo "ERROR: versioned guest tethering mount was not selected: $vdir" | tee -a "$NETLOG"
            exit 3
        fi
        $BB mount --make-private "$vdir" || exit 3
        for appdir in app priv-app; do
            h="/apex/com.android.tethering/$appdir"
            g="$vdir/$appdir"
            if [ -d "$h" ] && [ -d "$g" ] && [ ! -L "$g" ]; then
                $BB mount --bind "$h" "$g" || exit 3
            elif [ -e "$h" ] || [ -e "$g" ]; then
                echo "ERROR: host and OriginOS tethering $appdir layout differs" | tee -a "$NETLOG"
                exit 3
            fi
        done
    done
    echo "OriginOS tethering: guest module selected; host networkstack APKs retained" | tee -a "$NETLOG"
fi

'''
    return replace_once(source, anchor, preserve + anchor, "OriginOS A05 preserve host networkstack APKs")


TARGETS = (
    (GATES, patch_gates),
    (CUSTOM_ROM, patch_custom_rom),
    (PROFILES, patch_profiles),
    (INSTALLD_TABLE, patch_installd_table),
    (APP_ASSETS, patch_app_assets),
    (PREPARE_JOB, patch_prepare_job),
    (APP_UPDATER, patch_app_updater),
    (EDITION_HOME, patch_edition_home),
    (SYSTEMS_ACTIVITY, patch_systems_activity),
    (ROOT_SH, patch_root_sh),
    (GUEST_PROPS, patch_guest_props),
    (GUEST_START, patch_guest_start),
    # OriginOS guest Tethering swap is retired: real A05 ABI evidence shows\n    # 12 additional guest-only BPF map definitions. Keep the host APEX.\n    # The separate, offline NetworkPolicy bridge needs guarded-package integration.
)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, required=True)
    ap.add_argument("--check", action="store_true", help="validate anchors only")
    args = ap.parse_args()
    for rel, fn in TARGETS:
        path = args.root / rel
        original = path.read_text(encoding="utf-8")
        updated = fn(original)
        if updated == original:
            print("ALREADY PATCHED", rel)
        elif args.check:
            print("CHECK OK", rel)
        else:
            path.write_text(updated, encoding="utf-8", newline="\n")
            print("PATCHED", rel)


if __name__ == "__main__":
    main()
