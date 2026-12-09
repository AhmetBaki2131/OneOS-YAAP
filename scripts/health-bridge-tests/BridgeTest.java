import android.os.*;
import android.hardware.health.*;
import java.util.Map;
public class BridgeTest {
    static class Mock implements IBinder,IHealth {
        boolean alive=true; String descriptor="android.hardware.health.IHealth"; HealthInfo data=new HealthInfo(); boolean fail;
        IBinder extension;
        public void registerCallback(IHealthInfoCallback c) throws RemoteException { throw new UnsupportedOperationException(); }
        public void unregisterCallback(IHealthInfoCallback c) throws RemoteException { throw new UnsupportedOperationException(); }
        public boolean pingBinder(){return alive;} public String getInterfaceDescriptor(){return descriptor;}
        public IBinder getExtension(){return extension;}
        public HealthInfo getHealthInfo(){if(fail)throw new IllegalStateException("dead");return data;}
    }
    interface Check { void run() throws Exception; }
    static void reject(String name,Check x)throws Exception {try{x.run();}catch(ReflectiveOperationException|IllegalStateException e){System.out.println("PASS: "+name);return;}throw new AssertionError(name);}
    public static void main(String[] args)throws Exception {
        Mock m=new Mock(); ServiceManager.current=m;
        m.data.batteryLevel=30; m.data.batteryVoltageMillivolts=3810; m.data.batteryTemperatureTenthsCelsius=325; m.data.batteryCurrentMicroamps=-424000; m.data.batteryPresent=true;
        Map<String,Object> x=OneOSHealthBridge.read();
        if(x.size()!=23 || !x.get("batteryLevel").equals(30) || !x.get("batteryVoltageMillivolts").equals(3810) || !x.get("batteryTemperatureTenthsCelsius").equals(325) || !x.get("batteryCurrentMicroamps").equals(-424000) || !x.get("batteryPresent").equals(true))throw new AssertionError(x);
        System.out.println("PASS: original units, sign and values preserved");
        m.data.batteryCurrentAverageMicroamps=-123400;
        m.data.batteryCycleCount=100;
        m.data.batteryFullChargeUah=4900000;
        m.data.batteryFullChargeDesignCapacityUah=5000000;
        m.data.maxChargingCurrentMicroamps=0;
        m.data.maxChargingVoltageMicrovolts=0;
        m.data.chargingState=0; m.data.chargingPolicy=0;
        m.data.batteryChargeTimeToFullNowSeconds=-1L;
        m.data.batteryTechnology="Li-ion";
        Map<String,Object> extended=OneOSHealthBridge.read();
        if(extended.size()!=23 || !extended.get("batteryCurrentAverageMicroamps").equals(-123400)
            || !extended.get("batteryCycleCount").equals(100)
            || !extended.get("batteryFullChargeUah").equals(4900000)
            || !extended.get("batteryFullChargeDesignCapacityUah").equals(5000000)
            || !extended.get("maxChargingCurrentMicroamps").equals(0)
            || !extended.get("maxChargingVoltageMicrovolts").equals(0)
            || !extended.get("chargingState").equals(0)
            || !extended.get("chargingPolicy").equals(0)
            || !extended.get("batteryChargeTimeToFullNowSeconds").equals(-1L)
            || !extended.get("batteryTechnology").equals("Li-ion"))throw new AssertionError(extended);
        System.out.println("PASS: 10 extended standard fields, unknown time and raw enum values preserved");
        m.data.batteryLevel=31; if(!OneOSHealthBridge.read().get("batteryLevel").equals(31))throw new AssertionError("stale");System.out.println("PASS: fresh readings, no cached fallback");
        m.data.batteryLevel=101;reject("invalid percentage",()->OneOSHealthBridge.read());m.data.batteryLevel=31;
        m.alive=false;reject("dead binder",()->OneOSHealthBridge.read());m.alive=true;
        m.descriptor="wrong";reject("wrong descriptor",()->OneOSHealthBridge.read());m.descriptor="android.hardware.health.IHealth";
        m.fail=true;reject("HAL call failure",()->OneOSHealthBridge.read());m.fail=false;
        m.data=null;reject("missing snapshot",()->OneOSHealthBridge.read());
        ServiceManager.current=null;reject("missing HAL",()->OneOSHealthBridge.read());
    }
}
