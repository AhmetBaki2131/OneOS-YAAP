import android.os.*;
public final class CapabilityFixture {
    public static void main(String[] args) {
        BridgeTest.Mock health=new BridgeTest.Mock();
        ServiceManager.current=health;
        health.data.batteryLevel=42;
        health.data.batteryVoltageMillivolts=3810;
        if (args[0].equals("present") || args[0].equals("wrong") || args[0].equals("dead")) {
            BridgeTest.Mock extension=new BridgeTest.Mock();
            extension.descriptor=args[0].equals("wrong") ? "wrong" : "vendor.samsung.hardware.health.ISehHealth";
            extension.alive=!args[0].equals("dead");
            health.extension=extension;
        }
        if(args[0].equals("invalid")) health.data.batteryLevel=101;
        if(args[0].equals("unavailable")) ServiceManager.current=null;
        OneOSHealthCapabilityProbe.main(new String[0]);
    }
}
