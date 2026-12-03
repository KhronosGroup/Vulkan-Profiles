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
import json
from pathlib import Path
import sys
import unittest

scripts_dir = Path(__file__).resolve().parent.parent
if str(scripts_dir) not in sys.path:
    sys.path.insert(0, str(scripts_dir))

from vulkan_object import VulkanObject
from source.vulkan_object_utils import initVulkanObject
from source.transform_strip_unratified import strip_unratified_extensions_profiles_files


class TestConvertStripUnratifiedExtensions(unittest.TestCase):
    registry_path = None

    def setUp(self):
        self.vk: VulkanObject = initVulkanObject('vulkan', self.registry_path)

    def test_strip_unratified_extensions_ratified_retained(self):
        """
        Verifies that ratified extensions (e.g., VK_KHR_variable_pointers) and their
        structures (e.g., VkPhysicalDeviceVariablePointersFeatures) are retained.
        """
        original_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_profile": {
                    "version": 1,
                    "api-version": "1.0.68",
                    "capabilities": ["baseline"]
                }
            },
            "capabilities": {
                "baseline": {
                    "extensions": {
                        "VK_KHR_variable_pointers": 1
                    },
                    "features": {
                        "VkPhysicalDeviceVariablePointersFeatures": {
                            "variablePointers": true
                        }
                    }
                }
            }
        }"""

        expected_json_text = original_json_text

        original_data = json.loads(original_json_text)
        expected_data = json.loads(expected_json_text)

        json_files_dict = {"test_profile.json": original_data}
        strip_unratified_extensions_profiles_files(self.vk, json_files_dict)

        self.assertEqual(json_files_dict["test_profile.json"], expected_data)

    def test_strip_unratified_extensions_unratified_removed(self):
        """
        Verifies that unratified extensions (e.g., VK_AMD_device_coherent_memory) and their
        defining structures (e.g., VkPhysicalDeviceCoherentMemoryFeaturesAMD) are removed.
        """
        original_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_profile": {
                    "version": 1,
                    "api-version": "1.0.68",
                    "capabilities": ["baseline"]
                }
            },
            "capabilities": {
                "baseline": {
                    "extensions": {
                        "VK_AMD_device_coherent_memory": 1
                    },
                    "features": {
                        "VkPhysicalDeviceCoherentMemoryFeaturesAMD": {
                            "deviceCoherentMemory": true
                        }
                    }
                }
            }
        }"""

        expected_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_profile": {
                    "version": 1,
                    "api-version": "1.0.68",
                    "capabilities": ["baseline"]
                }
            },
            "capabilities": {
                "baseline": {}
            }
        }"""

        original_data = json.loads(original_json_text)
        expected_data = json.loads(expected_json_text)

        json_files_dict = {"test_profile.json": original_data}
        strip_unratified_extensions_profiles_files(self.vk, json_files_dict)

        self.assertEqual(json_files_dict["test_profile.json"], expected_data)

    def test_strip_unratified_extensions_mixed(self):
        """
        Verifies that in a block with mixed extensions, unratified ones and their structures
        are stripped while ratified extensions and their structures remain intact.
        """
        original_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_profile": {
                    "version": 1,
                    "api-version": "1.0.68",
                    "capabilities": ["baseline"]
                }
            },
            "capabilities": {
                "baseline": {
                    "extensions": {
                        "VK_KHR_variable_pointers": 1,
                        "VK_AMD_device_coherent_memory": 1
                    },
                    "features": {
                        "VkPhysicalDeviceVariablePointersFeatures": {
                            "variablePointers": true
                        },
                        "VkPhysicalDeviceCoherentMemoryFeaturesAMD": {
                            "deviceCoherentMemory": true
                        }
                    }
                }
            }
        }"""

        expected_json_text = """{
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_profile": {
                    "version": 1,
                    "api-version": "1.0.68",
                    "capabilities": ["baseline"]
                }
            },
            "capabilities": {
                "baseline": {
                    "extensions": {
                        "VK_KHR_variable_pointers": 1
                    },
                    "features": {
                        "VkPhysicalDeviceVariablePointersFeatures": {
                            "variablePointers": true
                        }
                    }
                }
            }
        }"""

        original_data = json.loads(original_json_text)
        expected_data = json.loads(expected_json_text)

        json_files_dict = {"test_profile.json": original_data}
        strip_unratified_extensions_profiles_files(self.vk, json_files_dict)

        self.assertEqual(json_files_dict["test_profile.json"], expected_data)

    def strip_formats_block(self, api_version: str, extensions: dict, format_names: list[str]) -> dict:
        """Strips a single block profile defining the extensions and the formats, and returns the stripped block."""
        format_properties = {"VkFormatProperties": {"optimalTilingFeatures": ["VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT"]}}
        block = {"formats": {format_name: copy.deepcopy(format_properties) for format_name in format_names}}
        if extensions:
            block["extensions"] = dict(extensions)

        json_data = {
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_profile": {"version": 1, "api-version": api_version, "capabilities": ["baseline"]}
            },
            "capabilities": {"baseline": block}
        }

        json_files_dict = {"test_profile.json": json_data}
        strip_unratified_extensions_profiles_files(self.vk, json_files_dict)
        return json_files_dict["test_profile.json"]["capabilities"]["baseline"]

    def test_strip_unratified_extensions_formats_removed(self):
        """
        Verifies that the formats of an unratified extension (e.g., VK_IMG_format_pvrtc) are removed
        with the extension while the core formats remain.
        """
        block = self.strip_formats_block("1.3.0", {"VK_IMG_format_pvrtc": 1},
            ["VK_FORMAT_PVRTC1_2BPP_UNORM_BLOCK_IMG", "VK_FORMAT_PVRTC2_4BPP_SRGB_BLOCK_IMG", "VK_FORMAT_R8_UNORM"])

        self.assertNotIn("extensions", block)
        self.assertEqual(list(block["formats"].keys()), ["VK_FORMAT_R8_UNORM"])

    def test_strip_unratified_extensions_formats_all_removed(self):
        """
        Verifies that the "formats" category is removed when all its formats are defined by unratified extensions.
        """
        block = self.strip_formats_block("1.3.0", {"VK_NV_optical_flow": 1}, ["VK_FORMAT_R16G16_SFIXED5_NV"])

        self.assertEqual(block, {})

    def test_strip_unratified_extensions_formats_promoted_retained(self):
        """
        Verifies that the formats of an unratified extension promoted to core at or below the profile
        API version (e.g., VK_EXT_4444_formats in Vulkan 1.3) are retained by core name, while the
        extension names of the formats, with the EXT suffix, are removed with the extension.
        """
        block = self.strip_formats_block("1.3.0", {"VK_EXT_4444_formats": 1},
            ["VK_FORMAT_A4R4G4B4_UNORM_PACK16", "VK_FORMAT_A4B4G4R4_UNORM_PACK16_EXT"])

        self.assertNotIn("extensions", block)
        self.assertEqual(list(block["formats"].keys()), ["VK_FORMAT_A4R4G4B4_UNORM_PACK16"])

    def test_strip_unratified_extensions_structure_not_promoted_removed(self):
        """
        Verifies that the feature structure of an unratified extension promoted to core without it
        (VkPhysicalDevice4444FormatsFeaturesEXT, VK_EXT_4444_formats promoted to Vulkan 1.3) is removed
        with the extension, even in a Vulkan 1.3 profile.
        """
        json_data = {
            "$schema": "https://schema.khronos.org/vulkan/profiles-0.8.0-106.json#",
            "profiles": {
                "VP_TEST_profile": {"version": 1, "api-version": "1.3.0", "capabilities": ["baseline"]}
            },
            "capabilities": {
                "baseline": {
                    "extensions": {"VK_EXT_4444_formats": 1},
                    "features": {
                        "VkPhysicalDevice4444FormatsFeaturesEXT": {"formatA4R4G4B4": True},
                        "VkPhysicalDeviceVulkan13Features": {"synchronization2": True}
                    }
                }
            }
        }

        json_files_dict = {"test_profile.json": json_data}
        strip_unratified_extensions_profiles_files(self.vk, json_files_dict)

        self.assertEqual(json_files_dict["test_profile.json"]["capabilities"]["baseline"], {
            "features": {"VkPhysicalDeviceVulkan13Features": {"synchronization2": True}}
        })

    def test_strip_unratified_extensions_formats_not_promoted_removed(self):
        """
        Verifies that the formats of an unratified extension promoted to core above the profile
        API version (e.g., VK_EXT_4444_formats in Vulkan 1.2) are removed, including by alias name.
        """
        block = self.strip_formats_block("1.2.0", {"VK_EXT_4444_formats": 1},
            ["VK_FORMAT_A4R4G4B4_UNORM_PACK16", "VK_FORMAT_A4B4G4R4_UNORM_PACK16_EXT"])

        self.assertEqual(block, {})

    def test_strip_unratified_extensions_formats_ratified_retained(self):
        """
        Verifies that the formats of a ratified extension (e.g., VK_KHR_sampler_ycbcr_conversion) are retained.
        """
        block = self.strip_formats_block("1.0.0", {"VK_KHR_sampler_ycbcr_conversion": 1},
            ["VK_FORMAT_G8B8G8R8_422_UNORM_KHR"])

        self.assertEqual(block["extensions"], {"VK_KHR_sampler_ycbcr_conversion": 1})
        self.assertEqual(list(block["formats"].keys()), ["VK_FORMAT_G8B8G8R8_422_UNORM_KHR"])


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument(
        '--registry', '-r', action='store', required=False,
        help='Use specified registry file instead of vk.xml.'
    )

    args, unparsed = parser.parse_known_args()
    TestConvertStripUnratifiedExtensions.registry_path = args.registry

    unittest.main(argv=[sys.argv[0]] + unparsed)