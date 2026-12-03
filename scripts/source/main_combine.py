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

import os
import sys
import json
import logging
import argparse
from enum import Enum
from pathlib import Path

from source.vulkan_object_utils import (
    initVulkanObject,
    getCapabilityDefiningExtensions,
    getUndeclaredCapabilities,
    VK_VERSION
)
from source.generate_profiles_combine import VulkanProfilesCombineGenerator, CombineConfig, check_single_profile_files
from source.main_validate import main_validate
from source.profiles_json_utils import (
    collect_block_names,
    deep_merge_dict,
    get_block_depends,
    load_profiles_jsons,
    save_profiles_jsons,
    strip_dict_duplication,
    OutputFormatType
)


class CombineMode(str, Enum):
    INTERSECTION = 'intersection'  # Keeps capabilities supported by all input profiles.
    UNION = 'union'                # Keeps capabilities supported by any input profile.
    DIFFERENCE = 'difference'      # Removes common capabilities, leaving only unique profile differences.


def restore_difference_extensions(generator: VulkanProfilesCombineGenerator, file_data: dict, diff_file_data: dict):
    """
    Restores in a difference the extensions common to every profile which define capabilities that differ, e.g. a
    feature structure of a common extension with different values. A capability defined by an extension requires
    the capability block defining it to declare the extension: the extension is restored in the capability block
    of the remaining capability, when a capability block of the profile declared it before the difference.
    """
    original_capabilities = file_data.get("capabilities", {})
    diff_capabilities = diff_file_data.get("capabilities", {})
    for profile_name, profile_obj in diff_file_data.get("profiles", {}).items():
        version = VK_VERSION.from_string(profile_obj.get("api-version", "1.0.0"))
        block_names = [name for name in collect_block_names(profile_obj.get("capabilities", [])) if name in diff_capabilities]

        # The extensions of the profile with their spec version, before the difference
        original_exts = {}
        for block_name in block_names:
            for ext_name, spec_version in original_capabilities.get(block_name, {}).get("extensions", {}).items():
                original_exts.setdefault(ext_name, spec_version)

        for block_name in block_names:
            block = diff_capabilities[block_name]
            block_exts = set(block.get("extensions", {}).keys())
            for path, _ in getUndeclaredCapabilities(generator.vk, block, version, block_exts):
                def_exts = getCapabilityDefiningExtensions(generator.vk, path)
                if any(ext_name in block_exts for ext_name in def_exts):
                    continue
                restored = next((ext_name for ext_name in def_exts if ext_name in original_exts), None)
                if restored is None:
                    continue
                logging.info(f"Keeping the common extension '{restored}' in the capability block '{block_name}' of the difference of profile '{profile_name}' for '{'::'.join(path[1:])}'")
                block.setdefault("extensions", {})[restored] = original_exts[restored]
                block_exts.add(restored)


def combine_dependent_capabilities(generator: VulkanProfilesCombineGenerator, jsons: list[dict], profile_names: list[str]) -> dict[str, dict]:
    """
    Returns the capabilities common to the capability blocks with the same 'depends' condition of every profile,
    by condition. The blocks of a profile with the same condition are merged first. A condition missing from a
    profile has no common capabilities.
    """
    blocks_by_condition: list[dict[str, dict]] = []
    for json_data, profile_name in zip(jsons, profile_names):
        profile_blocks: dict[str, dict] = {}
        capabilities_dict = json_data.get("capabilities", {})
        for block_name in collect_block_names(json_data["profiles"][profile_name].get("capabilities", [])):
            block = capabilities_dict.get(block_name)
            depends = get_block_depends(block)
            if depends is not None:
                block_caps = { key: value for key, value in block.items() if key != "depends" }
                deep_merge_dict(profile_blocks.setdefault(depends, {}), json.loads(json.dumps(block_caps)))
        blocks_by_condition.append(profile_blocks)

    common_dependent_caps: dict[str, dict] = {}
    conditions = set.intersection(*(set(profile_blocks.keys()) for profile_blocks in blocks_by_condition)) if blocks_by_condition else set()
    for depends in sorted(conditions):
        condition_jsons = []
        condition_profile_names = []
        for index, profile_blocks in enumerate(blocks_by_condition):
            profile_name = f"profile_{index}"
            condition_jsons.append({
                "capabilities": { "block": profile_blocks[depends] },
                "profiles": { profile_name: { "capabilities": ["block"] } }
            })
            condition_profile_names.append(profile_name)
        common_dependent_caps[depends] = generator.combine_capabilities(condition_jsons, condition_profile_names, (1, 0))
    return common_dependent_caps


def main_combine(args):
    api = getattr(args, 'api', 'vulkan') or 'vulkan'

    validate_val = getattr(args, 'validate', None)
    if validate_val and getattr(args, 'input', None):
        validate_modes = validate_val if isinstance(validate_val, list) else ['schema', 'analysis']
        validate_args = argparse.Namespace(
            registry=getattr(args, 'registry', None),
            input=args.input,
            schema=getattr(args, 'schema', None),
            api=api,
            mode=validate_modes
        )
        main_validate(validate_args)

    if not getattr(args, 'registry', None):
        logging.error("Combining profiles requires specifying --registry")
        sys.exit(1)

    input_dir = getattr(args, 'input', None)
    if not input_dir:
        logging.error("Combining profiles requires specifying --input")
        sys.exit(1)

    vk = initVulkanObject(api, args.registry)
    input_profiles = getattr(args, 'input_profiles', None)

    raw_mode = getattr(args, 'mode', CombineMode.INTERSECTION)
    mode = CombineMode(raw_mode)

    format_type = getattr(args, 'format', OutputFormatType.PRETTY)
    if isinstance(format_type, str):
        format_type = OutputFormatType(format_type)
    elif format_type is None:
        format_type = OutputFormatType.PRETTY

    output_path = Path(args.output)

    # Special processing for DIFFERENCE mode across input profile files
    if mode == CombineMode.DIFFERENCE:
        json_files_dict = load_profiles_jsons(Path(input_dir))
        check_single_profile_files(json_files_dict)

        generator = VulkanProfilesCombineGenerator(vk)
        # combine_capabilities() pairs jsons[i] with profile_names[i]: list each file once per profile it defines.
        all_jsons = []
        all_profile_names = []
        for file_data in json_files_dict.values():
            for profile_name in file_data.get("profiles", {}).keys():
                all_jsons.append(file_data)
                all_profile_names.append(profile_name)

        common_caps = generator.combine_capabilities(all_jsons, all_profile_names, (1, 0))
        common_dependent_caps = combine_dependent_capabilities(generator, all_jsons, all_profile_names)

        diff_files_dict = {}
        for file_key, file_data in json_files_dict.items():
            diff_file_data = json.loads(json.dumps(file_data))
            for cap_block in diff_file_data.get("capabilities", {}).values():
                depends = get_block_depends(cap_block)
                if depends is None:
                    strip_dict_duplication(cap_block, common_caps, strip_list_elements=True)
                else:
                    # A capability block with a 'depends' condition is compared with the blocks of the other
                    # profiles with the same condition
                    strip_dict_duplication(cap_block, common_dependent_caps.get(depends, {}), strip_list_elements=True)
                    if set(cap_block.keys()) == {"depends"}:
                        del cap_block["depends"]
                generator.sync_format_array_count_members(cap_block)
            restore_difference_extensions(generator, file_data, diff_file_data)
            diff_files_dict[file_key] = diff_file_data

        save_profiles_jsons(diff_files_dict, output_path, format_type)
        return

    # Processing for UNION and INTERSECTION modes
    combined_json = {
        "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
        "capabilities": {},
        "profiles": {},
        "contributors": {},
        "history": []
    }

    input_profile_names = []
    if input_profiles:
        input_profile_names = [p.strip() for p in input_profiles.split(',') if p.strip()]

    p_config = CombineConfig(input_dir, input_profile_names, getattr(args, 'profile_api_version', None), mode.value)

    profile_name = getattr(args, 'profile_name', None) or getattr(args, 'output_profile', None)
    if profile_name:
        p_config.name = profile_name
    if getattr(args, 'profile_version', None) is not None:
        p_config.version = int(args.profile_version)
    if getattr(args, 'profile_label', None):
        p_config.label = args.profile_label
    if getattr(args, 'profile_desc', None):
        p_config.description = args.profile_desc
    if getattr(args, 'profile_stage', None):
        p_config.stage = args.profile_stage
    if getattr(args, 'profile_date', None):
        p_config.date = args.profile_date
    if getattr(args, 'profile_required_profiles', None):
        p_config.required_profiles = [p.strip() for p in args.profile_required_profiles.split(',') if p.strip()]

    combiner = VulkanProfilesCombineGenerator(vk)
    combiner.combine(p_config, combined_json, mode.value)

    output_dir = output_path.parent
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)

    save_profiles_jsons({output_path: combined_json}, output_path, format_type)