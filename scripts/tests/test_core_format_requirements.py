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

import argparse
import copy
import logging
from pathlib import Path
import sys
import unittest

scripts_dir = Path(__file__).resolve().parent.parent
if str(scripts_dir) not in sys.path:
    sys.path.insert(0, str(scripts_dir))

from vulkan_object import VulkanObject
from source.vulkan_object_data import FormatRequirement
from source.vulkan_object_utils import (
    initVulkanObject,
    gatherSatisfiedCoreRequiredFormatsForVersion,
    VK_VERSION
)
from source.transform_utils import AnalyseBits, PullBits, get_format_flag_converter
from source.transform_pull_required_capabilities import pull_required_capabilities_profiles_files
from source.transform_strip_depends import strip_dependent_capabilities_profiles_files
from source.main_validate import VulkanProfilesDataValidation
from source.generate_profiles_combine import VulkanProfilesCombineGenerator, CombineConfig


FORMAT = 'VK_FORMAT_R8G8B8A8_UNORM'
MEMBER = 'optimalTilingFeatures'
NOT_REQUIRED_FLAG = 'VK_FORMAT_FEATURE_DISJOINT_BIT'


class TestCoreFormatRequirements(unittest.TestCase):
    """The Vulkan core format requirements of VulkanObject and their use by the vkprofiles tools."""
    registry_path = None

    def setUp(self):
        self.vk: VulkanObject = initVulkanObject('vulkan', self.registry_path)
        version = VK_VERSION.from_string('1.0.0')
        self.required = gatherSatisfiedCoreRequiredFormatsForVersion(self.vk, version, version, set(), set())
        self.required_flags = self.required[FORMAT]['VkFormatProperties'][MEMBER]

    @staticmethod
    def make_profile(api_version: str, block: dict) -> dict:
        return {"test_profile.json": {
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-304.json#",
            "capabilities": {"baseline": block},
            "profiles": {
                "VP_TEST_profile": {"version": 1, "api-version": api_version, "capabilities": ["baseline"]}
            }
        }}

    def test_baked_requirements(self):
        """The format requirements are baked into the Vulkan versions they were introduced with."""
        for version_name in ('VK_VERSION_1_0', 'VK_VERSION_1_1', 'VK_VERSION_1_4'):
            self.assertTrue(self.vk.versions[version_name].formatRequirement, version_name)
        self.assertIn('VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT', self.required_flags)
        self.assertNotIn(NOT_REQUIRED_FLAG, self.required_flags)

        # The requirements of a Vulkan version don't apply to a device of a previous Vulkan version
        version11 = VK_VERSION.from_string('1.1.0')
        self.assertTrue(gatherSatisfiedCoreRequiredFormatsForVersion(self.vk, version11, version11, set(), set()))
        self.assertFalse(gatherSatisfiedCoreRequiredFormatsForVersion(self.vk, version11, VK_VERSION.from_string('1.0.0'), set(), set()))

    def test_pull_adds_core_formats(self):
        """Pulling the Vulkan 1.0 requirements adds the core required formats to the capability block."""
        json_files_dict = self.make_profile("1.0.68", {})
        pull_required_capabilities_profiles_files(self.vk, [PullBits.REQUIRED_CAPABILITIES], json_files_dict)

        formats = json_files_dict["test_profile.json"]["capabilities"]["baseline"].get("formats", {})
        self.assertEqual(set(formats.keys()), set(self.required.keys()))
        self.assertEqual(formats[FORMAT]['VkFormatProperties'][MEMBER], self.required_flags)

    def test_pull_combines_with_profile_formats(self):
        """The flags a profile defines are kept and the missing core required flags are added to them."""
        json_files_dict = self.make_profile("1.0.68", {
            "formats": {FORMAT: {"VkFormatProperties": {MEMBER: [NOT_REQUIRED_FLAG]}}}
        })
        pull_required_capabilities_profiles_files(self.vk, [PullBits.REQUIRED_CAPABILITIES], json_files_dict)

        flags = json_files_dict["test_profile.json"]["capabilities"]["baseline"]["formats"][FORMAT]['VkFormatProperties'][MEMBER]
        self.assertIn(NOT_REQUIRED_FLAG, flags)
        for flag in self.required_flags:
            self.assertIn(flag, flags)

    def test_pull_satisfied_by_format_properties3(self):
        """A format whose VkFormatProperties3 flags already satisfy the core requirements is left unchanged."""
        converter = get_format_flag_converter(self.vk)
        own_structs = {
            "VkFormatProperties3": {
                member: converter.to_flag64_list(flags)
                for member, flags in self.required[FORMAT]['VkFormatProperties'].items()
            }
        }
        json_files_dict = self.make_profile("1.0.68", {"formats": {FORMAT: copy.deepcopy(own_structs)}})
        pull_required_capabilities_profiles_files(self.vk, [PullBits.REQUIRED_CAPABILITIES], json_files_dict)

        formats = json_files_dict["test_profile.json"]["capabilities"]["baseline"]["formats"]
        self.assertEqual(formats[FORMAT], own_structs)
        self.assertIn('VK_FORMAT_R8G8B8A8_SRGB', formats)

    def test_strip_dependent_format_flags(self):
        """The format flags only required depending on a feature the profile doesn't enable are stripped."""
        format_name = 'VK_FORMAT_BC1_RGB_UNORM_BLOCK'
        dependent_flag = 'VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT'
        self.vk.versions['VK_VERSION_1_0'].formatRequirement.append(FormatRequirement(
            format_name, 'VkFormatProperties', MEMBER, (dependent_flag,), 'VkPhysicalDeviceFeatures::textureCompressionBC'
        ))
        converter = get_format_flag_converter(self.vk)

        def make_formats():
            return {format_name: {
                "VkFormatProperties": {MEMBER: [dependent_flag, 'VK_FORMAT_FEATURE_BLIT_SRC_BIT']},
                "VkFormatProperties3": {MEMBER: converter.to_flag64_list([dependent_flag, 'VK_FORMAT_FEATURE_BLIT_SRC_BIT'])}
            }}

        # Without textureCompressionBC, the flag is stripped from VkFormatProperties and VkFormatProperties3
        json_files_dict = self.make_profile("1.0.68", {"formats": make_formats()})
        strip_dependent_capabilities_profiles_files(self.vk, json_files_dict)
        structs = json_files_dict["test_profile.json"]["capabilities"]["baseline"]["formats"][format_name]
        self.assertEqual(structs["VkFormatProperties"][MEMBER], ['VK_FORMAT_FEATURE_BLIT_SRC_BIT'])
        self.assertEqual(structs["VkFormatProperties3"][MEMBER], converter.to_flag64_list(['VK_FORMAT_FEATURE_BLIT_SRC_BIT']))

        # With textureCompressionBC, the flag is kept
        json_files_dict = self.make_profile("1.0.68", {
            "features": {"VkPhysicalDeviceFeatures": {"textureCompressionBC": True}},
            "formats": make_formats()
        })
        strip_dependent_capabilities_profiles_files(self.vk, json_files_dict)
        structs = json_files_dict["test_profile.json"]["capabilities"]["baseline"]["formats"][format_name]
        self.assertIn(dependent_flag, structs["VkFormatProperties"][MEMBER])

    def test_validate_subcore_formats(self):
        """A format defined by a profile without a core required flag is reported, a format it doesn't define isn't."""
        json_files_dict = self.make_profile("1.0.68", {
            "formats": {FORMAT: {"VkFormatProperties": {MEMBER: ['VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT']}}}
        })
        validator = VulkanProfilesDataValidation(self.vk)
        issues = validator.validate_data(json_files_dict, [AnalyseBits.SUBCORE_CAPABILITIES])

        format_issues = [issue for issue in issues if "Format '" in issue]
        self.assertEqual(len(format_issues), 1, format_issues)
        self.assertIn(FORMAT, format_issues[0])
        self.assertIn(MEMBER, format_issues[0])
        self.assertNotIn("'VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT'", format_issues[0])
        self.assertEqual(getattr(format_issues[0], "level", None), logging.INFO)

    def run_combine(self, block_a: dict, block_b: dict, mode: str = "intersection") -> dict:
        json_a = {"capabilities": {"cap_a": block_a}, "profiles": {"VP_TEST_a": {"version": 1, "api-version": "1.0.68", "capabilities": ["cap_a"]}}}
        json_b = {"capabilities": {"cap_b": block_b}, "profiles": {"VP_TEST_b": {"version": 1, "api-version": "1.0.68", "capabilities": ["cap_b"]}}}

        p_config = CombineConfig.__new__(CombineConfig)
        p_config.name = "VP_TEST_combined"
        p_config.version = 1
        p_config.label = "Test combined profile"
        p_config.description = "Test profile"
        p_config.stage = "STABLE"
        p_config.api_version = ["1", "0", "68"]
        p_config.required_profiles = []
        p_config.input_jsons = [json_a, json_b]
        p_config.input_profile_names = ["VP_TEST_a", "VP_TEST_b"]
        p_config.input_profile_values = [json_a["profiles"]["VP_TEST_a"], json_b["profiles"]["VP_TEST_b"]]
        p_config.combine_mode = mode

        profile_file = {"capabilities": {}, "profiles": {}, "contributors": {}, "history": []}
        VulkanProfilesCombineGenerator(self.vk).combine(p_config, profile_file, mode=mode)
        return profile_file["capabilities"]["VP_TEST_combined_block"]

    def test_combine_intersection_keeps_core_formats(self):
        """The intersection keeps the core required flags of a format a profile doesn't define."""
        block_a = {"formats": {FORMAT: {"VkFormatProperties": {MEMBER: self.required_flags + [NOT_REQUIRED_FLAG]}}}}
        block_b = {"features": {"VkPhysicalDeviceFeatures": {"robustBufferAccess": True}}}

        combined = self.run_combine(block_a, block_b)
        flags = combined["formats"][FORMAT]["VkFormatProperties"][MEMBER]
        self.assertEqual(sorted(flags), sorted(self.required_flags))

    def test_combine_intersection_subcore_profile(self):
        """A profile defining fewer flags than the core requirements limits the flags added to the intersection."""
        block_a = {"formats": {FORMAT: {"VkFormatProperties": {MEMBER: self.required_flags + [NOT_REQUIRED_FLAG]}}}}
        block_b = {"formats": {FORMAT: {"VkFormatProperties": {MEMBER: ['VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT']}}}}

        combined = self.run_combine(block_a, block_b)
        self.assertEqual(combined["formats"][FORMAT]["VkFormatProperties"][MEMBER], ['VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT'])

    def test_combine_intersection_format_properties3(self):
        """
        The core required flags a profile defines with VkFormatProperties3 are kept with VkFormatProperties, available
        with every Vulkan version, when the intersection removes the format.
        """
        converter = get_format_flag_converter(self.vk)
        block_a = {"formats": {FORMAT: {"VkFormatProperties3": {MEMBER: converter.to_flag64_list(self.required_flags + [NOT_REQUIRED_FLAG])}}}}
        block_b = {"features": {"VkPhysicalDeviceFeatures": {"robustBufferAccess": True}}}

        combined = self.run_combine(block_a, block_b)
        structs = combined["formats"][FORMAT]
        self.assertNotIn("VkFormatProperties3", structs)
        self.assertEqual(sorted(structs["VkFormatProperties"][MEMBER]), sorted(self.required_flags))

    def test_combine_intersection_adds_to_format_properties3(self):
        """The core required flags are added with their VkFormatFeatureFlags2 equivalent to the VkFormatProperties3 kept."""
        converter = get_format_flag_converter(self.vk)
        all_flags3 = converter.to_flag64_list(self.required_flags + [NOT_REQUIRED_FLAG])
        block_a = {"formats": {FORMAT: {"VkFormatProperties3": {MEMBER: all_flags3}}}}
        # The intersection of the VkFormatProperties3 flags only keeps the flag not required, profile B defines the core
        # required flags with VkFormatProperties
        block_b = {"formats": {FORMAT: {
            "VkFormatProperties": {MEMBER: self.required_flags},
            "VkFormatProperties3": {MEMBER: converter.to_flag64_list([NOT_REQUIRED_FLAG])}
        }}}

        combined = self.run_combine(block_a, block_b)
        structs = combined["formats"][FORMAT]
        self.assertEqual(sorted(structs["VkFormatProperties3"][MEMBER]), sorted(all_flags3))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument(
        '--registry', '-r', action='store', required=False,
        help='Use specified registry file instead of vk.xml.'
    )

    args, unparsed = parser.parse_known_args()
    TestCoreFormatRequirements.registry_path = args.registry

    unittest.main(argv=[sys.argv[0]] + unparsed)
