#
# Copyright (C) 2026 The LineageOS Project
#
# SPDX-License-Identifier: Apache-2.0
#

PRODUCT_SOONG_NAMESPACES += \
    vendor/tcl/ot5

PRODUCT_PACKAGES += \
    BCamera \
    KernelSU-Next \
    UnisocIms \
    ims_bridged \
    libimsbrd \
    libn3am_jni

PRODUCT_COPY_FILES += \
    vendor/tcl/ot5/etc/permissions/privapp-permissions-bcamera.xml:$(TARGET_COPY_OUT_PRODUCT)/etc/permissions/privapp-permissions-bcamera.xml \
    vendor/tcl/ot5/ims/etc/permissions/com.spreadtrum.ims.xml:$(TARGET_COPY_OUT_SYSTEM_EXT)/etc/permissions/com.spreadtrum.ims.xml
