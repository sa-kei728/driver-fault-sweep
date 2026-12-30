cmake_minimum_required(VERSION 3.20.0)

# The devices, the drivers, and most emulators come from Zephyr as they are. Nothing of them is copied here.
set(P3T1755_TEST $ENV{ZEPHYR_BASE}/tests/drivers/sensor/p3t1755)
set(P3T1755_DRIVER $ENV{ZEPHYR_BASE}/drivers/sensor/nxp/p3t1755)
set(ADT7420_DRIVER $ENV{ZEPHYR_BASE}/drivers/sensor/adi/adt7420)
# Zephyr would find this file by itself only for the 32-bit board, and only in its own test.
list(APPEND EXTRA_DTC_OVERLAY_FILE ${P3T1755_TEST}/boards/native_sim.overlay)
list(APPEND EXTRA_DTC_OVERLAY_FILE ${CMAKE_CURRENT_LIST_DIR}/adt7420.overlay)
list(APPEND EXTRA_DTC_OVERLAY_FILE ${CMAKE_CURRENT_LIST_DIR}/sb_tsi.overlay)
list(APPEND EXTRA_DTC_OVERLAY_FILE ${CMAKE_CURRENT_LIST_DIR}/mcp7940n.overlay)
list(APPEND EXTRA_DTC_OVERLAY_FILE ${CMAKE_CURRENT_LIST_DIR}/at24.overlay)
list(APPEND EXTRA_CONF_FILE ${CMAKE_CURRENT_LIST_DIR}/clock.conf)

# A local variable that the driver never sets has what the stack had there. The compiler can fill it instead.
set(UNINITIALIZED zero CACHE STRING "Fill uninitialized local variables: zero or pattern")
if(NOT UNINITIALIZED MATCHES "^(zero|pattern)$")
  message(FATAL_ERROR "UNINITIALIZED has to be zero or pattern, not ${UNINITIALIZED}")
endif()

# A difference to a driver of Zephyr, to see what the tool says about a driver with a fault in it.
set(DRIVER_PATCH "" CACHE FILEPATH "Build the driver with this patch")

# Only the tests need the handwritten emulator of Zephyr, to compare the results with it. It knows no time.
option(HANDWRITTEN_P3T1755 "Use the handwritten emulator of the P3T1755" OFF)

find_package(Zephyr REQUIRED HINTS $ENV{ZEPHYR_BASE})
project(driver_fault_sweep)

zephyr_compile_options($<$<COMPILE_LANGUAGE:C>:-ftrivial-auto-var-init=${UNINITIALIZED}>)

target_sources(app PRIVATE
  src/main.c
  src/output.c
  src/i2c_fault.c
  src/temperature.c
  src/memory.c
  src/p3t1755.c
  src/adt7420.c
  src/sb_tsi.c
  src/mcp7940n.c
  src/at24.c)
target_include_directories(app PRIVATE ${P3T1755_TEST}/src ${P3T1755_DRIVER} ${ADT7420_DRIVER})
target_compile_definitions(app PRIVATE UNINITIALIZED="${UNINITIALIZED}")

include(part_emul.cmake)
set(P3T1755_DEFINITION ${CMAKE_CURRENT_LIST_DIR}/parts/p3t1755.yaml)
if(HANDWRITTEN_P3T1755)
  target_sources(app PRIVATE src/p3t1755_handwritten.c ${P3T1755_TEST}/src/p3t1755_emul.c)
  add_part_header(${P3T1755_DEFINITION})
else()
  add_part_emulator(${P3T1755_DEFINITION})
endif()

if(DRIVER_PATCH)
  # The patch names the one file that it changes, such as drivers/bbram/x.c. Zephyr builds each such folder as a
  # library with the name drivers__bbram. The copy takes the place of the file there.
  file(STRINGS ${DRIVER_PATCH} PATCHED_FILE REGEX "^\\+\\+\\+ b/")
  list(LENGTH PATCHED_FILE PATCHED_COUNT)
  if(NOT PATCHED_COUNT EQUAL 1)
    message(FATAL_ERROR "${DRIVER_PATCH} has to change one file, not ${PATCHED_COUNT}")
  endif()
  string(REGEX REPLACE "^\\+\\+\\+ b/" "" PATCHED_FILE ${PATCHED_FILE})
  cmake_path(GET PATCHED_FILE PARENT_PATH DRIVER_FOLDER)
  cmake_path(GET PATCHED_FILE FILENAME DRIVER_NAME)
  string(REPLACE "/" "__" DRIVER_LIBRARY ${DRIVER_FOLDER})
  if(NOT TARGET ${DRIVER_LIBRARY})
    message(FATAL_ERROR "Zephyr does not build ${PATCHED_FILE} as a part of ${DRIVER_LIBRARY}")
  endif()

  set(ORIGINAL $ENV{ZEPHYR_BASE}/${PATCHED_FILE})
  set(PATCHED_DRIVER ${CMAKE_CURRENT_BINARY_DIR}/patched_${DRIVER_NAME})
  # Without a tolerance: a patch that no longer fits exactly could break something else than it says.
  execute_process(
    COMMAND patch --fuzz=0 --output=${PATCHED_DRIVER} ${ORIGINAL} ${DRIVER_PATCH}
    COMMAND_ERROR_IS_FATAL ANY)
  set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS ${DRIVER_PATCH})

  # The library has its files with or without their folder.
  get_target_property(DRIVER_SOURCES ${DRIVER_LIBRARY} SOURCES)
  get_target_property(DRIVER_SOURCE_FOLDER ${DRIVER_LIBRARY} SOURCE_DIR)
  list(TRANSFORM DRIVER_SOURCES PREPEND ${DRIVER_SOURCE_FOLDER}/ REGEX "^[^/$]")
  list(FIND DRIVER_SOURCES ${ORIGINAL} ORIGINAL_INDEX)
  if(ORIGINAL_INDEX EQUAL -1)
    message(FATAL_ERROR "${DRIVER_LIBRARY} does not contain ${ORIGINAL}, but ${DRIVER_SOURCES}")
  endif()
  list(REMOVE_ITEM DRIVER_SOURCES ${ORIGINAL})
  set_property(TARGET ${DRIVER_LIBRARY} PROPERTY SOURCES ${DRIVER_SOURCES})
  target_sources(${DRIVER_LIBRARY} PRIVATE ${PATCHED_DRIVER})
  target_include_directories(${DRIVER_LIBRARY} PRIVATE $ENV{ZEPHYR_BASE}/${DRIVER_FOLDER})
endif()
