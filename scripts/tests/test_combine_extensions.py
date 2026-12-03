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

import os
import sys
import json
import argparse
import unittest
import tempfile
from pathlib import Path

scripts_dir = Path(__file__).resolve().parent.parent
if str(scripts_dir) not in sys.path:
    sys.path.insert(0, str(scripts_dir))

from source.main_combine import main_combine, CombineMode

REGISTRY_PATH = None

FORMAT_PROPERTIES = {"VkFormatProperties": {"optimalTilingFeatures": ["VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT"]}}


def make_profile(profile_name, api_version, extensions, formats_4444_feature=True):
    """
    A profile defining the capabilities of VK_EXT_4444_formats (promoted to Vulkan 1.3) and VK_EXT_image_drm_format_modifier:
    a feature structure, the formats by core name and by extension name, and a format structure.
    """
    block = {
        "features": {
            "VkPhysicalDevice4444FormatsFeaturesEXT": {"formatA4R4G4B4": formats_4444_feature}
        },
        "formats": {
            "VK_FORMAT_R8G8B8A8_UNORM": {
                **FORMAT_PROPERTIES,
                "VkDrmFormatModifierPropertiesListEXT": {
                    "drmFormatModifierCount": 1,
                    "pDrmFormatModifierProperties": [{
                        "drmFormatModifier": 0,
                        "drmFormatModifierPlaneCount": 1,
                        "drmFormatModifierTilingFeatures": ["VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT"]
                    }]
                }
            },
            "VK_FORMAT_A4R4G4B4_UNORM_PACK16": FORMAT_PROPERTIES,
            "VK_FORMAT_A4B4G4R4_UNORM_PACK16_EXT": FORMAT_PROPERTIES
        }
    }
    if extensions:
        block["extensions"] = {extension: 1 for extension in extensions}

    return {
        "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
        "capabilities": {"block": block},
        "profiles": {
            profile_name: {
                "version": 1,
                "api-version": api_version,
                "label": profile_name,
                "description": profile_name,
                "capabilities": ["block"]
            }
        }
    }


class TestCombineExtensions(unittest.TestCase):
    """Tests that the combine removes the capabilities of the extensions it removes."""

    def setUp(self):
        if not REGISTRY_PATH or not os.path.exists(REGISTRY_PATH):
            self.skipTest(f"Vulkan registry XML (vk.xml) not found at: {REGISTRY_PATH}")

    def combine(self, mode, profile_a, profile_b, api_version=None):
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            input_dir = temp_path / "input"
            input_dir.mkdir()
            with open(input_dir / "profile_a.json", "w", encoding="utf-8") as f:
                json.dump(profile_a, f)
            with open(input_dir / "profile_b.json", "w", encoding="utf-8") as f:
                json.dump(profile_b, f)

            output_path = temp_path / ("output" if mode == CombineMode.DIFFERENCE else "combined.json")
            args = argparse.Namespace(
                registry=REGISTRY_PATH,
                input=str(input_dir),
                output=str(output_path),
                mode=mode,
                profile_name="VP_TEST_combined",
                profile_api_version=api_version,
                api="vulkan",
                format="pretty",
                transform=None,
                validate=None
            )
            main_combine(args)

            if mode == CombineMode.DIFFERENCE:
                result = {}
                for name in ("profile_a", "profile_b"):
                    with open(output_path / (name + ".json"), "r", encoding="utf-8") as f:
                        result[name] = json.load(f)["capabilities"]["block"]
                return result

            with open(output_path, "r", encoding="utf-8") as f:
                return json.load(f)["capabilities"]["VP_TEST_combined_block"]

    def test_combine_intersection_removed_extension_capabilities(self):
        """
        An intersection removing the extensions of a profile removes their feature structure, formats and format structure.
        """
        profile_a = make_profile("VP_TEST_profile_a", "1.2.0", ["VK_EXT_4444_formats", "VK_EXT_image_drm_format_modifier"])
        profile_b = make_profile("VP_TEST_profile_b", "1.2.0", [])
        combined = self.combine(CombineMode.INTERSECTION, profile_a, profile_b)

        self.assertNotIn("extensions", combined)
        self.assertNotIn("features", combined)
        self.assertEqual(combined["formats"], {"VK_FORMAT_R8G8B8A8_UNORM": FORMAT_PROPERTIES})

    def test_combine_intersection_removed_promoted_extension_capabilities(self):
        """
        An intersection removing an extension promoted to core at the combined profile Vulkan version keeps the
        formats named by core name and removes the formats named by extension name, with the EXT suffix. The
        feature structure of VK_EXT_4444_formats wasn't promoted to Vulkan 1.3: it is removed with the extension.
        """
        profile_a = make_profile("VP_TEST_profile_a", "1.3.0", ["VK_EXT_4444_formats", "VK_EXT_image_drm_format_modifier"])
        profile_b = make_profile("VP_TEST_profile_b", "1.3.0", [])
        combined = self.combine(CombineMode.INTERSECTION, profile_a, profile_b)

        self.assertNotIn("extensions", combined)
        self.assertNotIn("features", combined)
        self.assertEqual(sorted(combined["formats"].keys()), ["VK_FORMAT_A4R4G4B4_UNORM_PACK16", "VK_FORMAT_R8G8B8A8_UNORM"])
        self.assertNotIn("VkDrmFormatModifierPropertiesListEXT", combined["formats"]["VK_FORMAT_R8G8B8A8_UNORM"])

    def test_combine_intersection_kept_extension_capabilities(self):
        """
        An intersection keeping the extensions keeps their capabilities.
        """
        extensions = ["VK_EXT_4444_formats", "VK_EXT_image_drm_format_modifier"]
        profile_a = make_profile("VP_TEST_profile_a", "1.2.0", extensions)
        profile_b = make_profile("VP_TEST_profile_b", "1.2.0", extensions)
        combined = self.combine(CombineMode.INTERSECTION, profile_a, profile_b)

        self.assertEqual(sorted(combined["extensions"].keys()), extensions)
        self.assertIn("VkPhysicalDevice4444FormatsFeaturesEXT", combined["features"])
        self.assertEqual(len(combined["formats"]), 3)
        self.assertIn("VkDrmFormatModifierPropertiesListEXT", combined["formats"]["VK_FORMAT_R8G8B8A8_UNORM"])

    def test_combine_union_lower_api_version_capabilities(self):
        """
        A union at a Vulkan version below the promotion of an extension no profile declares removes the formats
        and the feature structure of the extension, which aren't core at the combined profile Vulkan version.
        """
        profile_a = make_profile("VP_TEST_profile_a", "1.3.0", [])
        profile_b = make_profile("VP_TEST_profile_b", "1.3.0", [])
        combined = self.combine(CombineMode.UNION, profile_a, profile_b, api_version="1.2.0")

        self.assertNotIn("features", combined)
        self.assertEqual(combined["formats"], {"VK_FORMAT_R8G8B8A8_UNORM": FORMAT_PROPERTIES})

    def test_combine_intersection_depends_block_declares_extension(self):
        """
        An intersection writing a capability block with a 'depends' condition declares in this block the extensions
        of its capabilities, which the unconditional block also declares: a capability defined by an extension
        requires the capability block defining it to declare the extension.
        """
        def make_depends_profile(profile_name, max_fragment_size_aspect_ratio):
            return {
                "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
                "capabilities": {
                    "block": {
                        "extensions": {"VK_KHR_fragment_shading_rate": 1},
                        "features": {"VkPhysicalDeviceFragmentShadingRateFeaturesKHR": {"pipelineFragmentShadingRate": True}}
                    },
                    "geometry": {
                        "depends": "VkPhysicalDeviceFeatures::geometryShader",
                        "extensions": {"VK_KHR_fragment_shading_rate": 1},
                        "properties": {"VkPhysicalDeviceFragmentShadingRatePropertiesKHR": {"maxFragmentSizeAspectRatio": max_fragment_size_aspect_ratio}}
                    }
                },
                "profiles": {
                    profile_name: {
                        "version": 1,
                        "api-version": "1.2.0",
                        "label": profile_name,
                        "description": profile_name,
                        "capabilities": ["block", "geometry"]
                    }
                }
            }

        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            input_dir = temp_path / "input"
            input_dir.mkdir()
            for name, value in (("profile_a", 2), ("profile_b", 4)):
                with open(input_dir / (name + ".json"), "w", encoding="utf-8") as f:
                    json.dump(make_depends_profile("VP_TEST_" + name, value), f)
            output_path = temp_path / "combined.json"
            main_combine(argparse.Namespace(
                registry=REGISTRY_PATH, input=str(input_dir), output=str(output_path), mode=CombineMode.INTERSECTION,
                profile_name="VP_TEST_combined", profile_api_version=None, api="vulkan", format="pretty", transform=None, validate=None
            ))
            with open(output_path, "r", encoding="utf-8") as f:
                capabilities = json.load(f)["capabilities"]

        self.assertEqual(capabilities["VP_TEST_combined_block"]["extensions"], {"VK_KHR_fragment_shading_rate": 1})
        dependent_blocks = [block for name, block in capabilities.items() if name != "VP_TEST_combined_block"]
        self.assertEqual(len(dependent_blocks), 1)
        self.assertEqual(list(dependent_blocks[0].keys()), ["depends", "extensions", "properties"])
        self.assertEqual(dependent_blocks[0]["extensions"], {"VK_KHR_fragment_shading_rate": 1})
        self.assertEqual(dependent_blocks[0]["properties"], {"VkPhysicalDeviceFragmentShadingRatePropertiesKHR": {"maxFragmentSizeAspectRatio": 2}})

    def test_combine_difference_keeps_common_extension_of_differences(self):
        """
        A difference keeps a common extension when the capabilities it defines differ, and removes it otherwise.
        """
        extensions = ["VK_EXT_4444_formats", "VK_EXT_image_drm_format_modifier"]
        profile_a = make_profile("VP_TEST_profile_a", "1.2.0", extensions, formats_4444_feature=True)
        profile_b = make_profile("VP_TEST_profile_b", "1.2.0", extensions, formats_4444_feature=False)
        result = self.combine(CombineMode.DIFFERENCE, profile_a, profile_b)

        for name, value in (("profile_a", True), ("profile_b", False)):
            self.assertEqual(result[name]["features"], {"VkPhysicalDevice4444FormatsFeaturesEXT": {"formatA4R4G4B4": value}})
            self.assertEqual(result[name]["extensions"], {"VK_EXT_4444_formats": 1})
            self.assertNotIn("formats", result[name])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--registry", "-r", action="store", help="Path to vk.xml")
    args, unittest_args = parser.parse_known_args()

    if args.registry:
        REGISTRY_PATH = args.registry

    sys.argv = [sys.argv[0]] + unittest_args
    unittest.main()
