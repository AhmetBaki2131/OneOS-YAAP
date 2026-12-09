import java.lang.reflect.Field;
import java.util.LinkedHashMap;
import java.util.Map;

/** Read-only standard Android Health HAL diagnostic adapter. Not a Samsung Binder service. */
public final class OneOSHealthBridge {
    private static final String SERVICE = "android.hardware.health.IHealth/default";
    private static final String DESCRIPTOR = "android.hardware.health.IHealth";
    private static final String[] INTS = {"batteryLevel", "batteryVoltageMillivolts",
        "batteryTemperatureTenthsCelsius", "batteryCurrentMicroamps", "batteryStatus",
        "batteryHealth", "batteryChargeCounterUah", "batteryCapacityLevel",
        "batteryCurrentAverageMicroamps", "batteryCycleCount", "batteryFullChargeUah", "batteryFullChargeDesignCapacityUah",
        "maxChargingCurrentMicroamps", "maxChargingVoltageMicrovolts", "chargingState", "chargingPolicy"};
    private static final String[] BOOLS = {"batteryPresent", "chargerAcOnline",
        "chargerUsbOnline", "chargerWirelessOnline", "chargerDockOnline"};

    public static Map<String,Object> read() throws ReflectiveOperationException {
        Class<?> manager = Class.forName("android.os.ServiceManager");
        Class<?> binder = Class.forName("android.os.IBinder");
        Object remote = manager.getMethod("checkService", String.class).invoke(null, SERVICE);
        if (remote == null || !Boolean.TRUE.equals(binder.getMethod("pingBinder").invoke(remote))
                || !DESCRIPTOR.equals(binder.getMethod("getInterfaceDescriptor").invoke(remote))) {
            throw new IllegalStateException("Standard Health HAL unavailable or wrong descriptor");
        }
        Class<?> health = Class.forName(DESCRIPTOR);
        Object proxy = Class.forName(DESCRIPTOR + "$Stub").getMethod("asInterface", binder).invoke(null, remote);
        if (proxy == null) throw new IllegalStateException("No Health HAL interface");
        return snapshot(health.getMethod("getHealthInfo").invoke(proxy));
    }

    static Map<String,Object> snapshot(Object info) throws ReflectiveOperationException {
        if (info == null || !info.getClass().getName().equals("android.hardware.health.HealthInfo")) {
            throw new IllegalStateException("Missing or incompatible HealthInfo");
        }
        Map<String,Object> fields = new LinkedHashMap<>();
        for (String key : INTS) fields.put(key, get(info, key, int.class));
        for (String key : BOOLS) fields.put(key, get(info, key, boolean.class));
        fields.put("batteryChargeTimeToFullNowSeconds", get(info, "batteryChargeTimeToFullNowSeconds", long.class));
        fields.put("batteryTechnology", get(info, "batteryTechnology", String.class));
        // No conversion or substitution: INVALID and -1 retain their HAL meaning.
        int level = (Integer) fields.get("batteryLevel");
        if (level < 0 || level > 100) throw new IllegalStateException("Invalid batteryLevel; no snapshot produced");
        return java.util.Collections.unmodifiableMap(fields);
    }

    private static Object get(Object info, String key, Class<?> type) throws ReflectiveOperationException {
        Field f = info.getClass().getField(key);
        if (f.getType() != type) throw new IllegalStateException("Incompatible field: " + key);
        return f.get(info);
    }

    public static void main(String[] args) {
        try {
            if (args.length != 0) throw new IllegalArgumentException("No arguments accepted");
            Map<String,Object> data = read();
            System.out.println("OneOSHealthBridge: read-only snapshot; NOT a safety decision");
            data.forEach((k,v) -> System.out.println(k + "=" + v));
        } catch (ReflectiveOperationException | RuntimeException ex) {
            System.err.println("OneOSHealthBridge: unavailable: " + ex.getClass().getSimpleName());
            System.exit(3);
        }
    }
}
