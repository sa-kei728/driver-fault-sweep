cmake_minimum_required(VERSION 3.20.0)

# The devices, their emulator, and the driver come from Zephyr as they are. Nothing of them is copied here.
set(P3T1755_TEST $ENV{ZEPHYR_BASE}/tests/drivers/sensor/p3t1755)
set(P3T1755_DRIVER $ENV{ZEPHYR_BASE}/drivers/sensor/nxp/p3t1755)
set(ADT7420_DRIVER $ENV{ZEPHYR_BASE}/drivers/sensor/adi/adt7420)
# Zephyr would find this file by itself only for the 32-bit board, and only in its own test.
list(APPEND EXTRA_DTC_OVERLAY_FILE ${P3T1755_TEST}/boards/native_sim.overlay)
list(APPEND EXTRA_DTC_OVERLAY_FILE ${CMAKE_CURRENT_LIST_DIR}/adt7420.overlay)
list(APPEND EXTRA_DTC_OVERLAY_FILE ${CMAKE_CURRENT_LIST_DIR}/sb_tsi.overlay)

# A difference to the driver of Zephyr, to see what the tool says about a driver with a fault in it.
set(DRIVER_PATCH "" CACHE FILEPATH "Build the driver with this patch")
if(DRIVER_PATCH)
  list(APPEND EXTRA_CONF_FILE ${CMAKE_CURRENT_LIST_DIR}/patched_driver.conf)
endif()

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(driver_fault_sweep)

target_sources(app PRIVATE
  src/main.c
  src/i2c_fault.c
  src/temperature.c
  src/p3t1755.c
  src/adt7420.c
  src/sb_tsi.c
  ${P3T1755_TEST}/src/p3t1755_emul.c)
target_include_directories(app PRIVATE ${P3T1755_TEST}/src ${P3T1755_DRIVER} ${ADT7420_DRIVER})

if(DRIVER_PATCH)
  set(PATCHED_DRIVER ${CMAKE_CURRENT_BINARY_DIR}/patched_p3t1755.c)
  # Without a tolerance: a patch that no longer fits exactly could break something else than it says.
  execute_process(
    COMMAND patch --fuzz=0 --output=${PATCHED_DRIVER} ${P3T1755_DRIVER}/p3t1755.c ${DRIVER_PATCH}
    COMMAND_ERROR_IS_FATAL ANY)
  set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS ${DRIVER_PATCH})
  target_sources(app PRIVATE ${PATCHED_DRIVER})
endif()
