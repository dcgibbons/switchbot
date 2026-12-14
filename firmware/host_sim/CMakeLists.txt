cmake_minimum_required(VERSION 3.16)
project(switchbot_host_sim C)

set(CMAKE_C_STANDARD 11)
set(CMAKE_C_STANDARD_REQUIRED ON)
set(CMAKE_C_EXTENSIONS OFF)

add_subdirectory("${CMAKE_CURRENT_SOURCE_DIR}/../components/switchbot_core" switchbot_core)

add_library(mock_hal STATIC
    mock_hal.c
)
target_include_directories(mock_hal PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}")
target_link_libraries(mock_hal PUBLIC switchbot_core)
target_compile_options(mock_hal PRIVATE -Wall -Wextra -Werror)

add_executable(switchbot_sim sim_cli.c)
target_link_libraries(switchbot_sim PRIVATE mock_hal switchbot_core)
target_compile_options(switchbot_sim PRIVATE -Wall -Wextra -Werror)

add_executable(switchbot_web sim_web.c)
target_link_libraries(switchbot_web PRIVATE mock_hal switchbot_core)
target_compile_options(switchbot_web PRIVATE -Wall -Wextra -Werror)

enable_testing()

foreach(test_name IN ITEMS test_inputs test_power_camp test_can_jk test_rules_outputs test_rgb test_storage test_api)
    add_executable(${test_name} "tests/${test_name}.c")
    target_link_libraries(${test_name} PRIVATE mock_hal switchbot_core)
    target_compile_options(${test_name} PRIVATE -Wall -Wextra -Werror)
    add_test(NAME ${test_name} COMMAND ${test_name})
endforeach()
