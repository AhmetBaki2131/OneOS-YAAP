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

## Installable diagnostic build

The health-guard branch now builds a signed OneOS diagnostic APK as a CI artifact
only, not a release. Before attempting the guest transition, its callback probe
registers its own standard listener, observes for up to eight seconds, reports
a real sample if received, and unregisters. A separate process timeout remains.
Fixture Android ABI declarations are compile-only; CI checks that no Android
mock definitions enter the device DEX. The original mandatory Health capability
gate remains unchanged and will refuse the known missing Samsung extension.
No Samsung callback adapter, guest BatteryService patch, or ROM boot fix is
provided. Do not use this build as a boot-ready release. Device behavior is
unverified until a real observation log is obtained.

## N28 kernel observation and enum provenance

Source: samsung-a05m/android_kernel_samsung_a05m-device_modules, lineage-24.0,
`drivers/power/supply/mtk-battery-manager.c` (blob e0d318d62eae7d76d9d16c87bf0f8fba09f8417a),
`mtk_charger.h` and `mtk_battery.h`. The reported device exposes the N28
battery attributes. The read-only kernel observation collects eleven battery
attributes and OTG online status, separately interpreting only the verified
N28 cable and adapter enum labels. Code 1 is NONE in the cable enum and
NO_ADAPTER in the adapter enum. The new_charge_type string is not evidence
of charging; its source derives Fast/Slow from battery current. Source
revision is not proven identical to the installed kernel. These observations
are not a verified Samsung HAL ABI mapping. Raw event masks, raw voltage and
signed current are logged without conversion. Missing or malformed values
remain unavailable. The mandatory Health capability and thermal gates remain.
The original stock A05 Samsung Health HAL implementation is needed to verify
which kernel fields and enum domains populate SehHealthInfo, including all
additional flags. No guest BatteryService adaptation or boot fix is shipped.

## Full standard callback integration primitive (source-only branch)

The supplied OneUI95 services.jar defines a standard HealthInfo with 27
instance fields, including diskStats, storageInfos, batteryHealthData and
hingeInfos. The previous scalar snapshot omitted those four complex fields.
The new openRaw() callback primitive forwards the original HealthInfo object
synchronously after validation, without reconstructing it or synthesizing any
Samsung fields. Consumers must treat the original event as read-only and not
retain it. The fixture tests verify identity and preservation of all four
complex fields, invalid-event rejection and unregistration. Empty fixture
classes are compile/test only and not device implementations. Existing map
consumer remains supported. This branch is intentionally not included in the
APK build trigger. No Samsung BatteryService wiring, mandatory gate changes,
service replacement, or device boot validation is included.
