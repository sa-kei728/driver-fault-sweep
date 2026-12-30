cmake_minimum_required(VERSION 3.20.0)

# The handwritten tests of Zephyr for the P3T1755, as they are, with the emulator from the definition of the part. The
# tests of the emulator itself are next to them.
set(P3T1755_TEST $ENV{ZEPHYR_BASE}/tests/drivers/sensor/p3t1755)
set(TOOL ${CMAKE_CURRENT_LIST_DIR}/../../../app)
set(CONF_FILE ${P3T1755_TEST}/prj.conf)
list(APPEND EXTRA_CONF_FILE ${TOOL}/clock.conf)
list(APPEND EXTRA_DTC_OVERLAY_FILE ${P3T1755_TEST}/boards/native_sim.overlay)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(part_emulator)

target_sources(app PRIVATE ${P3T1755_TEST}/src/p3t1755_test.c src/test_part_emul.c)
target_include_directories(app PRIVATE ${P3T1755_TEST}/src $ENV{ZEPHYR_BASE}/drivers/sensor/nxp/p3t1755)
include(${TOOL}/part_emul.cmake)
add_part_emulator(${TOOL}/parts/p3t1755.yaml)
