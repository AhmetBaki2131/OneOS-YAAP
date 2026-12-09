import java.nio.file.*;
import java.util.Map;
import java.util.Comparator;
public final class A05HealthKernelObservationTest {
    private static void check(boolean ok, String label) {
        if (!ok) throw new AssertionError(label);
        System.out.println("PASS: " + label);
    }
    public static void main(String[] args) throws Exception {
        Path root=Files.createTempDirectory("oneos-health-fixture");
        try {
            Path b=Files.createDirectory(root.resolve("battery"));
            Files.createDirectory(root.resolve("otg"));
            Files.writeString(b.resolve("batt_charging_source"),"1\n");
            Files.writeString(b.resolve("online"),"1\n");
            Files.writeString(b.resolve("batt_current_ua_now"),"-642000\n");
            Files.writeString(b.resolve("batt_vol"),"3778000\n");
            Files.writeString(b.resolve("batt_misc_event"),"0\n");
            Files.writeString(b.resolve("batt_current_event"),"0\n");
            Files.writeString(b.resolve("charging_type"),"NONE\n");
            Files.writeString(b.resolve("new_charge_type"),"Slow\n");
            Files.writeString(root.resolve("otg/online"),"OFF\n");
            Map<String,String> observed=A05HealthKernelObservation.read(root);
            check("NONE".equals(observed.get("cable_code_label")) &&
                "NO_ADAPTER".equals(observed.get("adapter_code_label")),
                "code 1 means no cable and no adapter, not charging");
            check("-642000".equals(observed.get("battery/batt_current_ua_now")) &&
                "3778000".equals(observed.get("battery/batt_vol")),
                "signed raw current and original voltage units preserved");
            check("0".equals(observed.get("battery/batt_misc_event")) &&
                "0".equals(observed.get("battery/batt_current_event")),
                "event masks remain raw and are not decoded as Samsung flags");
            check("Slow".equals(observed.get("battery/new_charge_type")) &&
                "NONE".equals(observed.get("cable_code_label")),
                "Slow label does not establish charging");
            check("UNAVAILABLE".equals(observed.get("battery/hv_charger_status")),
                "missing fields never become fake zeroes");
            Files.writeString(b.resolve("batt_charging_source"),"99\n");
            Files.writeString(b.resolve("online"),"99\n");
            Files.writeString(b.resolve("batt_current_event"),"0\nforged=1");
            observed=A05HealthKernelObservation.read(root);
            check("UNMAPPED".equals(observed.get("cable_code_label")) &&
                "UNMAPPED".equals(observed.get("adapter_code_label")) &&
                "UNAVAILABLE".equals(observed.get("battery/batt_current_event")),
                "unknown codes and malformed fields remain untrusted");
            check("PDIC".equals(A05HealthKernelObservation.cableLabel("19")) &&
                "PDIC_APDO".equals(A05HealthKernelObservation.cableLabel("38")) &&
                "USB_CDP".equals(A05HealthKernelObservation.adapterLabel("4")),
                "known enums retain separate source meanings");
        } finally {
            try(var paths=Files.walk(root)){
                for(Path p:paths.sorted(Comparator.reverseOrder()).toArray(Path[]::new)) Files.delete(p);
            }
        }
    }
}
