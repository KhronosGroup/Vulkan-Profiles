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

import os
import sys
import logging
import collections
import copy
import itertools
import math
import re
from pathlib import Path

from source.vulkan_object_utils import (
    VulkanObject,
    getStructByName,
    getMemberByName,
    getStructCoreVersion,
    getStructDefiningExtensions,
    getCapabilityDefiningExtensions,
    getUndeclaredCapabilities,
    evaluateFeatureDepends,
    gatherSatisfiedCoreRequiredFormatsForVersion,
    gatherSatisfiedCoreRequiredPropertiesForVersion,
    VK_VERSION
)
from source.vulkan_object_version import (
    is_bundle_structure,
    get_bundle_structure_core_version
)
from source.profiles_json_utils import (
    collect_block_names,
    deep_merge_dict,
    get_block_depends,
    load_profiles_jsons,
    strip_dict_duplication
)
from source.transform_pull_required_capabilities import canonicalize_depends, get_depends_block_suffix
from source.transform_utils import get_context_format_flags, get_format_flag_converter, get_parent_property_value


# Format features structures combined by their feature flags lists, the other VkFormatProperties2 pNext chain
# structures are combined following the limittype of their members.
FORMAT_FEATURES_COMBINED_STRUCTS = ['VkFormatProperties', 'VkFormatProperties3', 'VkFormatProperties3KHR']

# The maximum number of 'depends' conditions combined together by an intersection, which combines every set of conditions
MAX_COMBINED_DEPENDS_CONDITIONS = 8


def check_single_profile_files(jsons_dict: dict):
    """Combining compares profiles files, so each input profiles file must define a single profile."""
    multiple_profiles_files = [
        (file_path, list(json_data.get("profiles", {}).keys()))
        for file_path, json_data in jsons_dict.items()
        if len(json_data.get("profiles", {})) > 1
    ]
    for file_path, profile_names in multiple_profiles_files:
        logging.error(f"Combining requires profiles files with a single profile, '{file_path}' defines {len(profile_names)} profiles: {', '.join(profile_names)}. Use 'extract' to generate a profiles file per profile.")
    if multiple_profiles_files:
        sys.exit(1)


class CombineConfig:
    def __init__(self, input_dir=None, input_profile_names=None, api_version=None, merge_mode='intersection'):
        self.name = "VP_merged"
        self.version = 1
        self.label = ""
        self.description = ""
        self.stage = "STABLE"
        self.date = ""
        self.api_version = ["1", "0", "0"]
        self.required_profiles = []
        self.input_jsons = []
        self.input_profile_names = []
        self.input_profile_values = []
        self.merge_mode = merge_mode

        if api_version:
            if isinstance(api_version, str):
                self.api_version = api_version.split('.')
            elif isinstance(api_version, (list, tuple)):
                self.api_version = [str(x) for x in api_version]

        if input_dir:
            self.load_inputs(input_dir, input_profile_names)

    def load_inputs(self, input_dir, input_profile_names=None):
        jsons_dict = load_profiles_jsons(Path(input_dir))
        check_single_profile_files(jsons_dict)
        target_names = [p.strip() for p in input_profile_names if p.strip()] if input_profile_names else []

        for file_path, json_data in jsons_dict.items():
            profiles = json_data.get("profiles", {})
            for p_name, p_val in profiles.items():
                if not target_names or p_name in target_names:
                    self.input_jsons.append(json_data)
                    self.input_profile_names.append(p_name)
                    self.input_profile_values.append(p_val)

        if (not self.api_version or self.api_version == ["1", "0", "0"]) and self.input_profile_values:
            first_api_ver = self.input_profile_values[0].get("api-version")
            if first_api_ver:
                self.api_version = str(first_api_ver).split('.')

    def apply_json_value(self, p_name, p_val):
        self.name = p_name
        if "version" in p_val:
            self.version = int(p_val["version"])
        if "label" in p_val:
            self.label = p_val["label"]
        if "description" in p_val:
            self.description = p_val["description"]
        if "status" in p_val:
            self.stage = p_val["status"]
        elif "stage" in p_val:
            self.stage = p_val["stage"]
        if "date" in p_val:
            self.date = p_val["date"]
        if "api-version" in p_val:
            api_ver = p_val["api-version"]
            if isinstance(api_ver, str):
                self.api_version = api_ver.split('.')
            elif isinstance(api_ver, (list, tuple)):
                self.api_version = [str(x) for x in api_ver]
        if "required-profiles" in p_val:
            req = p_val["required-profiles"]
            if isinstance(req, str):
                self.required_profiles = [p.strip() for p in req.split(',') if p.strip()]
            else:
                self.required_profiles = list(req)
        elif "profiles" in p_val:
            req = p_val["profiles"]
            if isinstance(req, str):
                self.required_profiles = [p.strip() for p in req.split(',') if p.strip()]
            else:
                self.required_profiles = list(req)


class VulkanProfilesCombineGenerator:
    def __init__(self, vk: VulkanObject):
        self.vk = vk
        self.mode = 'intersection'
        self.first = True
        # The Vulkan core property requirements of the combined profile, used for the properties whose values
        # mismatch, see get_mismatch_value(). None when combining without them, e.g. for a difference.
        self.core_minimums = None
        # The Vulkan core format requirements of the combined profile, used for the format features the combined
        # profile would lose, see add_core_format_minimums()
        self.core_format_minimums = None

    def is_enum_type(self, type_name: str) -> bool:
        if not type_name:
            return False
        if hasattr(self.vk, 'enums') and type_name in self.vk.enums:
            return True
        if hasattr(self.vk, 'flags') and type_name in self.vk.flags:
            return True
        flag_bits_name = type_name.replace('Flags', 'FlagBits')
        if hasattr(self.vk, 'enums') and (flag_bits_name in self.vk.enums or (flag_bits_name + 'KHR') in self.vk.enums):
            return True
        return False

    def is_pointer_array_member(self, xmlmember, val) -> bool:
        if not xmlmember or not isinstance(val, list):
            return False
        is_ptr = getattr(xmlmember, 'pointer', False) or xmlmember.name.startswith('p')
        is_fixed = bool(getattr(xmlmember, 'fixedSizeArray', None) or getattr(xmlmember, 'array', None))
        return is_ptr and not is_fixed

    def get_count_to_array_map(self, struct_obj):
        count_to_array = {}
        if not struct_obj or not hasattr(struct_obj, 'members'):
            return count_to_array
        for xmlmember in struct_obj.members:
            array_name = xmlmember.name
            count_member_name = None
            length_attr = getattr(xmlmember, 'length', None) or getattr(xmlmember, 'len', None)
            if length_attr and isinstance(length_attr, str):
                count_member_name = length_attr.split(',')[0].strip()
            else:
                if array_name.startswith('p') and len(array_name) > 2:
                    base = array_name[1:]
                    if base.endswith('s'):
                        cand = base[:-1] + 'Count'
                        cand = cand[0].lower() + cand[1:]
                        if getMemberByName(struct_obj, cand):
                            count_member_name = cand
                    if not count_member_name:
                        cand = base + 'Count'
                        cand = cand[0].lower() + cand[1:]
                        if getMemberByName(struct_obj, cand):
                            count_member_name = cand

            if count_member_name and getMemberByName(struct_obj, count_member_name):
                count_to_array[count_member_name] = array_name
        return count_to_array

    def sync_array_count_members(self, combined, struct_obj):
        if not struct_obj or not isinstance(combined, dict):
            return
        count_to_array = self.get_count_to_array_map(struct_obj)
        for count_member, array_name in count_to_array.items():
            if array_name in combined and isinstance(combined[array_name], list):
                combined[count_member] = len(combined[array_name])
            elif count_member in combined or (array_name in combined and not combined[array_name]):
                combined[count_member] = 0

    def combine(self, profile_config, profile_file, mode='intersection'):
        self.mode = mode
        api_ver_str = '.'.join(profile_config.api_version)
        logging.info(f"Building Vulkan {api_ver_str} profile '{profile_config.name}'")

        capabilities_key = profile_config.name + "_block"

        self.core_minimums, self.core_format_minimums = self.get_core_minimums(
            profile_config.input_jsons,
            profile_config.input_profile_names,
            profile_config.api_version
        )
        try:
            combined_caps = self.combine_capabilities(
                profile_config.input_jsons,
                profile_config.input_profile_names,
                profile_config.api_version
            )

            profile_dict = self.get_profile(profile_config, capabilities_key)

            # The capability blocks with a 'depends' condition are combined by condition, into a block with the same condition
            dependent_blocks = {}
            for depends, dependent_caps in self.combine_dependent_capabilities(
                profile_config.input_jsons, profile_config.input_profile_names, profile_config.api_version, combined_caps
            ).items():
                block_name = f"{capabilities_key}_{get_depends_block_suffix(depends)}"
                dependent_blocks[block_name] = {"depends": depends, **dependent_caps}
                profile_dict['capabilities'].append(block_name)
        finally:
            self.core_minimums = None
            self.core_format_minimums = None

        # A capability defined by an extension requires the capability block defining it to declare the extension. The
        # capabilities of the extensions the combine removed, e.g. by an intersection, are removed. The blocks with a
        # 'depends' condition declare the extensions of their capabilities which the unconditional block declares or
        # their condition names: the strip of the unconditional capabilities removed these declarations.
        version = VK_VERSION.from_string(api_ver_str)
        unconditional_exts = dict(combined_caps.get('extensions', {}))
        self.remove_undeclared_capabilities(combined_caps, version, set(unconditional_exts.keys()))
        for block_name, block in list(dependent_blocks.items()):
            available_exts = {**{ext_name: 1 for ext_name in self.get_depends_extensions(block['depends'])}, **unconditional_exts}
            self.declare_capability_extensions(block, version, available_exts)
            self.remove_undeclared_capabilities(block, version, set(block.get('extensions', {}).keys()))
            if set(block.keys()) == {'depends'}:
                del dependent_blocks[block_name]
                profile_dict['capabilities'].remove(block_name)

        if isinstance(profile_file, dict):
            profile_file.setdefault("capabilities", {})[capabilities_key] = combined_caps
            profile_file["capabilities"].update(dependent_blocks)
            profile_file.setdefault("profiles", {})[profile_config.name] = profile_dict
        else:
            profile_file.add_capabilities(capabilities_key, combined_caps)
            for block_name, block in dependent_blocks.items():
                profile_file.add_capabilities(block_name, block)
            profile_file.add_profile(profile_config.name, profile_dict)

    def get_depends_extensions(self, depends: str) -> set[str]:
        """Returns the extensions a 'depends' condition names, directly or by the feature structures they define."""
        extensions = set()
        for token in re.findall(r'[A-Za-z_][A-Za-z0-9_]*', depends):
            if token in self.vk.extensions:
                extensions.add(token)
            elif token.startswith('Vk'):
                extensions.update(getStructDefiningExtensions(self.vk, token))
        return extensions

    def declare_capability_extensions(self, capabilities: dict, version: VK_VERSION, available_exts: dict[str, int]):
        """
        Declares in a capability block the extensions of its capabilities it doesn't declare, when available_exts,
        by extension name with their spec version, has one of the extensions defining the capability.
        """
        declared_exts = capabilities.get('extensions', {})
        for path, _ in getUndeclaredCapabilities(self.vk, capabilities, version, set(declared_exts.keys())):
            def_exts = getCapabilityDefiningExtensions(self.vk, path)
            ext_name = next((name for name in def_exts if name in declared_exts), None)
            if ext_name is None:
                ext_name = next((name for name in def_exts if name in available_exts), None)
                if ext_name is None:
                    continue
                declared_exts = capabilities.setdefault('extensions', {})
                declared_exts[ext_name] = available_exts[ext_name]
        if 'extensions' in capabilities:
            capabilities['extensions'] = dict(sorted(capabilities['extensions'].items()))
            # The extensions follow the 'depends' condition, before the other capabilities
            ordered = {key: capabilities.pop(key) for key in ('depends', 'extensions') if key in capabilities}
            remaining = {key: capabilities.pop(key) for key in list(capabilities.keys())}
            capabilities.update(ordered)
            capabilities.update(remaining)

    def remove_undeclared_capabilities(self, capabilities: dict, version: VK_VERSION, enabled_exts: set[str]):
        """
        Removes the feature and property structures, the formats and the format structures defined by extensions
        which are neither in enabled_exts nor core at version, e.g. the capabilities of an extension an intersection removed.
        """
        for path, ext_name in getUndeclaredCapabilities(self.vk, capabilities, version, enabled_exts):
            logging.info(f"Removing '{'::'.join(path[1:])}' from the {self.mode} as its extension '{ext_name}' is not in the combined profile")
            parent = capabilities
            for key in path[:-1]:
                parent = parent[key]
            del parent[path[-1]]

        # The formats and the categories left empty are removed
        formats = capabilities.get('formats')
        if isinstance(formats, dict):
            for format_name in [name for name, structs in formats.items() if not structs]:
                del formats[format_name]
        for category in ('features', 'properties', 'formats'):
            if category in capabilities and not capabilities[category]:
                del capabilities[category]

    def get_core_minimums(self, jsons, profile_names, api_version) -> tuple[dict, dict]:
        """
        Returns the Vulkan core property and format requirements of the combined profile for api_version: the requirements of
        every Vulkan version up to api_version satisfied by the features and extensions of the unconditional capability
        blocks the combined profile requires, those of every profile for an intersection, of any profile for a union.
        The values of the devices not supporting a capability (e.g. a maxTessellationGenerationLevel of 0 without
        tessellationShader) are not requirements and are not included.
        """
        version = VK_VERSION.from_string('.'.join(str(part) for part in api_version))
        profiles_exts = []
        profiles_features = []
        for json_data, profile_name in zip(jsons, profile_names):
            enabled_exts = set()
            enabled_features = set()
            capabilities_dict = json_data.get('capabilities', {})
            for block_name in collect_block_names(json_data['profiles'][profile_name].get('capabilities', [])):
                block = capabilities_dict.get(block_name)
                if not isinstance(block, dict) or get_block_depends(block) is not None:
                    continue
                enabled_exts.update(block.get('extensions', {}).keys())
                for struct_name, members in block.get('features', {}).items():
                    if isinstance(members, dict):
                        enabled_features.update((struct_name, member_name) for member_name, value in members.items() if value is True)
            profiles_exts.append(enabled_exts)
            profiles_features.append(enabled_features)

        combine_sets = set.union if self.mode == 'union' else set.intersection
        enabled_exts = combine_sets(*profiles_exts) if profiles_exts else set()
        enabled_features = combine_sets(*profiles_features) if profiles_features else set()

        core_minimums = {}
        core_format_minimums = {}
        for ver in VK_VERSION.versions():
            if ver > version:
                continue
            deep_merge_dict(core_minimums, gatherSatisfiedCoreRequiredPropertiesForVersion(
                self.vk, ver, version, enabled_exts, enabled_features, ignore_unsupported=True
            ))
            deep_merge_dict(core_format_minimums, gatherSatisfiedCoreRequiredFormatsForVersion(
                self.vk, ver, version, enabled_exts, enabled_features
            ))
        return core_minimums, core_format_minimums

    def add_core_format_minimums(self, combined_formats, profiles_formats):
        """
        Adds to the combined formats the Vulkan core required format features an intersection removed, e.g. when a
        profile doesn't define a format or defines fewer of its features. Only the formats and the format features
        members defined by a profile are considered, as for the properties, a profile defining fewer features than
        the Vulkan core requirement limits the added features to the features it defines.
        """
        if not self.core_format_minimums:
            return

        converter = get_format_flag_converter(self.vk)
        for fmt_name, structs in self.core_format_minimums.items():
            for members in structs.values():
                for member_name, core_flags in members.items():
                    defined_flags = [
                        flags for flags in (
                            get_context_format_flags(self.vk, profile_formats, fmt_name, member_name)
                            for profile_formats in profiles_formats
                        ) if flags is not None
                    ]
                    if not defined_flags:
                        continue
                    required_flags = [flag for flag in core_flags if all(flag in flags for flags in defined_flags)]
                    if not required_flags:
                        continue

                    combined_format = combined_formats.setdefault(
                        fmt_name, {prop_struct_name: {} for prop_struct_name in FORMAT_FEATURES_COMBINED_STRUCTS}
                    )
                    combined_flags = get_context_format_flags(self.vk, combined_formats, fmt_name, member_name) or []
                    missing_flags = [flag for flag in required_flags if flag not in combined_flags]
                    if not missing_flags:
                        continue
                    logging.info(f"Adding the Vulkan core required '{fmt_name}' '{member_name}' {missing_flags} to the {self.mode}")

                    struct_names = [
                        struct_name for struct_name in FORMAT_FEATURES_COMBINED_STRUCTS
                        if member_name in combined_format.get(struct_name, {})
                    ] or ['VkFormatProperties']
                    for struct_name in struct_names:
                        if struct_name == 'VkFormatProperties3':
                            struct_flags = converter.to_flag64_list(missing_flags)
                        elif struct_name == 'VkFormatProperties3KHR':
                            struct_flags = converter.to_flag4khr_list(missing_flags)
                        else:
                            struct_flags = missing_flags
                        member_flags = combined_format.setdefault(struct_name, {}).setdefault(member_name, [])
                        member_flags.extend(flag for flag in struct_flags if flag not in member_flags)

    def get_least_capable_value(self, xmlmember, val1, val2):
        """Returns the least capable of two values of a 'min' or 'max' member, element by element, or None when it can't be determined."""
        tokens = [t.strip() for t in xmlmember.limitType.split(',')] if xmlmember.limitType else []
        if 'min' in tokens:
            pick = max
        elif 'max' in tokens:
            pick = min
        else:
            return None
        if isinstance(val1, dict) and isinstance(val2, dict) and val1.keys() == val2.keys():
            values = {key: self.get_least_capable_value(xmlmember, val1[key], val2[key]) for key in val1}
            return None if None in values.values() else values
        if isinstance(val1, list) and isinstance(val2, list) and len(val1) == len(val2):
            values = [self.get_least_capable_value(xmlmember, v1, v2) for v1, v2 in zip(val1, val2)]
            return None if None in values else values
        if isinstance(val1, bool) or isinstance(val2, bool):
            return None
        if isinstance(val1, (int, float)) and isinstance(val2, (int, float)):
            return pick(val1, val2)
        return None

    def get_mismatch_value(self, struct_name, member, xmlmember, values):
        """
        Returns the value of a member whose values can't be combined following its limittype, e.g. 'min,pot' values
        which aren't powers of two or 'min,mul' values without a common multiple, or None to remove the member.
        Instead of removing the member, the Vulkan core requirement of the combined profile Vulkan version is used,
        or, when a profile defines a less capable value than the Vulkan core requirement, the least capable value
        of the profiles.
        """
        if self.core_minimums is None or xmlmember is None:
            return None
        lookup_struct = 'VkPhysicalDeviceProperties' if struct_name in ('VkPhysicalDeviceLimits', 'VkPhysicalDeviceSparseProperties') else struct_name
        found, core_value = get_parent_property_value(self.core_minimums, lookup_struct, member, self.vk)
        if not found:
            return None
        if xmlmember.type in ('uint64_t', 'VkDeviceSize') and not isinstance(core_value, (list, dict)):
            core_value = int(core_value)
        elif xmlmember.type == 'float' and not isinstance(core_value, (list, dict)):
            core_value = float(core_value)

        value = copy.deepcopy(core_value)
        for profile_value in values:
            least_capable = self.get_least_capable_value(xmlmember, value, profile_value)
            if least_capable is None:
                return None
            value = least_capable
        logging.info(f"The {self.mode} of '{struct_name}::{member}' values {values} can't be combined, using {value} based on the Vulkan core requirement {core_value}")
        return value

    def resolve_mismatch(self, combined, member, xmlmember, struct_name, values):
        """Sets combined[member] to get_mismatch_value() or removes the member when it returns None."""
        value = self.get_mismatch_value(struct_name, member, xmlmember, values)
        if value is None:
            del combined[member]
        else:
            combined[member] = value

    def combine_dependent_capabilities(self, jsons, profile_names, api_version, combined_caps: dict) -> dict[str, dict]:
        """
        Combines the capability blocks with a 'depends' condition of the profiles, by condition, following the combine
        mode. For a condition, the requirements of a profile for the devices satisfying it are its unconditional
        capability blocks merged with its blocks with that condition, or only its unconditional blocks without such a
        block. These requirements are combined like the unconditional blocks: the least capable values for an
        intersection, the most capable values for a union. Returns, by condition, the combined requirements which
        differ from combined_caps, the combined unconditional capabilities. When combined_caps satisfies a condition,
        every device supporting the combined profile satisfies it: its requirements are merged into combined_caps.
        For an intersection, the requirements for the devices satisfying several conditions are also combined, with the
        conjunction of the conditions, e.g. 'A+B' for the conditions 'A' of a profile and 'B' of another profile.
        The conditions are compared once their feature structures are canonicalized for api_version.
        """
        version = VK_VERSION.from_string('.'.join(str(part) for part in api_version))

        # The unconditional blocks and the blocks by condition of each profile
        profiles_blocks = []
        conditions = []
        for json_data, profile_name in zip(jsons, profile_names):
            capabilities_dict = json_data.get('capabilities', {})
            unconditional_blocks = {}
            dependent_blocks: dict[str, list[str]] = {}
            for block_name in collect_block_names(json_data['profiles'][profile_name].get('capabilities', [])):
                block = capabilities_dict.get(block_name)
                if not isinstance(block, dict):
                    continue
                depends = get_block_depends(block)
                if depends is None:
                    unconditional_blocks[block_name] = block
                    continue
                condition = canonicalize_depends(self.vk, version, depends)
                dependent_blocks.setdefault(condition, []).append(block_name)
                if condition not in conditions:
                    conditions.append(condition)
            profiles_blocks.append((json_data, unconditional_blocks, dependent_blocks))

        def combine_requirements(condition_set: tuple[str, ...]) -> dict:
            """Combines the requirements of the profiles for the devices satisfying every condition of condition_set."""
            condition_jsons = []
            condition_profile_names = []
            for index, (json_data, unconditional_blocks, dependent_blocks) in enumerate(profiles_blocks):
                blocks = {name: copy.deepcopy(block) for name, block in unconditional_blocks.items()}
                for condition in condition_set:
                    for block_name in dependent_blocks.get(condition, []):
                        blocks[block_name] = {key: copy.deepcopy(value) for key, value in json_data['capabilities'][block_name].items() if key != 'depends'}
                profile_name = f"profile_{index}"
                condition_jsons.append({'capabilities': blocks, 'profiles': {profile_name: {'capabilities': list(blocks.keys())}}})
                condition_profile_names.append(profile_name)
            return self.combine_capabilities(condition_jsons, condition_profile_names, api_version)

        # Each condition on its own
        dependent_caps_by_set: dict[tuple[str, ...], dict] = {}
        remaining_conditions = []
        for condition in conditions:
            condition_caps = combine_requirements((condition,))

            # Every device supporting the combined profile satisfies a condition its unconditional features satisfy
            enabled_exts = set(combined_caps.get('extensions', {}).keys())
            enabled_features = {(struct_name, member_name) for struct_name, members in combined_caps.get('features', {}).items()
                                for member_name, value in members.items() if value is True}
            if evaluateFeatureDepends(self.vk, condition, version, enabled_exts, enabled_features):
                deep_merge_dict(combined_caps, condition_caps)
                continue

            remaining_conditions.append(condition)
            strip_dict_duplication(condition_caps, combined_caps, strip_list_elements=True)
            if condition_caps:
                dependent_caps_by_set[(condition,)] = condition_caps

        # For an intersection, the devices satisfying several conditions have the least capable requirements of the
        # profiles for these devices, which may be more capable than the requirements for each condition on its own,
        # e.g. the requirements of a profile for one condition and of another profile for the other condition. These
        # requirements are written in a block with the conjunction of the conditions. For a union, the blocks of each
        # condition already require the most capable values from the devices satisfying several conditions.
        if self.mode == 'intersection' and len(remaining_conditions) > 1:
            if len(remaining_conditions) > MAX_COMBINED_DEPENDS_CONDITIONS:
                logging.warning(f"The {len(remaining_conditions)} 'depends' conditions are not combined together, as there are more than {MAX_COMBINED_DEPENDS_CONDITIONS}: only the requirements for each condition on its own are combined")
            else:
                for size in range(2, len(remaining_conditions) + 1):
                    for condition_set in itertools.combinations(remaining_conditions, size):
                        set_caps = combine_requirements(condition_set)
                        # The devices satisfying the conditions also satisfy the blocks of their subsets
                        reference = copy.deepcopy(combined_caps)
                        for subset, subset_caps in dependent_caps_by_set.items():
                            if set(subset) < set(condition_set):
                                deep_merge_dict(reference, copy.deepcopy(subset_caps))
                        strip_dict_duplication(set_caps, reference, strip_list_elements=True)
                        if set_caps:
                            dependent_caps_by_set[condition_set] = set_caps

        def conjunction(condition_set: tuple[str, ...]) -> str:
            return '+'.join(f"({condition})" if ',' in condition else condition for condition in condition_set)

        return {conjunction(condition_set): caps for condition_set, caps in dependent_caps_by_set.items()}


    def combine_capabilities(self, jsons, profile_names, api_version):
        combined_extensions = dict()
        combined_features = dict()
        combined_properties = dict()
        combined_formats = dict()
        profiles_formats = list()
        combined_qfp = list()
        combined_video_profiles = list()

        for i in range(len(jsons)):
            self.first = (i == 0)

            # Aggregate all capability blocks for profile i first
            profile_cap = {
                'extensions': {},
                'features': {},
                'properties': {},
                'formats': {},
                'queueFamiliesProperties': [],
                'videoProfiles': []
            }

            block_names = collect_block_names(jsons[i]['profiles'][profile_names[i]].get('capabilities', []))
            for capability_name in block_names:
                if capability_name not in jsons[i].get('capabilities', {}):
                    continue
                cap = jsons[i]['capabilities'][capability_name]

                # The requirements of a capability block with a 'depends' condition don't apply to every device: they
                # are combined separately, by condition, by combine_dependent_capabilities()
                if get_block_depends(cap) is not None:
                    continue

                if 'extensions' in cap:
                    for extension, spec_ver in cap['extensions'].items():
                        profile_cap['extensions'][extension] = spec_ver

                if 'features' in cap:
                    for feature_name, feat_members in cap['features'].items():
                        if feature_name not in profile_cap['features']:
                            profile_cap['features'][feature_name] = {}
                        profile_cap['features'][feature_name].update(feat_members)

                if 'properties' in cap:
                    for property_name, prop_members in cap['properties'].items():
                        if property_name not in profile_cap['properties']:
                            profile_cap['properties'][property_name] = {}
                        deep_merge_dict(profile_cap['properties'][property_name], prop_members)

                if 'formats' in cap:
                    for fmt_name, fmt_data in cap['formats'].items():
                        if fmt_name not in profile_cap['formats']:
                            profile_cap['formats'][fmt_name] = {}
                        deep_merge_dict(profile_cap['formats'][fmt_name], fmt_data)

                if 'queueFamiliesProperties' in cap:
                    for qfp in cap['queueFamiliesProperties']:
                        profile_cap['queueFamiliesProperties'].append(qfp)

                if 'videoProfiles' in cap:
                    for vp in cap['videoProfiles']:
                        profile_cap['videoProfiles'].append(vp)

            profiles_formats.append(profile_cap['formats'])

            if self.mode == 'intersection' and not self.first:
                if profile_cap['features']:
                    for feature in dict(combined_features):
                        if feature not in profile_cap['features']:
                            del combined_features[feature]
                else:
                    combined_features.clear()

                if profile_cap['properties']:
                    for prop in dict(combined_properties):
                        if prop not in profile_cap['properties']:
                            del combined_properties[prop]
                else:
                    combined_properties.clear()

                if profile_cap['formats']:
                    for fmt_name in dict(combined_formats):
                        if fmt_name not in profile_cap['formats']:
                            del combined_formats[fmt_name]
                else:
                    combined_formats.clear()

            # Extensions
            if profile_cap['extensions']:
                if self.mode == 'union' or self.first:
                    for extension, spec_ver in profile_cap['extensions'].items():
                        combined_extensions[extension] = spec_ver
                elif self.mode == 'intersection':
                    for extension in list(combined_extensions):
                        if extension not in profile_cap['extensions']:
                            del combined_extensions[extension]
            elif self.mode == 'intersection' and not self.first:
                # A profile without extensions has no extension in common with the other profiles
                combined_extensions.clear()

            # Features
            if profile_cap['features']:
                for feature_name, feat_members in profile_cap['features'].items():
                    self.add_struct(feature_name, feat_members, combined_features)

            # Properties
            if profile_cap['properties']:
                for property_name, prop_members in profile_cap['properties'].items():
                    if property_name in combined_properties:
                        self.add_members(combined_properties[property_name], prop_members, property_name)
                    else:
                        if self.mode == 'union' or self.first:
                            combined_properties[property_name] = dict()
                            self.add_members(combined_properties[property_name], prop_members, property_name)

            # Formats
            if profile_cap['formats']:
                for fmt_name in profile_cap['formats']:
                    if (fmt_name not in combined_formats) and (self.mode == 'union' or self.first):
                        combined_formats[fmt_name] = {
                            prop_struct_name: {} for prop_struct_name in FORMAT_FEATURES_COMBINED_STRUCTS
                        }

                    if fmt_name in combined_formats:
                        for prop_struct_name in FORMAT_FEATURES_COMBINED_STRUCTS:
                            for feat_cat in ['linearTilingFeatures', 'optimalTilingFeatures', 'bufferFeatures']:
                                self.combine_format_features(combined_formats, fmt_name, profile_cap, prop_struct_name, feat_cat)
                        self.combine_format_structs(combined_formats[fmt_name], profile_cap['formats'][fmt_name])

            # Queue Families
            if profile_cap['queueFamiliesProperties']:
                if self.mode == 'intersection':
                    if self.first:
                        for qfp in profile_cap['queueFamiliesProperties']:
                            combined_qfp.append(qfp)
                    else:
                        for mqfp in list(combined_qfp):
                            found = False
                            for qfp in profile_cap['queueFamiliesProperties']:
                                if mqfp['VkQueueFamilyProperties']['queueFlags'] != qfp['VkQueueFamilyProperties']['queueFlags']:
                                    continue
                                if mqfp['VkQueueFamilyProperties']['queueCount'] != qfp['VkQueueFamilyProperties']['queueCount']:
                                    continue
                                if mqfp['VkQueueFamilyProperties']['timestampValidBits'] != qfp['VkQueueFamilyProperties']['timestampValidBits']:
                                    continue
                                if mqfp['VkQueueFamilyProperties']['minImageTransferGranularity']['width'] != qfp['VkQueueFamilyProperties']['minImageTransferGranularity']['width']:
                                    continue
                                if mqfp['VkQueueFamilyProperties']['minImageTransferGranularity']['height'] != qfp['VkQueueFamilyProperties']['minImageTransferGranularity']['height']:
                                    continue
                                if mqfp['VkQueueFamilyProperties']['minImageTransferGranularity']['depth'] != qfp['VkQueueFamilyProperties']['minImageTransferGranularity']['depth']:
                                    continue
                                found = True
                                break
                            if not found:
                                combined_qfp.remove(mqfp)

                elif self.mode == 'union':
                    for qfp in profile_cap['queueFamiliesProperties']:
                        if not combined_qfp:
                            combined_qfp.append(qfp)
                        else:
                            for mqfp in combined_qfp:
                                if not self.compareList(mqfp['VkQueueFamilyProperties']['queueFlags'], qfp['VkQueueFamilyProperties']['queueFlags']):
                                    combined_qfp.append(qfp)
                                elif qfp['VkQueueFamilyProperties']['queueCount'] != mqfp['VkQueueFamilyProperties']['queueCount']:
                                    combined_qfp.append(qfp)
                                elif qfp['VkQueueFamilyProperties']['timestampValidBits'] != mqfp['VkQueueFamilyProperties']['timestampValidBits']:
                                    combined_qfp.append(qfp)
                                elif qfp['VkQueueFamilyProperties']['minImageTransferGranularity']['width'] != mqfp['VkQueueFamilyProperties']['minImageTransferGranularity']['width']:
                                    combined_qfp.append(qfp)
                                elif qfp['VkQueueFamilyProperties']['minImageTransferGranularity']['height'] != mqfp['VkQueueFamilyProperties']['minImageTransferGranularity']['height']:
                                    combined_qfp.append(qfp)
                                elif qfp['VkQueueFamilyProperties']['minImageTransferGranularity']['depth'] != mqfp['VkQueueFamilyProperties']['minImageTransferGranularity']['depth']:
                                    combined_qfp.append(qfp)

            # Video Profiles
            if profile_cap['videoProfiles']:
                if self.mode == 'intersection':
                    if self.first:
                        for video_profile in profile_cap['videoProfiles']:
                            combined_video_profiles.append(video_profile)
                    else:
                        def deep_compare(a, b):
                            if isinstance(a, list):
                                if isinstance(b, list) and len(a) == len(b):
                                    return all(deep_compare(a[idx], b[idx]) for idx in range(len(a)))
                                return False
                            elif isinstance(a, dict):
                                if isinstance(b, dict) and len(a.keys()) == len(b.keys()):
                                    return all(k in b and deep_compare(a[k], b[k]) for k in a.keys())
                                return False
                            else:
                                return a == b

                        for combined_video_profile in list(combined_video_profiles):
                            found = any(deep_compare(combined_video_profile, vp) for vp in profile_cap['videoProfiles'])
                            if not found:
                                combined_video_profiles.remove(combined_video_profile)

                elif self.mode == 'union':
                    for video_profile in profile_cap['videoProfiles']:
                        combined_video_profiles.append(video_profile)

        self.add_core_format_minimums(combined_formats, profiles_formats)

        capabilities = dict()
        if combined_extensions:
            sorted_extensions = collections.OrderedDict(sorted(combined_extensions.items()))
            capabilities['extensions'] = dict(sorted_extensions)

        if combined_features:
            for feature in dict(combined_features):
                if not combined_features[feature]:
                    del combined_features[feature]

            sorted_features = collections.OrderedDict(sorted(combined_features.items()))
            capabilities['features'] = dict(sorted_features)

        if combined_properties:
            for prop in dict(combined_properties):
                if not combined_properties[prop]:
                    del combined_properties[prop]

            sorted_properties = collections.OrderedDict(sorted(combined_properties.items()))
            capabilities['properties'] = dict(sorted_properties)

        if combined_formats:
            sorted_formats = collections.OrderedDict(sorted(combined_formats.items()))
            capabilities['formats'] = dict(sorted_formats)

            formats_to_remove = []
            for fmt_name in capabilities['formats']:
                for prop_name in FORMAT_FEATURES_COMBINED_STRUCTS:
                    for feat_cat in ['linearTilingFeatures', 'optimalTilingFeatures', 'bufferFeatures']:
                        if feat_cat in capabilities['formats'][fmt_name][prop_name]:
                            if not capabilities['formats'][fmt_name][prop_name][feat_cat]:
                                del capabilities['formats'][fmt_name][prop_name][feat_cat]
                for prop_name in list(capabilities['formats'][fmt_name]):
                    if not capabilities['formats'][fmt_name][prop_name]:
                        del capabilities['formats'][fmt_name][prop_name]
                if not capabilities['formats'][fmt_name]:
                    formats_to_remove.append(fmt_name)

            for fmt_name in formats_to_remove:
                del capabilities['formats'][fmt_name]

        if combined_qfp:
            capabilities['queueFamiliesProperties'] = combined_qfp

        if combined_video_profiles:
            capabilities['videoProfiles'] = combined_video_profiles

        return capabilities

    def compareList(self, l1, l2):
        return collections.Counter(l1) == collections.Counter(l2)

    def combine_format_structs(self, combined_format, format_structs):
        """
        Combines the VkFormatProperties2 pNext chain structures other than the format features structures
        (e.g. VkTensorFormatPropertiesARM, VkDrmFormatModifierPropertiesListEXT) of a format, following
        the limittype of their members in vk.xml like the properties structures.
        """
        if self.mode == 'intersection' and not self.first:
            for struct_name in list(combined_format):
                if struct_name not in FORMAT_FEATURES_COMBINED_STRUCTS and struct_name not in format_structs:
                    del combined_format[struct_name]

        for struct_name, members in format_structs.items():
            if struct_name in FORMAT_FEATURES_COMBINED_STRUCTS or not isinstance(members, dict):
                continue
            if struct_name in combined_format:
                self.add_members(combined_format[struct_name], members, struct_name)
            elif self.mode == 'union' or self.first:
                combined_format[struct_name] = dict()
                self.add_members(combined_format[struct_name], members, struct_name)

    def sync_format_array_count_members(self, capabilities_block):
        """
        Updates the count members of the format structures arrays (e.g. drmFormatModifierCount) after their arrays
        were modified, removing the structures left without any array element.
        """
        formats = capabilities_block.get('formats') if isinstance(capabilities_block, dict) else None
        if not isinstance(formats, dict):
            return

        for fmt_name in list(formats):
            format_structs = formats[fmt_name]
            if not isinstance(format_structs, dict):
                continue
            for struct_name in list(format_structs):
                struct_obj = getStructByName(self.vk.structs, struct_name)
                count_to_array = self.get_count_to_array_map(struct_obj)
                if not count_to_array or not isinstance(format_structs[struct_name], dict):
                    continue
                self.sync_array_count_members(format_structs[struct_name], struct_obj)
                remaining = {
                    k: v for k, v in format_structs[struct_name].items()
                    if not (k in count_to_array and v == 0) and v != []
                }
                if not remaining:
                    del format_structs[struct_name]
            if not format_structs:
                del formats[fmt_name]

        if not formats:
            del capabilities_block['formats']

    def combine_format_features(self, combined_formats, fmt_name, capability, prop_name, features):
        if fmt_name in capability['formats'] and prop_name in capability['formats'][fmt_name]:
            if features in capability['formats'][fmt_name][prop_name]:
                if features not in combined_formats[fmt_name][prop_name]:
                    if self.mode == 'union' or self.first:
                        combined_formats[fmt_name][prop_name][features] = list(capability['formats'][fmt_name][prop_name][features])
                else:
                    if self.mode == 'union':
                        for feat in capability['formats'][fmt_name][prop_name][features]:
                            if feat not in combined_formats[fmt_name][prop_name][features]:
                                combined_formats[fmt_name][prop_name][features].append(feat)
                    else:
                        for feat in list(combined_formats[fmt_name][prop_name][features]):
                            if feat not in capability['formats'][fmt_name][prop_name][features]:
                                combined_formats[fmt_name][prop_name][features].remove(feat)

    def add_struct(self, struct_name, struct_data, combined):
        if struct_name in combined:
            if self.mode == 'union':
                for member, val in struct_data.items():
                    if member in combined[struct_name]:
                        combined[struct_name][member] = combined[struct_name][member] or val
                    else:
                        combined[struct_name][member] = val
            elif self.mode == 'intersection':
                if self.first:
                    for member, val in struct_data.items():
                        combined[struct_name][member] = val
                for member in list(combined[struct_name]):
                    if member not in struct_data:
                        del combined[struct_name][member]
                    elif struct_data[member] != combined[struct_name][member]:
                        del combined[struct_name][member]
        else:
            if self.mode == 'union' or self.first:
                combined[struct_name] = dict(struct_data)

    def add_members(self, combined, entry, property_name=None):
        struct_obj = getStructByName(self.vk.structs, property_name) if property_name else None
        count_to_array = self.get_count_to_array_map(struct_obj)

        if property_name and struct_obj:
            for member in list(combined):
                if property_name == 'VkPhysicalDeviceProperties' and member in ('limits', 'sparseProperties'):
                    continue
                mem_obj = getMemberByName(struct_obj, member)
                if mem_obj:
                    tokens = [t.strip() for t in mem_obj.limitType.split(',')] if mem_obj.limitType else []
                    is_ptr_array = self.is_pointer_array_member(mem_obj, combined[member])
                    is_count = member in count_to_array
                    if 'noauto' in tokens and not is_ptr_array and not is_count:
                        del combined[member]

        if self.mode == 'intersection' and not self.first:
            for member in list(combined):
                if property_name == 'VkPhysicalDeviceProperties' and member in ('limits', 'sparseProperties'):
                    continue
                if member not in entry:
                    del combined[member]

        for member, val in entry.items():
            if property_name == 'VkPhysicalDeviceProperties' and member == 'limits':
                if 'limits' not in combined:
                    if self.mode == 'union' or self.first:
                        combined['limits'] = dict()
                    else:
                        continue
                limits_struct_obj = self.vk.structs.get('VkPhysicalDeviceLimits')
                self.add_members_nested(combined['limits'], val, limits_struct_obj, 'VkPhysicalDeviceLimits')
                continue

            if property_name == 'VkPhysicalDeviceProperties' and member == 'sparseProperties':
                if 'sparseProperties' not in combined:
                    if self.mode == 'union' or self.first:
                        combined['sparseProperties'] = dict()
                    else:
                        continue
                sparse_struct_obj = self.vk.structs.get('VkPhysicalDeviceSparseProperties')
                self.add_members_nested(combined['sparseProperties'], val, sparse_struct_obj, 'VkPhysicalDeviceSparseProperties')
                continue

            xmlmember = getMemberByName(struct_obj, member) if struct_obj else None

            if member not in combined:
                if xmlmember:
                    tokens = [t.strip() for t in xmlmember.limitType.split(',')] if xmlmember.limitType else []
                    is_ptr_array = self.is_pointer_array_member(xmlmember, val)
                    is_count = member in count_to_array
                    if 'noauto' in tokens and not is_ptr_array and not is_count:
                        continue
                if self.mode == 'union' or self.first:
                    if xmlmember and xmlmember.type in ('uint64_t', 'VkDeviceSize'):
                        combined[member] = int(val)
                    else:
                        combined[member] = val
            else:
                limittype = xmlmember.limitType if xmlmember else None
                tokens = [t.strip() for t in limittype.split(',')] if limittype else []
                if 'struct' in tokens and xmlmember and not self.is_pointer_array_member(xmlmember, val):
                    sub_struct_obj = getStructByName(self.vk.structs, xmlmember.type)
                    if sub_struct_obj:
                        for smember in sub_struct_obj.members:
                            sm_name = smember.name
                            if sm_name in combined[member]:
                                if sm_name in val:
                                    self.combine_members(combined[member], sm_name, val, smember, xmlmember.type)
                            elif (self.mode == 'union' or self.first) and (sm_name in val):
                                if smember.type in ('uint64_t', 'VkDeviceSize'):
                                    combined[member][sm_name] = int(val[sm_name])
                                else:
                                    combined[member][sm_name] = val[sm_name]
                        self.sync_array_count_members(combined[member], sub_struct_obj)
                elif xmlmember:
                    self.combine_members(combined, member, entry, xmlmember, property_name)

        if struct_obj:
            self.sync_array_count_members(combined, struct_obj)

    def add_members_nested(self, combined, entry, struct_obj, struct_name):
        count_to_array = self.get_count_to_array_map(struct_obj)

        if struct_obj:
            for member in list(combined):
                xmlmember = getMemberByName(struct_obj, member)
                if xmlmember:
                    tokens = [t.strip() for t in xmlmember.limitType.split(',')] if xmlmember.limitType else []
                    is_ptr_array = self.is_pointer_array_member(xmlmember, combined[member])
                    is_count = member in count_to_array
                    if 'noauto' in tokens and not is_ptr_array and not is_count:
                        del combined[member]

        if self.mode == 'intersection' and not self.first:
            for member in list(combined):
                if member not in entry:
                    del combined[member]

        for member, val in entry.items():
            xmlmember = getMemberByName(struct_obj, member) if struct_obj else None
            if member not in combined:
                if xmlmember:
                    tokens = [t.strip() for t in xmlmember.limitType.split(',')] if xmlmember.limitType else []
                    is_ptr_array = self.is_pointer_array_member(xmlmember, val)
                    is_count = member in count_to_array
                    if 'noauto' in tokens and not is_ptr_array and not is_count:
                        continue
                if self.mode == 'union' or self.first:
                    if xmlmember and xmlmember.type in ('uint64_t', 'VkDeviceSize'):
                        combined[member] = int(val)
                    else:
                        combined[member] = val
            else:
                if xmlmember:
                    self.combine_members(combined, member, entry, xmlmember, struct_name)

        if struct_obj:
            self.sync_array_count_members(combined, struct_obj)

    def _combine_min_pot_intersection(self, val1, val2):
        try:
            i1 = int(val1)
            i2 = int(val2)
            if i1 > 0 and (i1 & (i1 - 1)) == 0 and i2 > 0 and (i2 & (i2 - 1)) == 0:
                return max(i1, i2)
        except (ValueError, TypeError):
            pass
        return None

    def _combine_min_mul_intersection(self, val1, val2, is_float=False):
        if not is_float and isinstance(val1, int) and isinstance(val2, int) and not isinstance(val1, bool) and not isinstance(val2, bool):
            return math.lcm(val1, val2)
        try:
            f1 = float(val1)
            f2 = float(val2)
            a = min(f1, f2)
            b = max(f1, f2)
            if a <= 0:
                return None
            ratio = b / a
            if math.isclose(ratio % 1, 0, abs_tol=1e-4) or math.isclose(ratio % 1, 1, abs_tol=1e-4):
                return b if isinstance(val1, float) or isinstance(val2, float) or is_float else int(b)
            for k in range(2, 11):
                candidate = a * k
                c_ratio = candidate / b
                if math.isclose(c_ratio % 1, 0, abs_tol=1e-4) or math.isclose(c_ratio % 1, 1, abs_tol=1e-4):
                    return candidate if isinstance(val1, float) or isinstance(val2, float) or is_float else int(candidate)
        except (ValueError, TypeError):
            pass
        return None

    def _combine_min_pot_union(self, val1, val2):
        try:
            i1 = int(val1)
            i2 = int(val2)
            if i1 > 0 and (i1 & (i1 - 1)) == 0 and i2 > 0 and (i2 & (i2 - 1)) == 0:
                return min(i1, i2)
        except (ValueError, TypeError):
            pass
        return None

    def _combine_min_mul_union(self, val1, val2, is_float=False):
        if not is_float and isinstance(val1, int) and isinstance(val2, int) and not isinstance(val1, bool) and not isinstance(val2, bool):
            res = math.gcd(val1, val2)
            return res if res > 0 else None
        try:
            f1 = float(val1)
            f2 = float(val2)
            a = min(f1, f2)
            b = max(f1, f2)
            if a <= 0:
                return None
            ratio = b / a
            if math.isclose(ratio % 1, 0, abs_tol=1e-4) or math.isclose(ratio % 1, 1, abs_tol=1e-4):
                return a if isinstance(val1, float) or isinstance(val2, float) or is_float else int(a)
        except (ValueError, TypeError):
            pass
        return None

    def get_struct_array_key_members(self, element_struct) -> list[str]:
        """Returns the members identifying an element of an array of structures: the members with an exact limittype."""
        if not element_struct:
            return []
        return [
            m.name for m in element_struct.members
            if m.limitType and 'exact' in [t.strip() for t in m.limitType.split(',')]
        ]

    def combine_struct_array(self, combined, member, entry, element_struct, key_members):
        """
        Combines arrays of structures (e.g. VkDrmFormatModifierPropertiesListEXT::pDrmFormatModifierProperties) by
        matching the elements with the same key members values (e.g. drmFormatModifier) and combining the other
        members of the matched elements following their limittype.
        """
        def element_key(element):
            return tuple(str(element.get(name)) for name in key_members)

        entry_elements = {}
        for element in entry[member]:
            if isinstance(element, dict):
                entry_elements.setdefault(element_key(element), element)

        result = []
        for element in combined[member]:
            if not isinstance(element, dict):
                continue
            other = entry_elements.pop(element_key(element), None)
            if other is None:
                if self.mode == 'union':
                    result.append(element)
                continue

            merged = copy.deepcopy(element)
            for smember in element_struct.members:
                name = smember.name
                if name in key_members:
                    continue
                if name in merged and name in other:
                    self.combine_members(merged, name, other, smember, element_struct.name)
                elif name in other and self.mode == 'union':
                    merged[name] = copy.deepcopy(other[name])
                elif name in merged and self.mode == 'intersection':
                    del merged[name]
            result.append(merged)

        if self.mode == 'union':
            result.extend(copy.deepcopy(element) for element in entry_elements.values())

        combined[member] = result

    def combine_members(self, combined, member, entry, xmlmember, property_name=None):
        limittype = xmlmember.limitType if xmlmember else None
        tokens = [t.strip() for t in limittype.split(',')] if limittype else []

        is_list = isinstance(combined[member], list) or (member in entry and isinstance(entry[member], list))
        is_ptr_array = self.is_pointer_array_member(xmlmember, combined[member] if member in combined else entry.get(member))

        if 'noauto' in tokens and not is_ptr_array:
            del combined[member]
            return

        if 'exact' in tokens and not is_ptr_array:
            if xmlmember and xmlmember.type in ('uint64_t', 'VkDeviceSize'):
                if int(combined[member]) != int(entry[member]):
                    del combined[member]
            elif xmlmember and xmlmember.type == 'float':
                if not math.isclose(float(combined[member]), float(entry[member]), abs_tol=1e-5):
                    del combined[member]
            else:
                if combined[member] != entry[member]:
                    del combined[member]
            return

        if is_ptr_array and isinstance(combined[member], list) and isinstance(entry.get(member), list):
            element_struct = getStructByName(self.vk.structs, xmlmember.type)
            key_members = self.get_struct_array_key_members(element_struct)
            if key_members:
                self.combine_struct_array(combined, member, entry, element_struct, key_members)
                return

        is_max = 'max' in tokens or 'bits' in tokens
        is_min = 'min' in tokens
        is_pot = 'pot' in tokens
        is_mul = 'mul' in tokens
        is_range = 'range' in tokens
        is_bitmask = not (is_max or is_min or is_range) and (
            'bitmask' in tokens or 
            is_ptr_array or
            (xmlmember and self.is_enum_type(xmlmember.type))
        )

        if self.mode == 'union':
            if is_max:
                if xmlmember.type == 'VkExtent2D':
                    combined[member]['width'] = max(combined[member]['width'], entry[member]['width'])
                    combined[member]['height'] = max(combined[member]['height'], entry[member]['height'])
                elif xmlmember.type == 'VkExtent3D':
                    combined[member]['width'] = max(combined[member]['width'], entry[member]['width'])
                    combined[member]['height'] = max(combined[member]['height'], entry[member]['height'])
                    combined[member]['depth'] = max(combined[member]['depth'], entry[member]['depth'])
                elif xmlmember.type == 'VkBool32':
                    combined[member] = combined[member] or entry[member]
                elif isinstance(combined[member], list) and isinstance(entry[member], list):
                    length = min(len(combined[member]), len(entry[member]))
                    for idx in range(length):
                        combined[member][idx] = max(combined[member][idx], entry[member][idx])
                else:
                    combined[member] = max(combined[member], entry[member])
            elif is_min:
                if xmlmember.type == 'VkExtent2D':
                    if is_pot:
                        w = self._combine_min_pot_union(combined[member]['width'], entry[member]['width'])
                        h = self._combine_min_pot_union(combined[member]['height'], entry[member]['height'])
                        if w is not None and h is not None:
                            combined[member]['width'], combined[member]['height'] = w, h
                        else:
                            self.resolve_mismatch(combined, member, xmlmember, property_name, [combined[member], entry[member]])
                    elif is_mul:
                        w = self._combine_min_mul_union(combined[member]['width'], entry[member]['width'])
                        h = self._combine_min_mul_union(combined[member]['height'], entry[member]['height'])
                        if w is not None and h is not None:
                            combined[member]['width'], combined[member]['height'] = w, h
                        else:
                            self.resolve_mismatch(combined, member, xmlmember, property_name, [combined[member], entry[member]])
                    else:
                        combined[member]['width'] = min(combined[member]['width'], entry[member]['width'])
                        combined[member]['height'] = min(combined[member]['height'], entry[member]['height'])
                elif xmlmember.type == 'VkExtent3D':
                    if is_pot:
                        w = self._combine_min_pot_union(combined[member]['width'], entry[member]['width'])
                        h = self._combine_min_pot_union(combined[member]['height'], entry[member]['height'])
                        d = self._combine_min_pot_union(combined[member]['depth'], entry[member]['depth'])
                        if w is not None and h is not None and d is not None:
                            combined[member]['width'], combined[member]['height'], combined[member]['depth'] = w, h, d
                        else:
                            self.resolve_mismatch(combined, member, xmlmember, property_name, [combined[member], entry[member]])
                    elif is_mul:
                        w = self._combine_min_mul_union(combined[member]['width'], entry[member]['width'])
                        h = self._combine_min_mul_union(combined[member]['height'], entry[member]['height'])
                        d = self._combine_min_mul_union(combined[member]['depth'], entry[member]['depth'])
                        if w is not None and h is not None and d is not None:
                            combined[member]['width'], combined[member]['height'], combined[member]['depth'] = w, h, d
                        else:
                            self.resolve_mismatch(combined, member, xmlmember, property_name, [combined[member], entry[member]])
                    else:
                        combined[member]['width'] = min(combined[member]['width'], entry[member]['width'])
                        combined[member]['height'] = min(combined[member]['height'], entry[member]['height'])
                        combined[member]['depth'] = min(combined[member]['depth'], entry[member]['depth'])
                elif xmlmember.type == 'VkBool32':
                    combined[member] = combined[member] and entry[member]
                elif isinstance(combined[member], list) and isinstance(entry[member], list):
                    res_arr = []
                    valid = True
                    for idx in range(min(len(combined[member]), len(entry[member]))):
                        if is_pot:
                            res = self._combine_min_pot_union(combined[member][idx], entry[member][idx])
                        elif is_mul:
                            is_float = (xmlmember.type == 'float') or isinstance(combined[member][idx], float)
                            res = self._combine_min_mul_union(combined[member][idx], entry[member][idx], is_float)
                        else:
                            res = min(combined[member][idx], entry[member][idx])
                        if res is None:
                            valid = False
                            break
                        res_arr.append(res)
                    if valid:
                        combined[member] = res_arr
                    else:
                        self.resolve_mismatch(combined, member, xmlmember, property_name, [combined[member], entry[member]])
                else:
                    if is_pot:
                        res = self._combine_min_pot_union(combined[member], entry[member])
                        if res is not None:
                            combined[member] = res
                        else:
                            self.resolve_mismatch(combined, member, xmlmember, property_name, [combined[member], entry[member]])
                    elif is_mul:
                        is_float = (xmlmember.type == 'float') or isinstance(combined[member], float) or isinstance(entry[member], float)
                        res = self._combine_min_mul_union(combined[member], entry[member], is_float)
                        if res is not None:
                            combined[member] = res
                        else:
                            self.resolve_mismatch(combined, member, xmlmember, property_name, [combined[member], entry[member]])
                    else:
                        combined[member] = min(combined[member], entry[member])
            elif is_bitmask:
                if isinstance(combined[member], list) and isinstance(entry[member], list):
                    for smember in entry[member]:
                        if smember not in combined[member]:
                            combined[member].append(smember)
                elif not isinstance(combined[member], list) and not isinstance(entry[member], list):
                    combined[member] = int(combined[member]) | int(entry[member])
            elif is_range:
                combined[member][0] = min(combined[member][0], entry[member][0])
                combined[member][1] = max(combined[member][1], entry[member][1])

        elif self.mode == 'intersection':
            if is_max:
                if xmlmember.type == 'VkExtent2D':
                    combined[member]['width'] = min(combined[member]['width'], entry[member]['width'])
                    combined[member]['height'] = min(combined[member]['height'], entry[member]['height'])
                elif xmlmember.type == 'VkExtent3D':
                    combined[member]['width'] = min(combined[member]['width'], entry[member]['width'])
                    combined[member]['height'] = min(combined[member]['height'], entry[member]['height'])
                    combined[member]['depth'] = min(combined[member]['depth'], entry[member]['depth'])
                elif xmlmember.type == 'VkBool32':
                    combined[member] = combined[member] and entry[member]
                elif isinstance(combined[member], list) and isinstance(entry[member], list):
                    length = min(len(combined[member]), len(entry[member]))
                    for idx in range(length):
                        combined[member][idx] = min(combined[member][idx], entry[member][idx])
                elif xmlmember.type in ('uint64_t', 'VkDeviceSize'):
                    combined[member] = min(int(entry[member]), int(combined[member]))
                elif xmlmember.type == 'float':
                    combined[member] = min(float(entry[member]), float(combined[member]))
                else:
                    combined[member] = min(combined[member], entry[member])
            elif is_min:
                if xmlmember.type == 'VkExtent2D':
                    if is_pot:
                        w = self._combine_min_pot_intersection(combined[member]['width'], entry[member]['width'])
                        h = self._combine_min_pot_intersection(combined[member]['height'], entry[member]['height'])
                        if w is not None and h is not None:
                            combined[member]['width'], combined[member]['height'] = w, h
                        else:
                            self.resolve_mismatch(combined, member, xmlmember, property_name, [combined[member], entry[member]])
                    elif is_mul:
                        w = self._combine_min_mul_intersection(combined[member]['width'], entry[member]['width'])
                        h = self._combine_min_mul_intersection(combined[member]['height'], entry[member]['height'])
                        if w is not None and h is not None:
                            combined[member]['width'], combined[member]['height'] = w, h
                        else:
                            self.resolve_mismatch(combined, member, xmlmember, property_name, [combined[member], entry[member]])
                    else:
                        combined[member]['width'] = max(combined[member]['width'], entry[member]['width'])
                        combined[member]['height'] = max(combined[member]['height'], entry[member]['height'])
                elif xmlmember.type == 'VkExtent3D':
                    if is_pot:
                        w = self._combine_min_pot_intersection(combined[member]['width'], entry[member]['width'])
                        h = self._combine_min_pot_intersection(combined[member]['height'], entry[member]['height'])
                        d = self._combine_min_pot_intersection(combined[member]['depth'], entry[member]['depth'])
                        if w is not None and h is not None and d is not None:
                            combined[member]['width'], combined[member]['height'], combined[member]['depth'] = w, h, d
                        else:
                            self.resolve_mismatch(combined, member, xmlmember, property_name, [combined[member], entry[member]])
                    elif is_mul:
                        w = self._combine_min_mul_intersection(combined[member]['width'], entry[member]['width'])
                        h = self._combine_min_mul_intersection(combined[member]['height'], entry[member]['height'])
                        d = self._combine_min_mul_intersection(combined[member]['depth'], entry[member]['depth'])
                        if w is not None and h is not None and d is not None:
                            combined[member]['width'], combined[member]['height'], combined[member]['depth'] = w, h, d
                        else:
                            self.resolve_mismatch(combined, member, xmlmember, property_name, [combined[member], entry[member]])
                    else:
                        combined[member]['width'] = max(combined[member]['width'], entry[member]['width'])
                        combined[member]['height'] = max(combined[member]['height'], entry[member]['height'])
                        combined[member]['depth'] = max(combined[member]['depth'], entry[member]['depth'])
                elif xmlmember.type == 'VkBool32':
                    combined[member] = combined[member] or entry[member]
                elif isinstance(combined[member], list) and isinstance(entry[member], list):
                    res_arr = []
                    valid = True
                    for idx in range(min(len(combined[member]), len(entry[member]))):
                        if is_pot:
                            res = self._combine_min_pot_intersection(combined[member][idx], entry[member][idx])
                        elif is_mul:
                            is_float = (xmlmember.type == 'float') or isinstance(combined[member][idx], float)
                            res = self._combine_min_mul_intersection(combined[member][idx], entry[member][idx], is_float)
                        else:
                            res = max(combined[member][idx], entry[member][idx])
                        if res is None:
                            valid = False
                            break
                        res_arr.append(res)
                    if valid:
                        combined[member] = res_arr
                    else:
                        self.resolve_mismatch(combined, member, xmlmember, property_name, [combined[member], entry[member]])
                else:
                    if is_pot:
                        res = self._combine_min_pot_intersection(combined[member], entry[member])
                        if res is not None:
                            combined[member] = res
                        else:
                            self.resolve_mismatch(combined, member, xmlmember, property_name, [combined[member], entry[member]])
                    elif is_mul:
                        is_float = (xmlmember.type == 'float') or isinstance(combined[member], float) or isinstance(entry[member], float)
                        res = self._combine_min_mul_intersection(combined[member], entry[member], is_float)
                        if res is not None:
                            combined[member] = res
                        else:
                            self.resolve_mismatch(combined, member, xmlmember, property_name, [combined[member], entry[member]])
                    else:
                        if xmlmember.type in ('uint64_t', 'VkDeviceSize'):
                            combined[member] = max(int(entry[member]), int(combined[member]))
                        elif xmlmember.type == 'float':
                            combined[member] = max(float(entry[member]), float(combined[member]))
                        else:
                            combined[member] = max(combined[member], entry[member])
            elif is_bitmask:
                if isinstance(combined[member], list) and isinstance(entry[member], list):
                    remove_list = []
                    for value in combined[member]:
                        if value not in entry[member]:
                            remove_list.append(value)
                    for value in remove_list:
                        combined[member].remove(value)
                elif not isinstance(combined[member], list) and not isinstance(entry[member], list):
                    combined[member] = int(combined[member]) & int(entry[member])
            elif is_range:
                combined[member][0] = max(combined[member][0], entry[member][0])
                combined[member][1] = min(combined[member][1], entry[member][1])

    def get_profile(self, profile_config, capabilities_key):
        profile = dict()
        profile['version'] = profile_config.version
        if profile_config.stage != 'STABLE':
            profile['status'] = profile_config.stage
        profile['api-version'] = '.'.join(profile_config.api_version)
        profile['label'] = profile_config.label
        profile['description'] = profile_config.description

        if len(profile_config.required_profiles) > 0:
            profile['profiles'] = profile_config.required_profiles
        profile['capabilities'] = list()
        profile['capabilities'].append(capabilities_key)
        return profile
    