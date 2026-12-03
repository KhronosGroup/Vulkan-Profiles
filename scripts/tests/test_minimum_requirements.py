#!/usr/bin/python3
#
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

"""
Compares profiles/LunarG/VP_LUNARG_minimum_requirements.json, written by hand, with the Vulkan core requirements pulled
by 'vkprofiles transform --pull requirements ignore-defaults depends' into a copy of the file without capabilities.
Both must describe the same Vulkan capabilities, whatever their capability blocks: for each profile, the
unconditional capabilities, including the capabilities of its required profiles, and the capabilities of each
'depends' condition.
"""

import argparse
import copy
import json
from pathlib import Path
import sys
import unittest
from typing import Any

scripts_dir = Path(__file__).resolve().parent.parent
if str(scripts_dir) not in sys.path:
    sys.path.insert(0, str(scripts_dir))

from vulkan_object import VulkanObject
from source.vulkan_object_utils import (
    VK_VERSION,
    StructCapabilityAlias,
    gatherCapabilityAliases,
    initVulkanObject,
    is_member_unsupported_default
)
from source.profiles_json_utils import (
    collect_profile_capabilities,
    collect_profile_dependent_blocks,
    collect_required_profiles_dependent_blocks,
    get_block_depends,
    get_profile_and_file_data,
    is_property_satisfied,
    merge_capability_value
)
from source.transform_utils import PullBits
from source.transform_pull_required_capabilities import (
    canonicalize_depends,
    pull_extension_dependencies_profiles_files,
    pull_required_capabilities_profiles_files
)

PROFILES_FILE = scripts_dir.parent / 'profiles' / 'LunarG' / 'VP_LUNARG_minimum_requirements.json'

Capabilities = dict[tuple, Any]


def get_capability_key(vk: VulkanObject, struct_name: str, member_name: str) -> tuple[str, str]:
    """
    Returns the (structure, member) identifying a capability whatever the aliased structure and member defining it,
    e.g. VkPhysicalDeviceSubgroupProperties::supportedStages for VkPhysicalDeviceVulkan11Properties::subgroupSupportedStages.
    """
    aliases = [StructCapabilityAlias(struct_name, member_name)] + gatherCapabilityAliases(vk, StructCapabilityAlias(struct_name, member_name))
    return min((alias.struct, alias.member) for alias in aliases if isinstance(alias, StructCapabilityAlias))


def flatten_capabilities(vk: VulkanObject, api_version: VK_VERSION, caps: dict) -> Capabilities:
    """
    Returns the capabilities of merged capability blocks as {key: value}, whatever the structures defining them:
    ('extension', name), ('feature', structure, member), ('property', structure, member) and
    ('format', format, structure, member), the aliased capabilities having the same key. The features not required
    and the properties equal to the value of an unsupported property (e.g. false for a 'max' VkBool32 property) are
    not requirements: they are left out. The flags are compared as sets.
    """
    flat: Capabilities = {}

    def add(key: tuple, value: Any):
        if isinstance(value, list) and all(isinstance(item, str) for item in value):
            value = sorted(set(value))
        flat[key] = merge_capability_value(key[-1], flat.get(key), value) if key in flat else value

    for ext_name in caps.get("extensions", {}):
        add(('extension', ext_name), True)

    for struct_name, members in caps.get("features", {}).items():
        for member_name, value in members.items():
            if value is True:
                add(('feature',) + get_capability_key(vk, struct_name, member_name), True)

    for struct_name, members in caps.get("properties", {}).items():
        if struct_name == 'VkPhysicalDeviceProperties':
            sub_structs = [('VkPhysicalDeviceLimits', members.get('limits', {})),
                           ('VkPhysicalDeviceSparseProperties', members.get('sparseProperties', {}))]
            sub_structs += [('VkPhysicalDeviceProperties', {name: value for name, value in members.items()
                                                            if name not in ('limits', 'sparseProperties')})]
        else:
            sub_structs = [(struct_name, members)]
        for sub_struct_name, sub_members in sub_structs:
            for member_name, value in sub_members.items():
                if is_member_unsupported_default(vk, sub_struct_name, member_name, value):
                    continue
                add(('property',) + get_capability_key(vk, sub_struct_name, member_name), value)

    for format_name, structs in caps.get("formats", {}).items():
        for struct_name, members in structs.items():
            for member_name, value in members.items():
                if value:
                    add(('format', format_name, struct_name, member_name), value)

    return flat


def describe_profile(vk: VulkanObject, json_files_dict: dict, profile_name: str) -> tuple[Capabilities, dict[str, Capabilities]]:
    """
    Returns the unconditional capabilities of a profile, including its required profiles, and by 'depends' condition
    the capabilities only required with the condition, i.e. not already required unconditionally.
    """
    profile_obj, json_file_data = get_profile_and_file_data(json_files_dict, profile_name)
    api_version = VK_VERSION.from_string(profile_obj["api-version"])

    unconditional = flatten_capabilities(vk, api_version, collect_profile_capabilities(json_files_dict, json_file_data, profile_obj))

    blocks = list(collect_required_profiles_dependent_blocks(json_files_dict, profile_obj.get("profiles", [])).values())
    blocks += list(collect_profile_dependent_blocks(json_file_data, profile_obj).values())
    conditional: dict[str, Capabilities] = {}
    for block in blocks:
        depends = canonicalize_depends(vk, api_version, get_block_depends(block))
        flat = conditional.setdefault(depends, {})
        for key, value in flatten_capabilities(vk, api_version, block).items():
            flat[key] = merge_capability_value(key[-1], flat.get(key), value) if key in flat else value

    for depends, flat in list(conditional.items()):
        for key, value in list(flat.items()):
            if key in unconditional and is_property_satisfied(unconditional[key], value, key[-1]):
                del flat[key]
        if not flat:
            del conditional[depends]

    return unconditional, conditional


def make_skeleton(profiles_data: dict) -> dict:
    """Returns the profiles file with the same profiles, Vulkan versions and required profiles, without capabilities."""
    skeleton = {key: copy.deepcopy(value) for key, value in profiles_data.items() if key not in ("capabilities", "profiles")}
    skeleton["capabilities"] = {}
    skeleton["profiles"] = {}
    for profile_name, profile_obj in profiles_data["profiles"].items():
        block_name = f"{profile_name}_pulled"
        skeleton["capabilities"][block_name] = {}
        profile_copy = copy.deepcopy(profile_obj)
        profile_copy["capabilities"] = [block_name]
        skeleton["profiles"][profile_name] = profile_copy
    return skeleton


def describe_differences(expected: Capabilities, actual: Capabilities) -> list[str]:
    differences = []
    for key in sorted(set(expected) | set(actual), key=str):
        if key not in actual:
            differences.append(f"  only in {PROFILES_FILE.name}: {key} = {expected[key]}")
        elif key not in expected:
            differences.append(f"  only pulled: {key} = {actual[key]}")
        elif expected[key] != actual[key]:
            differences.append(f"  different: {key} = {expected[key]} in {PROFILES_FILE.name}, {actual[key]} pulled")
    return differences


class TestMinimumRequirements(unittest.TestCase):
    registry_path = None

    @classmethod
    def setUpClass(cls):
        cls.vk: VulkanObject = initVulkanObject('vulkan', cls.registry_path)
        with open(PROFILES_FILE, 'r', encoding='utf-8') as f:
            cls.profiles_data = json.load(f)

        pull_bits = [PullBits.REQUIRED_CAPABILITIES, PullBits.IGNORE_DEFAULTS, PullBits.DEPENDS]
        cls.pulled_files = {PROFILES_FILE.name: make_skeleton(cls.profiles_data)}
        pull_extension_dependencies_profiles_files(cls.vk, pull_bits, cls.pulled_files)
        pull_required_capabilities_profiles_files(cls.vk, pull_bits, cls.pulled_files)

        cls.profiles_files = {PROFILES_FILE.name: cls.profiles_data}

    def test_minimum_requirements_profiles(self):
        """Each profile of the file requires the Vulkan capabilities that the pulled Vulkan core requirements define."""
        for profile_name in self.profiles_data["profiles"]:
            with self.subTest(profile=profile_name):
                expected_unconditional, expected_conditional = describe_profile(self.vk, self.profiles_files, profile_name)
                actual_unconditional, actual_conditional = describe_profile(self.vk, self.pulled_files, profile_name)

                differences = describe_differences(expected_unconditional, actual_unconditional)
                for depends in sorted(set(expected_conditional) | set(actual_conditional)):
                    condition_differences = describe_differences(expected_conditional.get(depends, {}), actual_conditional.get(depends, {}))
                    if condition_differences:
                        differences.append(f" with 'depends': '{depends}':")
                        differences += condition_differences

                if differences:
                    self.fail(f"'{profile_name}' capabilities differ:\n" + "\n".join(differences))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument(
        '--registry', '-r', action='store', required=False,
        help='Use specified registry file instead of vk.xml.'
    )

    args, unparsed = parser.parse_known_args()
    TestMinimumRequirements.registry_path = args.registry

    unittest.main(argv=[sys.argv[0]] + unparsed)
