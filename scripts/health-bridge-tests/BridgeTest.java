import android.os.*;
import android.hardware.health.*;
import java.util.Map;
public class BridgeTest {
    static class Mock implements IBinder,IHealth {
        boolean alive=true; String descriptor="android.hardware.health.IHealth"; HealthInfo data=new HealthInfo(); boolean fail;
        IBinder extension;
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
        if(x.size()!=13 || !x.get("batteryLevel").equals(30) || !x.get("batteryVoltageMillivolts").equals(3810) || !x.get("batteryTemperatureTenthsCelsius").equals(325) || !x.get("batteryCurrentMicroamps").equals(-424000) || !x.get("batteryPresent").equals(true))throw new AssertionError(x);
        System.out.println("PASS: original units, sign and values preserved");
        m.data.batteryLevel=31; if(!OneOSHealthBridge.read().get("batteryLevel").equals(31))throw new AssertionError("stale");System.out.println("PASS: fresh readings, no cached fallback");
        m.data.batteryLevel=101;reject("invalid percentage",()->OneOSHealthBridge.read());m.data.batteryLevel=31;
        m.alive=false;reject("dead binder",()->OneOSHealthBridge.read());m.alive=true;
        m.descriptor="wrong";reject("wrong descriptor",()->OneOSHealthBridge.read());m.descriptor="android.hardware.health.IHealth";
        m.fail=true;reject("HAL call failure",()->OneOSHealthBridge.read());m.fail=false;
        m.data=null;reject("missing snapshot",()->OneOSHealthBridge.read());
        ServiceManager.current=null;reject("missing HAL",()->OneOSHealthBridge.read());
    }
}
