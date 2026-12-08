package com.android.server.net;
import android.net.INetworkPolicyListener;
import android.os.RemoteException;
import android.util.Slog;
import java.util.Set;

/** Adapter for Samsung's own mobile (1) and Wi-Fi (2) firewall masks.
 * The host ConnectivityService receives actual rules, never an all-allow stub.
 * Samsung's enforcement and permission checks remain in the original service.
 */
public final class OneOSA05SamsungPolicy {
    private static final String TAG="OneOSA05Network";
    public static long allowedMask(int policy) {
        return 0x1ffL & ~(long)(policy & 3);
    }
    public static boolean blocked(NetworkPolicyManagerService svc,int uid) {
        Set<Integer> denied=svc.mDisallowedUidsDenylist;
        synchronized(denied) { return denied.contains(Integer.valueOf(uid)); }
    }
    public static void registered(NetworkPolicyManagerService svc, INetworkPolicyListener listener) {
        synchronized(NetworkPolicyManagerService.mFirewallPoliciesLock) {
            android.util.SparseIntArray rules=NetworkPolicyManagerService.mFirewallRules;
            int n=rules.size();
            int[] uids=new int[n]; long[] masks=new long[n];
            for(int i=0;i<n;i++){uids[i]=rules.keyAt(i);masks[i]=allowedMask(rules.valueAt(i));}
            if(!svc.mHandler.post(new Event(svc,listener,uids,masks)))
                Slog.w(TAG,"transport snapshot handler stopped");
        }
    }
    public static void changed(NetworkPolicyManagerService svc,int uid,int policy) {
        // Caller holds the existing Samsung firewall lock. Queue on its own handler.
        if(!svc.mHandler.post(new Event(svc,null,new int[]{uid},new long[]{allowedMask(policy)})))
            Slog.w(TAG,"transport update handler stopped");
    }
    private static void send(INetworkPolicyListener listener,int[] uids,long[] masks) {
        try { listener.onAllowedTransportsChanged(uids,masks); }
        catch(RemoteException e){ Slog.w(TAG,"dead transport listener",e); }
    }
    private static final class Event implements Runnable {
        private final NetworkPolicyManagerService svc;
        private final INetworkPolicyListener listener;
        private final int[] uids;
        private final long[] masks;
        Event(NetworkPolicyManagerService svc,INetworkPolicyListener listener,int[] uids,long[] masks) {
            this.svc=svc;this.listener=listener;this.uids=uids;this.masks=masks;
        }
        public void run(){
            if(listener!=null){send(listener,uids,masks);return;}
            int n=svc.mListeners.beginBroadcast();
            try{for(int i=0;i<n;i++)send(svc.mListeners.getBroadcastItem(i),uids,masks);}
            finally{svc.mListeners.finishBroadcast();}
        }
    }
}
