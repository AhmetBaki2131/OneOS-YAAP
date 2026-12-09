import android.hardware.health.*;
import android.os.RemoteException;
public final class CallbackProbeTest {
    static class Hal extends SubscriptionTest.Hal {
        final boolean emit;
        Hal(boolean emit) { this.emit = emit; }
        @Override public void registerCallback(IHealthInfoCallback c) throws RemoteException {
            super.registerCallback(c);
            if (emit) send(22,-1136600);
        }
    }
    public static void main(String[] args) throws Exception {
        Hal valid = new Hal(true);
        if (!OneOSHealthCallbackProbe.observe(valid,100) || valid.unregistrations != 1)
            throw new AssertionError("valid event or cleanup");
        Hal silent = new Hal(false);
        if (OneOSHealthCallbackProbe.observe(silent,5) || silent.unregistrations != 1)
            throw new AssertionError("timeout or cleanup");
        System.out.println("PASS: bounded callback observation and cleanup");
    }
}
