# A05 / One UI 9.5 beta 2 preparation (not a live boot result)

Exact reviewed donor: S948BXXU6ZZKU. Exact host: A05 Android 17
Infinity-X/YAAP framework, services and retained Tethering module (pins in
the preparation script). Other host builds are rejected. The One UI set
adds the image's actual signed LifeGuard APEX; both its boot and service
classpath fragments were inspected. The module must be staged and mounted,
not replaced with a fabricated initializer.

Version 0.5.125 was refused three times at runner, exit 137 (SIGKILL; memory pressure is suspected, not proven). The follow-up prebuilds both framework and services on CI from their pinned guarded inputs, audits all unrelated classes and checks that both fsverity methods dispatch through OneOSInstalldCodes. The existing YAAP host table therefore remains in use. The on-device step requires the exact staged service and image hashes, verifies the bundled JAR digests and uses only a dependency-free 32 MiB heap reader to hash the original framework without mounting or writing the image. Unexpected host-specific guard variants remain rejected, not silently replaced.

## Offline results

- All 3 missing retained-connectivity references resolve after the bridge.
- Preserved all 33 original NetworkPolicyManager Binder transactions and
  all 7 listener transactions. The new transactions are 34 and 8.
- All 46,477 unrelated guarded framework classes and all 21,224 unrelated
  guarded service classes have identical canonical DEX contents.
- All 160 non-DEX ZIP entries unchanged. Existing guards remain in place.
- Every changed class has no newly unresolved internal member reference.
- The read-only stock framework check passed against a synthetic ext4
  fixture using the exact stock JAR. SHA-256 of the fixture did not change.
- The prepared runner compiled to one standalone Android DEX.
- Camera client: all 54 supported Java camera service/device-user
  transactions now use the measured host codes. 20 corrected; 15
  unsupported Samsung calls fail explicitly before sending Binder traffic.
- Native ARM64 client: the same 20 corrected and 12 remaining absent
  OEM transactions redirected to UNKNOWN_TRANSACTION (three already
  guarded). Verified every native client code in the resulting library.
- Host and staged Java/native CameraCompatibilityInfo use the five-field
  parcel. Existing camera callback codes 1–8 already match.
- IInstalld is already resolved through OneOSInstalldCodes from the
  measured live host table; not a raw Stub-to-Stub transaction mismatch.
- Guarded output SHA-256:
  - framework: 632feaafb40c137421a0418223791d5f7bcc7b375fb9079b75461529ef3a111d
  - services: a2f4a84f31874182480a64007e5fc7caa21b241f9091fe60b6ed8e9fee6736d2

No device launch, flash or partition write was performed. No thermal,
CPU/GPU or security guard changes. No claims of live network, audio,
camera, ART, native graphics or telephony success. The raw Binder
comparison still shows camera, installd and vold code differences; camera client discrepancies are now addressed; others are covered by existing guard/daemon architecture. Native vendor modules,
real mounted classpaths and exact live service contracts are not included
in the provided framework/host-connectivity inputs, so do not invent a
HAL patch or declare those features tested.

The preparation branch produces a separate, non-latest experimental beta after the signed APK and offline audits pass. The normal experimental release branch is not changed.
