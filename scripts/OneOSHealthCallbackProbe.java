import android.hardware.health.IHealth;
import android.os.IBinder;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicBoolean;

/** Bounded, read-only observation of the real standard HAL callback. */
public final class OneOSHealthCallbackProbe {
    static boolean observe(IHealth service, long timeoutMillis) throws Exception {
        CountDownLatch done = new CountDownLatch(1);
        AtomicBoolean received = new AtomicBoolean(false);
        try (StandardHealthSubscription subscription = StandardHealthSubscription.open(service,
                fields -> {
                    if (received.compareAndSet(false, true)) {
                        fields.forEach((k,v) -> System.out.println("OneOSHealthCallback: " + k + "=" + v));
                        done.countDown();
                    }
                },
                error -> System.err.println("OneOSHealthCallback: invalid event: " + error.getClass().getSimpleName()))) {
            return done.await(timeoutMillis, TimeUnit.MILLISECONDS) && received.get();
        }
    }

    public static void main(String[] args) {
        try {
            if (args.length != 0) throw new IllegalArgumentException("no arguments expected");
            IBinder binder = (IBinder) Class.forName("android.os.ServiceManager")
                .getMethod("checkService", String.class)
                .invoke(null, "android.hardware.health.IHealth/default");
            if (binder == null || !binder.pingBinder()
                    || !"android.hardware.health.IHealth".equals(binder.getInterfaceDescriptor())) {
                throw new IllegalStateException("standard HAL unavailable");
            }
            IHealth health = IHealth.Stub.asInterface(binder);
            if (health == null) throw new IllegalStateException("no interface");
            if (!observe(health, 8000)) {
                System.err.println("OneOSHealthCallback: no valid event within observation window");
                System.exit(3);
            }
            System.out.println("OneOSHealthCallback: valid event received; listener unregistered");
            A05HealthKernelObservation.log();
        } catch (Exception | LinkageError ex) {
            System.err.println("OneOSHealthCallback: observation failed: " + ex.getClass().getSimpleName());
            System.exit(3);
        }
    }
}
