# One UI 9.5 A05 health HAL investigation — offline only

Session 146c9453f8ef913b (0.5.127) shows BatteryService startup failure at
HealthRegCallbackAidl.onRegistration, after the standard IHealth service is found.
The Samsung ISehHealth extension is null. Inspection of the supplied stock
services.jar (sha256 e6b60abf482d3981f22ff68380294bbf1bd3a5c23fe1c72a023e17d1f4a7c90d)
shows HealthServiceWrapperAidl obtains it using IBinder.getExtension, then
calls the Samsung-specific registration method. The A05 host services.jar
(sha256 7b7ce38bb402238953ee12f9315092db9e9b966d2145cac8543a4486d2fa112e)
registers the standard IHealthInfoCallback instead. The 27 ordinary HealthInfo
instance fields have matching names and types; this does not establish matching
parcel behavior or safe values for the additional Samsung-only fields.

This branch adds only a preflight capability check before host shutdown. It
does not repair guest BatteryService, change battery values, simulate an
extension, skip registration, change charging policy, or disable shutdown
protections. The read-only probe was compiled and tested against five JVM
mock cases (present, missing, no extension, wrong descriptor, dead extension).
Android ART, SELinux access, full ABI and actual charging behavior remain untested.
The production experimental branch and releases are unchanged. Do not publish
this branch as a boot fix.

## Prototype integration

OneOSHealthBridge.java is compiled alongside the capability probe into the signed
preparation runner when this branch is built. The probe now reads 23 standard scalar
fields using getHealthInfo() and logs their original values, before checking the
Samsung extension. The existing missing-extension refusal remains mandatory.
No Samsung callback, Binder registration, fake health flags, shutdown policy
changes or boot fix are included. JVM fixture tests are separate from device code.
The dedicated health-bridge workflow is test-only: no APK release or signing.

## Extended standard field audit

The 23 scalar field names and types were cross-checked against the supplied host
and guest services.jar HealthInfo classes: 16 int, 5 boolean, 1 long, 1 String.
Four complex fields (diskStats, storageInfos, batteryHealthData and hingeInfos)
are not exported by this diagnostic, to avoid logging unnecessary nested data.
The host framework services.jar is added to the diagnostic classpath since the
health AIDL classes occur there in the supplied A05 files. No guest service or
HAL callback is substituted. This is still not a BatteryService boot repair.

## Standard HAL callback prototype

The host HealthRegCallbackAidl$HalInfoCallback implements the standard
IHealthInfoCallback ABI, version 5 and hash
33ada6818419126ab45a0ca13d57ffa3cc59a2dd, from the pinned host services.jar.
The new offline StandardHealthSubscription subscribes to that interface,
validates each event with the existing 23-field snapshot reader, and removes
its own callback on close. Tests exercise repeated events, invalid/missing
input, late events, and registration failure. This is a fixture-only build;
no runtime guest service, real Android callback test, Samsung extra-field
adaptation, charging changes or boot fix is included. The fail-closed preflight
and production branch remain unchanged.
