import android.hardware.health.HealthInfo;
import android.hardware.health.IHealth;
import android.hardware.health.IHealthInfoCallback;
import android.os.RemoteException;
import java.util.Map;
import java.util.Objects;
import java.util.function.Consumer;

/**
 * Offline prototype of a standard Android Health HAL event subscription.
 * Used by the diagnostic-only preflight; not wired into BatteryService.
 * Interface version/hash were read from the pinned A05 host services.jar.
 * Does not issue update/charging commands or construct Samsung HealthInfo.
 */
public final class StandardHealthSubscription implements AutoCloseable {
    private final IHealth service;
    private final Object gate = new Object();
    private boolean active = true;
    private final IHealthInfoCallback callback;

    private StandardHealthSubscription(IHealth service, Consumer<HealthInfo> sink,
                                       Consumer<Exception> errors) {
        this.service = Objects.requireNonNull(service);
        Objects.requireNonNull(sink);
        Objects.requireNonNull(errors);
        callback = new IHealthInfoCallback.Stub() {
            @Override public int getInterfaceVersion() { return 5; }
            @Override public String getInterfaceHash() {
                return "33ada6818419126ab45a0ca13d57ffa3cc59a2dd";
            }
            @Override public void healthInfoChanged(HealthInfo info) {
                synchronized (gate) {
                    if (!active) return;
                    try {
                        OneOSHealthBridge.snapshot(info); // validation only; never reconstruct HealthInfo
                        sink.accept(info); // synchronously forward the original HAL event
                    } catch (ReflectiveOperationException | RuntimeException e) {
                        // Report invalid or inaccessible data, never replace it.
                        errors.accept(e);
                    }
                }
            }
        };
    }

    public static StandardHealthSubscription open(IHealth service,
             Consumer<Map<String,Object>> sink, Consumer<Exception> errors) throws RemoteException {
        Objects.requireNonNull(sink);
        return openRaw(service, info -> {
            try {
                sink.accept(OneOSHealthBridge.snapshot(info));
            } catch (ReflectiveOperationException e) {
                errors.accept(e);
            }
        }, errors);
    }

    /**
     * Synchronous, read-only consumer of the complete original HealthInfo.
     * The consumer must not mutate or retain the mutable event object.
     * This is a standard HAL callback API, not a replacement BatteryService.
     */
    public static StandardHealthSubscription openRaw(IHealth service,
             Consumer<HealthInfo> sink, Consumer<Exception> errors) throws RemoteException {
        StandardHealthSubscription s = new StandardHealthSubscription(service, sink, errors);
        try {
            service.registerCallback(s.callback);
            return s;
        } catch (RemoteException | RuntimeException e) {
            try { s.close(); }
            catch (RemoteException | RuntimeException cleanup) { e.addSuppressed(cleanup); }
            throw e;
        }
    }

    @Override public void close() throws RemoteException {
        synchronized (gate) {
            if (!active) return;
            active = false;
        }
        service.unregisterCallback(callback);
    }
}
