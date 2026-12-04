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

import logging
from pathlib import Path

from source.vulkan_object_utils import initVulkanObject, VulkanObject
from source.profiles_json_utils import (
    load_profiles_jsons,
    save_profiles_jsons,
    OutputFormatType
)
from source.transform_utils import PullBits, StripBits
from source.transform_pull_required_capabilities import (
    pull_extension_dependencies_profiles_files,
    pull_required_capabilities_profiles_files
)
from source.transform_pull_promoted_extensions import pull_promoted_extensions_profiles_files
from source.transform_pull_aliases import pull_aliases_profiles_files
from source.transform_consolidate import consolidate_profiles_files
from source.transform_strip_helper_values import strip_helper_values_profiles_files
from source.transform_strip_duplication import strip_duplication_profiles_files
from source.transform_strip_promoted_extensions import strip_promoted_extensions_profiles_files
from source.transform_strip_unratified import strip_unratified_extensions_profiles_files
from source.transform_strip_depends import strip_dependent_capabilities_profiles_files
from source.transform_strip_false_features import strip_false_features_profiles_files
from source.transform_sort import sort_profiles_files
from source.main_validate import main_validate


def transform_profiles_files(
    vk: VulkanObject,
    json_files_dict: dict,
    pull_modes: list[PullBits] = None,
    consolidate: bool = False,
    strip_modes: list[StripBits] = None,
    sort: bool = False
):
    pull_modes = pull_modes or []
    strip_modes = strip_modes or []

    if PullBits.REQUIRED_CAPABILITIES in pull_modes:
        pull_extension_dependencies_profiles_files(vk, pull_modes, json_files_dict)
        pull_required_capabilities_profiles_files(vk, pull_modes, json_files_dict)

    if PullBits.PROMOTED_EXTENSIONS in pull_modes:
        pull_promoted_extensions_profiles_files(vk, pull_modes, json_files_dict)

    if PullBits.ALIASES in pull_modes:
        pull_aliases_profiles_files(vk, pull_modes, json_files_dict)

    if consolidate:
        consolidate_profiles_files(json_files_dict)

    if StripBits.HELPER_VALUES in strip_modes:
        strip_helper_values_profiles_files(vk, json_files_dict)

    if StripBits.DUPLICATION in strip_modes:
        strip_duplication_profiles_files(vk, json_files_dict)

    if StripBits.PROMOTED_EXTENSIONS in strip_modes:
        strip_promoted_extensions_profiles_files(vk, json_files_dict)

    if StripBits.UNRATIFIED in strip_modes:
        strip_unratified_extensions_profiles_files(vk, json_files_dict)

    if StripBits.DEPENDS in strip_modes:
        strip_dependent_capabilities_profiles_files(vk, json_files_dict)

    if StripBits.FALSE_FEATURES in strip_modes:
        strip_false_features_profiles_files(vk, json_files_dict)

    if sort:
        sort_profiles_files(vk, json_files_dict)


def main_transform(args):
    input_path = Path(args.input)
    output_path = Path(args.output)
    registry_path = getattr(args, 'registry', None)
    format_type = getattr(args, 'format', OutputFormatType.PRETTY) or OutputFormatType.PRETTY

    pull_modes = getattr(args, 'pull', []) or []
    consolidate = getattr(args, 'consolidate', False)
    strip_modes = getattr(args, 'strip', []) or []
    sort = getattr(args, 'sort', False)

    if getattr(args, 'validate', None) is not None:
        main_validate(args)

    json_files_dict = load_profiles_jsons(input_path)
    if not json_files_dict:
        logging.error(f"No profiles JSON files loaded from '{input_path}'")
        return

    # Validate requested input profiles before transforming
    input_profiles = getattr(args, 'input_profiles', None)
    target_profiles = None
    if input_profiles:
        target_profiles = set(p.strip() for p in input_profiles.split(',') if p.strip())
        all_available_profiles = {
            p_name
            for data in json_files_dict.values()
            if isinstance(data, dict) and 'profiles' in data and isinstance(data['profiles'], dict)
            for p_name in data['profiles'].keys()
        }
        missing_profiles = [p for p in target_profiles if p not in all_available_profiles]
        if missing_profiles:
            logging.error(f"Profile(s) specified in '--input-profiles' not found in database: {', '.join(missing_profiles)}")
            return

    vk = initVulkanObject(getattr(args, 'api', 'vulkan'), registry_path)

    # Execute transformations with all profiles available in memory for dependency resolution
    transform_profiles_files(
        vk,
        json_files_dict,
        pull_modes=pull_modes,
        consolidate=consolidate,
        strip_modes=strip_modes,
        sort=sort
    )

    # Filter output profiles after transformation pipeline completes
    if target_profiles:
        filtered_dict = {}
        for path_key, data in json_files_dict.items():
            if isinstance(data, dict) and 'profiles' in data and isinstance(data['profiles'], dict):
                matching_profiles = {
                    p_name: p_val for p_name, p_val in data['profiles'].items() if p_name in target_profiles
                }
                if matching_profiles:
                    new_data = dict(data)
                    new_data['profiles'] = matching_profiles
                    filtered_dict[path_key] = new_data
        json_files_dict = filtered_dict

    if not json_files_dict:
        logging.error(f"No profiles matching '--input-profiles' were found in '{input_path}'")
        return

    save_profiles_jsons(json_files_dict, output_path, format_type)
    logging.info(f"Transformed profile files saved to {output_path}")