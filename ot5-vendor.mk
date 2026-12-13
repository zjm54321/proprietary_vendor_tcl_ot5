# SPDX-FileCopyrightText: 2026 TCL T508N (ot5) LineageOS Contributors
# SPDX-License-Identifier: Apache-2.0

PRODUCT_SOONG_NAMESPACES += \
    vendor/tcl/ot5

PRODUCT_PACKAGES += \
    BCamera \
    KernelSU-Next-preload \
    SogouInput \
    TraditionalT9 \
    UnisocIms \
    ims_bridged \
    libAVRTTManager \
    libavatar_lite \
    libimsbrd \
    libmme_jrtc \
    libn3am_jni \
    libvideo_call_engine_jni

PRODUCT_COPY_FILES += \
    vendor/tcl/ot5/etc/permissions/privapp-permissions-bcamera.xml:$(TARGET_COPY_OUT_PRODUCT)/etc/permissions/privapp-permissions-bcamera.xml \
    vendor/tcl/ot5/ims/etc/permissions/com.spreadtrum.ims.xml:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/permissions/com.spreadtrum.ims.xml
