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
