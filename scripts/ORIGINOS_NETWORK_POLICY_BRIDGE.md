# A05 / OriginOS 7 on Android 17 Project Infinity-X: network-policy ABI experiment

**Status: offline candidate, not a release or device boot test.** Keep the host Tethering APEX and live BPF programs/maps intact. The earlier guest Tethering substitution is retired because actual binaries show twelve extra guest-only BPF map definitions and different program instructions. File names alone are not an ABI guarantee.

The uploaded local test pair was Project Infinity-X 4.2 a05m (API 37, CP2A.260605.016) and OriginOS 7 PD2609MA. The host connectivity module directly references two methods absent from the guest framework:
- `NetworkPolicyManager.registerAllowedTransportsCallback`
- `NetworkPolicyManager.notifyDenylistChanged`

`OriginOsNetworkPolicyBridge.java` uses the matching donor binaries supplied locally by the developer. It adds the real callback registration, Binder callbacks, UID policy snapshot/update, VPN lockdown restore, and denylist reporting. It keeps Vivo's existing Binder transactions 27 and 28, adds transaction 29, and requires system UID for denylist reporting. Legacy listeners not interested in the new callback retain the default callback implementation; the actual new callback proxy receives the real events. It rejects the REJECT_ALL policy bit rather than pretending that Vivo's distinct restricted-networking mode implements it. This isn't a complete port of all Lineage-derived policy features.

## Offline reproduction
Use Java 17, Google's smali-dexlib2 3.0.3 with its dependency jars, and Android SDK zipalign. The input directory is an extracted archive created by `collect_originos_abi.sh`; inputs are exact-hash-checked. The source does not distribute donor or guest ROM binaries.

```sh
javac -cp "$DEXLIB_CLASSPATH" scripts/OriginOsNetworkPolicyBridge.java scripts/OneOSAudit.java scripts/OneOSRefs.java
java -Xmx3g -cp "scripts:$DEXLIB_CLASSPATH" OriginOsNetworkPolicyBridge "$ABI_DIR" "$NEW_OUT" "$ZIPALIGN"
java -Xmx2g -cp "scripts:$DEXLIB_CLASSPATH" OneOSAudit "$ABI_DIR/guest/framework" "$NEW_OUT"
java -Xmx2g -cp "scripts:$DEXLIB_CLASSPATH" OneOSRefs "$ABI_DIR/host/framework" "$NEW_OUT" "$ABI_DIR/host/javalib"
```

Results on the original ROM inputs: all 62,055 original class definitions and member signatures preserved, zero newly unresolved internal policy method/field references, two missing direct host framework method references reduced to zero, twelve DEX checksum checks passed, ZIP alignment verified. These do not establish ART/runtime compatibility.

**Stock services.jar output is diagnostic only. It lacks OneOS's mandatory data isolation and device guards. Never mount it in an actual session.** For a future guarded candidate, pass the exact already-guarded OneOS `services_patched.jar` as a fourth argument; the builder refuses it if the target service class has a different canonical DEX fingerprint. This preserves other guarded classes. Verify all package guards, signatures, SHA-256 manifests, guest data isolation, and ART boot/runtime policy behavior before integrating a new signed package. Do not update the host ROM or disable network security to make this test pass.

No APK, release, package manifest, or production branch was changed by this experiment.


## Exact guarded input verified

The supplied services_patched.jar SHA-256 matches the pinned OriginOS r26 manifest:
`f1f8eaf66dbfe6702b320612c7157fec6b5da3d5e74d1b5df05b95270827a6ea`.
The canonical NetworkPolicyManagerService class fingerprint matches the stock guest, permitting a targeted merge without discarding other guards.

Guarded candidate hashes:
- framework.jar: `87f94e1a2dd13ec9a7989d13fcc21eb2492d610096e45f5457eef23180436df1`
- services.jar: `35803e21abc23570ed60126e4ae62f2e34517abb4905048454c4372db15a7bbc`

The guarded run preserves 62,061 unique original class definitions and their member signatures, passes the 12 DEX checksum checks, and has no newly unresolved internal policy references or direct missing host framework method references. `OriginOsGuardAudit.java` additionally compares canonical encodings of all unrelated classes (39,233 framework + 22,889 guarded services, counted per JAR), plus 156 non-DEX ZIP entries. All match. This does not verify ART execution, actual network policy behavior, or a successful boot.

## Private build preparation (not a production release)

The maintainer may run `scripts/prepare_originos_a05_experiment.py --root <isolated OneOS build copy> --candidate-dir <guarded candidate directory> --check` **after** the usual custom-ROM patches have been applied to that isolated copy. Omit --check to prepare the copy. The helper pins the candidate files, preserves all other guard entries, and packs only the three private OriginOS files into the existing signed manifest/index mechanism. It does not modify the checked-in production package set or publish a release. The generated guest startup gate requires A05-F, SDK 37, the matching host framework/services/connectivity and exact stock guest inputs. The bridge framework mounts inside the guest without changing the host camera or Tethering module. Other OriginOS profiles are rejected in this private build. Build with the original project's release key and run the full APK staging integrity checks; do not install raw JARs, bypass verification, or publish this test as an update.

The input checks and source anchors passed against the supplied files and repository snapshot; the generated shell passes bash -n. A fully signed APK has **not** been built, and device testing is still required. The private candidate binary pair is not checked into GitHub.

## Signed A05 test prerelease build

The experimental branch can reconstruct the same class bodies and resources from the two exact, already published OneOS overlay JARs with small class-level Zstandard deltas. No uploaded ROM JAR or donor archive is checked into GitHub. The original 0.5.77–0.5.81 replay removed two Vivo helper classes and restored stock guest camera/telephony/configuration classes. Its 39,247 framework and 22,890 guarded services class definitions and 156 non-DEX resources matched the earlier candidate. The home-start regression correction below supersedes that framework replay; the services replay remains unchanged. The replay uses deterministic ZIP metadata and separately pinned output SHA-256 hashes; --public-replay selects these exact hashes when preparing the isolated build.

The branch-specific workflow rebuilds and verifies the exact inputs, requires the existing permanent signing certificate, runs the signed APK staging audit and publishes only a separately named prerelease, not latest, with no updater manifest. The Android host and OriginOS guest bytes are checked before either JAR can be mounted in the guest. Device/ART boot and network policy behavior remain unverified.

## Home-start regression correction

A05 logs from 0.5.81 show that the network-policy bridge mounted, ART compiled,
and SystemServer started ActivityManager and PackageManager. The captured
SystemServer crash is a NullPointerException at ActivityStarter.executeRequest
line 2433 on IVivoMultiWindowManager.isInMinimizedMultiWindow() while
startHomeOnAllDisplays runs. This is the same failure documented in
OneOS-source/docs/originos.md, first runs item 5. The original replay delta
replaced VivoMwUtils and other Vivo-only compatibility classes with stock bodies,
removing upstream's existing multi-window initialization guard even though it
is unrelated to the AOSP camera/IMS Binder ABI.

The public replay now keeps the published original VivoMwUtils, FtFeature,
QoSFeature, VivoConfigStoreHelper, FtDeviceInfo, VivoJavaJsonOperate and both
OneOSVivo helper definitions. This preserves the multi-window manager creation
flag, staged feature list, software blur support, phone-type handling and
missing Vivo camera-config timeout guard. No change to the camera Binder
mapping, network-policy replacements, services delta, host graphics, staged
data-isolation guards, kernel or host tethering. The original pinned delta
is still verified in full before excluding these six replacements and two
removals. The replay verifies canonical equality of all unaffected classes and
non-DEX resources with the published guarded input, and verifies that the
retained replacements match the old audited delta exactly. It checks the
multi-window initializer's true flag before and after the replay.

New public replay framework SHA-256 (UTC):
`f110fd285631e7db0cb73de92dcf58dd5ce67eac345d3dec4a0173434437e9be`

The initial local pin used Europe/Istanbul's historical UTC+02:00 ZIP timestamps. The CI replay uses UTC; reconstructing the same audited framework locally with UTC reproduced its exact hash. Changing only the DOS timestamps in the local and central ZIP headers reproduces the old pin. Java's time zone is now explicitly pinned to UTC. The old services output hash remains unchanged. Static verification does not
establish device boot or runtime correctness; other compatibility failures may
remain.
