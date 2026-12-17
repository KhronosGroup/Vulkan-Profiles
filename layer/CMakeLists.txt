# ~~~
# Copyright (c) 2021-2026 LunarG, Inc.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
# Authors: 
# - Christophe Riccio <christophe@lunarg.com>
# ~~~

# This variable enables downstream users to customize the CMake targets
# based on the target API variant (e.g. Vulkan SC)
set(LAYER_NAME "VkLayer_khronos_profiles")

find_package(Python3 REQUIRED COMPONENTS Interpreter)

set_source_files_properties("${CMAKE_SOURCE_DIR}/layer/profiles_generated.cpp" PROPERTIES GENERATED true)

if(WIN32)
    set(VKPROFILES_EXE "${PROJECT_SOURCE_DIR}/scripts/vkprofiles.exe")
else()
    set(VKPROFILES_EXE "${PROJECT_SOURCE_DIR}/scripts/vkprofiles")
endif()

if(WIN32)
    # We need -DNOMINMAX for valijson build
    add_definitions(-DVK_USE_PLATFORM_WIN32_KHR -DVK_USE_PLATFORM_WIN32_KHX -DNOMINMAX)
    set(DisplayServer Win32)
elseif(ANDROID)
    add_definitions(-DVK_USE_PLATFORM_ANDROID_KHR)
elseif(APPLE)
    add_compile_definitions(VK_USE_PLATFORM_METAL_EXT)
    if (IOS)
        add_compile_definitions(VK_USE_PLATFORM_IOS_MVK)
    endif()
    if (CMAKE_SYSTEM_NAME STREQUAL "Darwin")
        add_compile_definitions(VK_USE_PLATFORM_MACOS_MVK)
    endif()
elseif(CMAKE_SYSTEM_NAME MATCHES "Linux|BSD")
    if (BUILD_WSI_XCB_SUPPORT)
        add_definitions(-DVK_USE_PLATFORM_XCB_KHR -DVK_USE_PLATFORM_XCB_KHX)
        set(DisplayServer Xcb)
    endif()

    if (BUILD_WSI_XLIB_SUPPORT)
        if (NOT DisplayServer)
            set(DisplayServer Xlib)
        endif()
        add_definitions(-DVK_USE_PLATFORM_XLIB_KHR -DVK_USE_PLATFORM_XLIB_KHX)
    endif()

    if (BUILD_WSI_WAYLAND_SUPPORT)
       # TODO Add Wayland Support
       # add_definitions(-DVK_USE_PLATFORM_WAYLAND_KHR)
    endif()
else()
    message(FATAL_ERROR "Unsupported Platform!")
endif()

option(BUILD_MOCK_ANDROID_SUPPORT "Build with Android Platform headers" OFF)
if(BUILD_MOCK_ANDROID_SUPPORT)
    add_definitions(-DVK_USE_PLATFORM_ANDROID_KHR)
endif()

option(ENABLE_SO_VERSIONING "Build as SHARED library with SO versioning for packaging" OFF)

add_definitions(-DVK_ENABLE_BETA_EXTENSIONS)

source_group("JSON Manifest" FILES ${LAYER_NAME}.json.in)
source_group("Export Files" FILES ${LAYER_NAME}.def ${LAYER_NAME}.map)

add_custom_command(
    OUTPUT ${CMAKE_SOURCE_DIR}/layer/profiles_generated.cpp
    COMMAND ${VKPROFILES_EXE} layer
        --api ${API_TYPE}
        --registry ${VULKAN_HEADERS_INSTALL_DIR}/${CMAKE_INSTALL_DATADIR}/vulkan/registry/vk.xml
        --output ${CMAKE_SOURCE_DIR}/layer/profiles_generated.cpp
    VERBATIM
    DEPENDS ${VKPROFILES_EXE}
            ${VULKAN_HEADERS_INSTALL_DIR}/${CMAKE_INSTALL_DATADIR}/vulkan/registry/vk.xml
            ${VULKAN_HEADERS_INSTALL_DIR}/${CMAKE_INSTALL_DATADIR}/vulkan/registry/video.xml
    COMMENT "Generating the Profiles layer source...")
add_custom_target(VpLayer_generate ALL DEPENDS ${CMAKE_SOURCE_DIR}/layer/profiles_generated.cpp)
set_target_properties(VpLayer_generate PROPERTIES FOLDER "Profiles layer")
add_dependencies(VpLayer_generate VpProfilesProcessor)

# ProfilesLayer build target

if(IOS)
    add_library(ProfilesLayer SHARED)
elseif(ENABLE_SO_VERSIONING)
    add_library(ProfilesLayer SHARED)
    set_target_properties(ProfilesLayer PROPERTIES
        VERSION ${VULKAN_PROFILE_VERSION}
        SOVERSION 1
    )
else()
    add_library(ProfilesLayer MODULE)
endif()
add_dependencies(ProfilesLayer VpLayer_generate)
set_target_properties(ProfilesLayer PROPERTIES FOLDER "Profiles layer")
set_target_properties(ProfilesLayer PROPERTIES OUTPUT_NAME ${LAYER_NAME})

# Workaround AppleClang searching /usr/local/include ahead of -isystem paths, which can
# pick up a stale, globally-installed Vulkan SDK header instead of this project's own.
if (CMAKE_CXX_COMPILER_ID STREQUAL AppleClang AND CMAKE_VERSION VERSION_GREATER_EQUAL 3.25)
    set_target_properties(ProfilesLayer PROPERTIES NO_SYSTEM_FROM_IMPORTED ON)
endif()

if (MSVC)
    target_compile_options(ProfilesLayer PRIVATE "$<$<CONFIG:Release>:/Zi>")
    target_link_options(ProfilesLayer PRIVATE /DEF:${CMAKE_CURRENT_SOURCE_DIR}/${LAYER_NAME}.def)
    target_link_options(ProfilesLayer PRIVATE "$<$<CONFIG:Release>:/DEBUG:FULL>")
    target_link_options(ProfilesLayer PRIVATE "$<$<CONFIG:Release>:/OPT:REF>")
    target_link_options(ProfilesLayer PRIVATE "$<$<CONFIG:Release>:/OPT:ICF>")
elseif(MINGW)
    target_sources(ProfilesLayer PRIVATE ${LAYER_NAME}.def)
elseif(APPLE)
    message(DEBUG "Functions are exported via PROFILES_EXPORT")

if(IOS)
      set_target_properties(ProfilesLayer PROPERTIES
      FRAMEWORK TRUE
        MACOSX_FRAMEWORK_BUNDLE_VERSION "${VulkanHeaders_VERSION}"
        MACOSX_FRAMEWORK_SHORT_VERSION_STRING "${VulkanHeaders_VERSION}"
        MACOSX_FRAMEWORK_IDENTIFIER com.khronos.VkLayer_khronos_profiles
      )
else()
    set_target_properties(ProfilesLayer PROPERTIES SUFFIX ".dylib")
endif()

elseif(ANDROID)
    message(DEBUG "Functions are exported via PROFILES_EXPORT")

    # Support 16KB page sizes, required for NDK r28 and Android 15+ devices
    # https://developer.android.com/guide/practices/page-sizes#compile-r28
    target_link_options(ProfilesLayer PRIVATE "-Wl,-z,max-page-size=16384")
else()
    target_link_options(ProfilesLayer PRIVATE LINKER:--version-script=${CMAKE_CURRENT_SOURCE_DIR}/${LAYER_NAME}.map,-Bsymbolic,--exclude-libs,ALL)
endif()

source_group("Python Files" FILES ${PROFILES_SCRIPT})

target_sources(ProfilesLayer PRIVATE
    profiles_settings.cpp
    profiles_settings.h
    profiles_json.cpp
    profiles_json.h
    profiles_util.cpp
    profiles_util.h
    profiles_interface.cpp
    profiles_interface.h
    profiles_generated.cpp
    profiles.h
    vk_layer_table.cpp
    vk_layer_table.h
    ${LAYER_NAME}.json.in
    ${LAYER_NAME}.def
    ${LAYER_NAME}.map
    ${PROFILES_SCRIPT}
)

target_link_libraries(ProfilesLayer PRIVATE
    Vulkan::CompilerConfiguration 
    Vulkan::CompilerConfigurationExtra
    Vulkan::LayerSettings
    Vulkan::Headers
    Vulkan::UtilityHeaders
    jsoncpp_static
    valijson
)

if(ANDROID)
    # Android needs -llog for __android_print_log()
    target_link_Libraries(ProfilesLayer PRIVATE log)
endif()

set(TEMPLATE_FILE "${CMAKE_CURRENT_SOURCE_DIR}/${LAYER_NAME}.json.in")
set(INPUT_FILE "${CMAKE_CURRENT_BINARY_DIR}/json/${LAYER_NAME}.json.in")
set(INTERMEDIATE_FILE "${CMAKE_CURRENT_BINARY_DIR}/json/profile.json")

# Fill the manifest lists generated from vk.xml, such as the exclude_device_extensions and exclude_formats setting lists,
# before configure_file() replaces the other placeholders
set(MANIFEST_LISTS_SCRIPT "${PROJECT_SOURCE_DIR}/scripts/gen_layer_manifest_lists.py")
set(MANIFEST_LISTS_REGISTRY "${VULKAN_HEADERS_INSTALL_DIR}/${CMAKE_INSTALL_DATADIR}/vulkan/registry/vk.xml")
execute_process(
    COMMAND ${Python3_EXECUTABLE} "${MANIFEST_LISTS_SCRIPT}"
        --registry "${MANIFEST_LISTS_REGISTRY}"
        --input "${TEMPLATE_FILE}"
        --output "${INPUT_FILE}"
    RESULT_VARIABLE MANIFEST_LISTS_RESULT)
if (NOT MANIFEST_LISTS_RESULT EQUAL 0)
    message(FATAL_ERROR "Failed to generate the ${LAYER_NAME}.json lists with ${MANIFEST_LISTS_SCRIPT}")
endif()
set_property(DIRECTORY APPEND PROPERTY CMAKE_CONFIGURE_DEPENDS "${TEMPLATE_FILE}" "${MANIFEST_LISTS_SCRIPT}" "${MANIFEST_LISTS_REGISTRY}")
set(OUTPUT_FILE_FINAL_NAME "${LAYER_NAME}.json")
set(LAYER_INSTALL_DIR ${CMAKE_INSTALL_LIBDIR})
if (WIN32)
    set(LAYER_INSTALL_DIR ${CMAKE_INSTALL_BINDIR}) # WIN32/MINGW expect the dll in the `bin` dir, this matches our WIN32 SDK process
endif()

if (WIN32)
    set(JSON_LIBRARY_PATH ".\\\\${LAYER_NAME}.dll")
elseif(APPLE)
    set(JSON_LIBRARY_PATH "./lib${LAYER_NAME}.dylib")
elseif(ENABLE_SO_VERSIONING)
    set(JSON_LIBRARY_PATH "./lib${LAYER_NAME}.so.1")
else()
    set(JSON_LIBRARY_PATH "./lib${LAYER_NAME}.so")
endif()

set(JSON_API_VERSION ${VulkanHeaders_VERSION})

configure_file("${INPUT_FILE}" "${INTERMEDIATE_FILE}" @ONLY)

# Validate the configured manifest JSON against layers_settings_schema.json and write it to the build directory,
# with "schema_validated" set to true when the validation passed
set(MANIFEST_VALIDATE_SCRIPT "${VULKAN_UTILITY_LIBRARIES_INSTALL_DIR}/${CMAKE_INSTALL_DATADIR}/vulkan/validate_json_schema.py")
set(MANIFEST_SCHEMA "${VULKAN_UTILITY_LIBRARIES_INSTALL_DIR}/${CMAKE_INSTALL_DATADIR}/vulkan/layers_settings_schema.json")
add_custom_command(TARGET ProfilesLayer POST_BUILD
    COMMAND ${PYTHON_EXECUTABLE} "${MANIFEST_VALIDATE_SCRIPT}"
            "${INTERMEDIATE_FILE}" "${MANIFEST_SCHEMA}" "${CMAKE_BINARY_DIR}"
            --output "$<TARGET_FILE_DIR:ProfilesLayer>/${OUTPUT_FILE_FINAL_NAME}"
    COMMENT "Validating ${OUTPUT_FILE_FINAL_NAME} against layers_settings_schema.json"
    VERBATIM
)

if(BUILD_TESTS)
    add_subdirectory(tests)
endif()

# For UNIX-based systems, `library_path` should not contain a relative path (indicated by "./") before installing to system directories
# This json isn't used for regular local development, it's used for installation
if (UNIX)
    set(UNIX_INTERMEDIATE_FILE "${CMAKE_CURRENT_BINARY_DIR}/json/unix_install_profile.json")

    if(APPLE)
        set(JSON_LIBRARY_PATH "lib${LAYER_NAME}.dylib")
    elseif(ENABLE_SO_VERSIONING)
        set(JSON_LIBRARY_PATH "lib${LAYER_NAME}.so.1")
    else()
        set(JSON_LIBRARY_PATH "lib${LAYER_NAME}.so")
    endif()

    configure_file("${INPUT_FILE}" "${UNIX_INTERMEDIATE_FILE}" @ONLY)

    # Install a validated manifest, with "schema_validated" set to true when the validation passed
    set(UNIX_VALIDATED_FILE "${CMAKE_CURRENT_BINARY_DIR}/json/validated/unix_install_profile.json")
    add_custom_command(TARGET ProfilesLayer POST_BUILD
        COMMAND ${PYTHON_EXECUTABLE} "${MANIFEST_VALIDATE_SCRIPT}"
                "${UNIX_INTERMEDIATE_FILE}" "${MANIFEST_SCHEMA}" "${CMAKE_BINARY_DIR}"
                --output "${UNIX_VALIDATED_FILE}"
        COMMENT "Validating the installed ${OUTPUT_FILE_FINAL_NAME} against layers_settings_schema.json"
        VERBATIM
    )

    if (API_TYPE)
        set(EXPLICIT_LAYER_DEST_DIR "${CMAKE_INSTALL_DATAROOTDIR}/${API_TYPE}/explicit_layer.d")
    else()
        set(EXPLICIT_LAYER_DEST_DIR "${CMAKE_INSTALL_DATAROOTDIR}/vulkan/explicit_layer.d")
    endif()

    install(FILES "${UNIX_VALIDATED_FILE}" DESTINATION "${EXPLICIT_LAYER_DEST_DIR}" RENAME "${OUTPUT_FILE_FINAL_NAME}")
endif()

if (WIN32)
    install(FILES "$<TARGET_FILE_DIR:ProfilesLayer>/${OUTPUT_FILE_FINAL_NAME}" DESTINATION "${LAYER_INSTALL_DIR}")
endif()
if (MSVC)
    install(FILES $<TARGET_PDB_FILE:ProfilesLayer> DESTINATION "${LAYER_INSTALL_DIR}")
endif()

install(TARGETS ProfilesLayer DESTINATION "${LAYER_INSTALL_DIR}")