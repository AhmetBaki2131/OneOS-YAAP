import android.hardware.health.*;
import android.os.*;
import java.util.*;
public final class SubscriptionTest {
    static class Hal extends BridgeTest.Mock {
        IHealthInfoCallback callback;
        int registrations, unregistrations;
        boolean rejectRegistration;
        @Override public void registerCallback(IHealthInfoCallback c) throws RemoteException {
            registrations++; callback=c;
            if(rejectRegistration)throw new RemoteException("registration failure");
        }
        @Override public void unregisterCallback(IHealthInfoCallback c) {
            if(callback!=c)throw new AssertionError("different callback");
            unregistrations++;
        }
        void send(int level,int current) throws RemoteException {
            data.batteryLevel=level; data.batteryCurrentMicroamps=current;
            callback.healthInfoChanged(data);
        }
    }
    static void check(boolean b,String message){if(!b)throw new AssertionError(message);System.out.println("PASS: "+message);}
    public static void main(String[] args)throws Exception{
        Hal h=new Hal();
        List<Map<String,Object>> events=new ArrayList<>();
        List<Exception> errors=new ArrayList<>();
        StandardHealthSubscription s=StandardHealthSubscription.open(h,events::add,errors::add);
        check(h.registrations==1,"single callback registration");
        check(h.callback.getInterfaceVersion()==5 && h.callback.getInterfaceHash().equals("33ada6818419126ab45a0ca13d57ffa3cc59a2dd"),"pinned host callback ABI");
        h.send(22,-1136600);h.send(21,-123400);
        check(events.size()==2 && events.get(0).get("batteryLevel").equals(22) && events.get(1).get("batteryLevel").equals(21) && events.get(0).get("batteryCurrentMicroamps").equals(-1136600),"distinct events and original signed units");
        h.send(101,0);
        check(errors.size()==1 && events.size()==2,"invalid input produces error, no synthetic event");
        h.callback.healthInfoChanged(null);
        check(errors.size()==2 && events.size()==2,"missing input produces error");
        s.close();s.close();h.send(20,-1000);
        check(h.unregistrations==1 && events.size()==2,"unregister once and ignore late events");
        Hal bad=new Hal();bad.rejectRegistration=true;
        try { StandardHealthSubscription.open(bad,events::add,errors::add);throw new AssertionError("expected failure"); }
        catch(RemoteException expected){check(bad.unregistrations==1,"registration failure cleanup");}
    }
}
