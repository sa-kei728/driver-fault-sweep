cmake_minimum_required(VERSION 3.20.0)

# The devices, their emulator, and the driver come from Zephyr as they are. Nothing of them is copied here.
set(P3T1755_TEST $ENV{ZEPHYR_BASE}/tests/drivers/sensor/p3t1755)
# Zephyr would find this file by itself only for the 32-bit board, and only in its own test.
list(APPEND EXTRA_DTC_OVERLAY_FILE ${P3T1755_TEST}/boards/native_sim.overlay)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(driver_fault_sweep)

target_sources(app PRIVATE src/main.c src/i2c_fault.c src/p3t1755.c ${P3T1755_TEST}/src/p3t1755_emul.c)
target_include_directories(app PRIVATE ${P3T1755_TEST}/src ${ZEPHYR_BASE}/drivers/sensor/nxp/p3t1755)
