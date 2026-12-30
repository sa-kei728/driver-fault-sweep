# Adds the emulator that part.py makes from the definition of a part, such as parts/p3t1755.yaml, to the application.
# Call it after find_package(Zephyr), which finds the Python that has PyYAML.
function(add_part_emulator DEFINITION)
  add_part_header(${DEFINITION})
  cmake_path(GET DEFINITION STEM NAME)
  target_sources(app PRIVATE
    ${CMAKE_CURRENT_BINARY_DIR}/parts/${NAME}_part.c
    ${CMAKE_CURRENT_FUNCTION_LIST_DIR}/src/part_emul.c
    ${CMAKE_CURRENT_FUNCTION_LIST_DIR}/src/${NAME}_part_emul.c)
endfunction()

# Only the constants of the definition, such as the step of a temperature.
function(add_part_header DEFINITION)
  set(GENERATOR ${CMAKE_CURRENT_FUNCTION_LIST_DIR}/../driver_fault_sweep/part.py)
  set(FOLDER ${CMAKE_CURRENT_BINARY_DIR}/parts)
  execute_process(COMMAND ${PYTHON_EXECUTABLE} ${GENERATOR} ${DEFINITION} ${FOLDER} COMMAND_ERROR_IS_FATAL ANY)
  set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS ${DEFINITION} ${GENERATOR})
  target_include_directories(app PRIVATE ${FOLDER} ${CMAKE_CURRENT_FUNCTION_LIST_DIR}/src)
endfunction()
