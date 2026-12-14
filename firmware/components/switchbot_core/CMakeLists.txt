set(SB_CORE_SRCS
    "src/sb_inputs.c"
    "src/sb_can_jk.c"
    "src/sb_power.c"
    "src/sb_outputs.c"
    "src/sb_rules.c"
    "src/sb_rgb.c"
    "src/sb_app.c"
    "src/sb_storage.c"
    "src/sb_api.c"
)

if(DEFINED ESP_PLATFORM)
    idf_component_register(
        SRCS ${SB_CORE_SRCS}
        INCLUDE_DIRS "include"
    )
else()
    add_library(switchbot_core STATIC ${SB_CORE_SRCS})
    target_include_directories(switchbot_core PUBLIC "${CMAKE_CURRENT_SOURCE_DIR}/include")
    target_compile_features(switchbot_core PUBLIC c_std_11)
    target_compile_options(switchbot_core PRIVATE -Wall -Wextra -Werror)
endif()
