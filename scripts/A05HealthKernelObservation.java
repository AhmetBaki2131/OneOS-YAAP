import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.LinkedHashMap;
import java.util.Collections;
import java.util.Map;

/**
 * A05 N28 kernel observations. Read-only diagnostics; never feed these
 * values into Samsung HealthInfo or use them to make charging decisions.
 */
public final class A05HealthKernelObservation {
    private static final Path ROOT = Path.of("/sys/class/power_supply");
    private static final String[] BATTERY_FIELDS = {
        "batt_current_event", "batt_misc_event", "hv_charger_status",
        "batt_charging_source", "batt_current_ua_now", "charging_type",
        "new_charge_type", "direct_charging_status", "online", "batt_temp", "batt_vol"
    };

    static Map<String,String> read(Path root) {
        Map<String,String> out = new LinkedHashMap<>();
        for (String name : BATTERY_FIELDS) {
            out.put("battery/" + name, readField(root.resolve("battery").resolve(name)));
        }
        out.put("otg/online", readField(root.resolve("otg/online")));
        out.put("cable_code_label", cableLabel(out.get("battery/batt_charging_source")));
        out.put("adapter_code_label", adapterLabel(out.get("battery/online")));
        return Collections.unmodifiableMap(out);
    }

    private static String readField(Path file) {
        try (java.io.InputStream input = Files.newInputStream(file)) {
            byte[] data = input.readNBytes(128);
            if (data.length >= 128) return "UNAVAILABLE";
            String s = new String(data, StandardCharsets.US_ASCII).trim();
            return s.matches("[A-Za-z0-9_ +.\\-]{1,64}") ? s : "UNAVAILABLE";
        } catch (IOException | SecurityException e) {
            return "UNAVAILABLE";
        }
    }

    // SEC_BATTERY_CABLE_* from the N28 mtk_charger.h, NOT power-supply online.
    static String cableLabel(String code) {
        switch (code) {
            case "0": return "UNKNOWN";
            case "1": return "NONE";
            case "3": return "TA";
            case "4": return "USB";
            case "5": return "USB_CDP";
            case "6": return "9V_TA";
            case "19": return "PDIC";
            case "38": return "PDIC_APDO";
            default: return "UNMAPPED";
        }
    }

    // Distinct N28 online_show adapter enum from mtk_battery.h.
    static String adapterLabel(String code) {
        switch (code) {
            case "0": return "NO_IMPLEMENT";
            case "1": return "NO_ADAPTER";
            case "3": return "AC_ADAPTER";
            case "4": return "USB_CDP";
            default: return "UNMAPPED";
        }
    }

    static void log() {
        read(ROOT).forEach((k,v) -> System.out.println("OneOSHealthKernel: " + k + "=" + v));
    }
}
