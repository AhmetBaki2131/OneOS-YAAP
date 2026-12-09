/** Read-only check of the exact Binder extension expected by the Samsung guest. */
public final class OneOSHealthCapabilityProbe {
    private static final String SERVICE = "android.hardware.health.IHealth/default";
    private static final String STANDARD = "android.hardware.health.IHealth";
    private static final String SAMSUNG = "vendor.samsung.hardware.health.ISehHealth";
    public static void main(String[] args) {
        try {
            if (args.length != 0) throw new IllegalArgumentException("no arguments expected");
            Class<?> manager = Class.forName("android.os.ServiceManager");
            Class<?> binder = Class.forName("android.os.IBinder");
            Object health = manager.getMethod("checkService", String.class).invoke(null, SERVICE);
            java.lang.reflect.Method descriptor = binder.getMethod("getInterfaceDescriptor");
            java.lang.reflect.Method ping = binder.getMethod("pingBinder");
            if (health == null || !STANDARD.equals(descriptor.invoke(health)) || !Boolean.TRUE.equals(ping.invoke(health))) {
                System.err.println("A05 health: standard Health service unavailable"); System.exit(3); return;
            }
            // Report a fresh read-only snapshot before checking the missing extension.
            // Never use this snapshot as a substitute for BatteryService callbacks.
            java.util.Map<String,Object> snapshot = OneOSHealthBridge.read();
            System.out.println("OneOSHealthBridge: standard HealthInfo snapshot verified (" + snapshot.size() + " fields); diagnostic only");
            snapshot.forEach((key,value) -> System.out.println("OneOSHealthBridge: " + key + "=" + value));
            Object extension = binder.getMethod("getExtension").invoke(health);
            if (extension == null || !SAMSUNG.equals(descriptor.invoke(extension)) || !Boolean.TRUE.equals(ping.invoke(extension))) {
                System.err.println("A05 health: Samsung extension unavailable; standard callback adaptation required"); System.exit(3); return;
            }
            System.out.println("A05 health: standard and Samsung extension descriptors present (capability check only)");
        } catch (ReflectiveOperationException | RuntimeException ex) {
            System.err.println("A05 health: capability check failed: " + ex.getClass().getSimpleName()); System.exit(3);
        }
    }
}
