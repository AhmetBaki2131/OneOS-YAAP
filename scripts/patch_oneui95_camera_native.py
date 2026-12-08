#!/usr/bin/env python3
"""A05 ABI camera client fix; only exact pinned donor input is accepted."""
import argparse, hashlib, importlib.util
from pathlib import Path
import struct
PIN="fa8e9a30492053683100eb30103c8dc872234b759e113c549ac11abd01fc2476"
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("native_patcher",type=Path)
    p.add_argument("table",type=Path)
    p.add_argument("source",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    if hashlib.sha256(a.source.read_bytes()).hexdigest()!=PIN:
        raise SystemExit("Unexpected native camera guard SHA-256")
    spec=importlib.util.spec_from_file_location("native",a.native_patcher)
    n=importlib.util.module_from_spec(spec);spec.loader.exec_module(n)
    host=n.read_table(a.table)
    elf=n.Elf(str(a.source));fixes=[];blocked=[]
    for iface,(ns,cls) in n.AIDL.items():
        for method,(off,old,sym,fn) in n.bp_methods(elf,ns,cls).items():
            if method in host[iface]:
                new,sig=host[iface][method]
                if n.CCI_MANGLED in sym and n.CCI_JAVA not in sig:
                    raise ValueError("Unsupported CameraCompatibilityInfo signature: "+method)
            else:
                new=n.UNUSED_CODE
                if old!=new:
                    # The exact AIDL implementations either branch on nonzero
                    # transact status, or pass it straight to Status::setFromStatusT
                    # for the reviewed oneway call.
                    words=elf.words(*fn);i=next(i for i,w in enumerate(words) if w[1]==off)
                    segment=[w[2] for w in words[i:i+10]]
                    j=next(j for j,w in enumerate(segment) if w&0xfffffc1f==0xd63f0000)
                    after=segment[j+1]
                    if method=="notifyDeviceInjectorOrientationChange":
                        if after!=0x2a0003e1:raise ValueError("Unexpected oneway return path")
                    elif after&0x7f00001f!=0x35000000:
                        raise ValueError("No transact error check: "+method)
                    blocked.append(method)
            if new!=old:
                elf.put(off,0x52800001|(new<<5))
                if new!=n.UNUSED_CODE:fixes.append(method)
    if len(fixes)!=20 or len(blocked)!=12:raise ValueError((fixes,blocked))
    if a.output.exists():raise ValueError("output already exists")
    a.output.write_bytes(elf.buf)
    # Re-decode all proxy transactions to ensure no colliding unsupported calls.
    check=n.Elf(str(a.output))
    for iface,(ns,cls) in n.AIDL.items():
        for method,(_,code,_,_) in n.bp_methods(check,ns,cls).items():
            want=host[iface].get(method,(n.UNUSED_CODE,None))[0]
            if want!=code:raise ValueError("native transaction verification failed: "+method)
    print("PASS: 20 corrected native calls; 12 additional unavailable methods route to UNKNOWN_TRANSACTION, existing 3 retained.")
if __name__=="__main__":main()
