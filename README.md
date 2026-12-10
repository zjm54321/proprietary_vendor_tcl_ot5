# Proprietary Vendor Blobs for TCL T508N (`ot5` / Unisoc UMS9620)

TheMuppets-style proprietary vendor repository for **TCL T508N** (China Mobile 5G keypad phone, internal codename `ot5` / `OT5_CM_FIH`, Unisoc T157 / `ums9620`), extracted from stock Android 13 (`TP1A.220624.014 / 508NCM5N`).

## Contents
- `proprietary/vendor/` & `proprietary/odm/` — Unpacked stock vendor & ODM files (dead reference-board fingerprint & 2D face binaries excluded; zero files > 50 MB)
- `metadata/{vendor,odm}_meta.txt` — Exact stock UID/GID/mode/SELinux labels for lossless `vendor.img` & `odm.img` assembly via `device/tcl/ot5/tools/prepare_prebuilt_vendor.py`
- `ims/` — Minimal 6-file Unisoc AIDL VoLTE/VoNR IMS bridge (`ims_bridged`, `libimsbrd.so`, `libn3am_jni.so`, `UnisocIms`)
- `apps/` — Stock `BCamera.apk` & official `KernelSU-Next.apk`

## Companion Repositories
- Device tree: https://github.com/zjm54321/android_device_tcl_ot5 (`lineage-24.0`)
- Kernel tree: https://github.com/zjm54321/android_kernel_tcl_ums9620 (`lineage-24.0`)
