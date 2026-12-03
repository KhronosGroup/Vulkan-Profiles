#!/usr/bin/python3
#
# Copyright (c) 2026-2026 Google, Inc.
# Copyright (C) 2026-2026 Valve Corporation
# Copyright (c) 2026-2026 LunarG, Inc.
#
# Licensed under the Apache License, Version 2.0 (the "License")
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

from source.vulkan_object_utils import (
    VulkanObject, 
    VK_VERSION,
    getExtensionPromotedTo,
    getFormatDefiningExtensions,
    getUndeclaredStructExtension,
)
from source.profiles_json_utils import (
    collect_block_names,
    get_topologically_sorted_file_keys
)


def strip_unratified_extensions_capabilities_block(
    vk: VulkanObject, version: VK_VERSION, json_profiles_capabilities_block: dict
):
    if not isinstance(json_profiles_capabilities_block, dict):
        return

    # 1. Remove unratified extensions from "extensions"
    block_exts = json_profiles_capabilities_block.get("extensions")
    if isinstance(block_exts, dict):
        exts_to_remove = [
            ext_name for ext_name in block_exts.keys()
            if ext_name in vk.extensions and not vk.extensions[ext_name].ratified
        ]

        for ext_name in exts_to_remove:
            del block_exts[ext_name]

        if not block_exts:
            del json_profiles_capabilities_block["extensions"]

    # 2. Remove structures only defined by unratified extensions. A core structure is kept, while the extension
    # name of a structure, e.g. with the EXT suffix, and the structure of an extension promoted without it, e.g.
    # VkPhysicalDevice4444FormatsFeaturesEXT, are removed with their unratified extension.
    ratified_exts = {ext_name for ext_name, ext in vk.extensions.items() if ext.ratified}

    categories_to_check = [
        cat for cat, val in list(json_profiles_capabilities_block.items())
        if cat not in ("extensions", "formats") and isinstance(val, dict)
    ]

    for category in categories_to_check:
        category_dict = json_profiles_capabilities_block[category]
        structs_to_remove = [
            struct_name for struct_name in category_dict.keys()
            if getUndeclaredStructExtension(vk, struct_name, version, ratified_exts) is not None
        ]

        for struct_name in structs_to_remove:
            del category_dict[struct_name]

        if not category_dict:
            del json_profiles_capabilities_block[category]

    # 3. Remove formats only defined by unratified extensions
    block_formats = json_profiles_capabilities_block.get("formats")
    if isinstance(block_formats, dict):
        for format_name in [name for name in block_formats.keys() if is_unratified_extension_format(vk, version, name)]:
            del block_formats[format_name]

        if not block_formats:
            del json_profiles_capabilities_block["formats"]


def is_unratified_extension_format(vk: VulkanObject, version: VK_VERSION, format_name: str) -> bool:
    """
    Returns True if all the extensions defining a format are unratified, and format_name is the extension name of the
    format or no extension was promoted to core at or below the profile version.
    """
    def_exts, is_alias = getFormatDefiningExtensions(vk, format_name)
    if not def_exts:
        return False

    for ext_name in def_exts:
        # The core name of the format is kept if the defining extension was promoted at or below the target version.
        # The extension name of the format, e.g. with the EXT suffix, is removed with the extension.
        if not is_alias:
            for p_target in getExtensionPromotedTo(vk, ext_name):
                p_ver = VK_VERSION.from_string(p_target)
                if p_ver != VK_VERSION.NONE and version >= p_ver:
                    return False

        # The format is kept while a ratified extension defines it
        if ext_name not in vk.extensions or vk.extensions[ext_name].ratified:
            return False

    return True


def strip_unratified_extensions_profiles_file(vk: VulkanObject, json_file_data: dict):
    profiles_data = json_file_data.get("profiles", {})
    json_profiles_capabilities = json_file_data.get("capabilities", {})

    for profile_key, profile_obj in profiles_data.items():
        api_version = VK_VERSION.from_string(profile_obj.get("api-version", "1.0.0"))
        block_names = collect_block_names(profile_obj.get("capabilities", []))

        for block_name in block_names:
            if block_name in json_profiles_capabilities:
                strip_unratified_extensions_capabilities_block(
                    vk, api_version, json_profiles_capabilities[block_name]
                )


def strip_unratified_extensions_profiles_files(vk: VulkanObject, json_files_dict: dict):
    if not isinstance(json_files_dict, dict):
        return

    if "profiles" in json_files_dict or "capabilities" in json_files_dict:
        strip_unratified_extensions_profiles_file(vk, json_files_dict)
        return

    sorted_file_keys = get_topologically_sorted_file_keys(json_files_dict)
    for file_key in sorted_file_keys:
        strip_unratified_extensions_profiles_file(vk, json_files_dict[file_key])