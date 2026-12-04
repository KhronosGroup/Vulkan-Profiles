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

import argparse
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

scripts_dir = Path(__file__).resolve().parent.parent
if str(scripts_dir) not in sys.path:
    sys.path.insert(0, str(scripts_dir))

from vulkan_object import VulkanObject
from source.vulkan_object_utils import initVulkanObject
from source.transform_utils import StripBits
from source.main_transform import transform_profiles_files
from source.main_library import main_library

PROFILES_FILE = {
    "$schema": "https://schema.khronos.org/vulkan/profiles-0.8-latest.json#",
    "capabilities": {
        "baseline": {
            "features": {
                "VkPhysicalDeviceFeatures": {
                    "robustBufferAccess": True,
                    "geometryShader": False,
                    "tessellationShader": False
                },
                "VkPhysicalDeviceVulkan11Features": {
                    "protectedMemory": False,
                    "samplerYcbcrConversion": False
                }
            },
            "properties": {
                "VkPhysicalDeviceProperties": {
                    "limits": {
                        "maxImageDimension2D": 4096,
                        "strictLines": False
                    }
                }
            }
        },
        "conditional": {
            "depends": "VkPhysicalDeviceVulkan11Features::protectedMemory",
            "features": {
                "VkPhysicalDeviceVulkan14Features": {
                    "pipelineProtectedAccess": True,
                    "hostImageCopy": False
                }
            }
        },
        "false_only": {
            "features": {
                "VkPhysicalDeviceVulkan12Features": {
                    "shaderFloat16": False
                }
            }
        }
    },
    "profiles": {
        "VP_TEST_false_features": {
            "version": 1,
            "api-version": "1.4.304",
            "label": "False features",
            "description": "Profile with features set to false",
            "capabilities": ["baseline", "conditional", "false_only"]
        }
    }
}


class TestTransformStripFalseFeatures(unittest.TestCase):
    registry_path = None

    @classmethod
    def setUpClass(cls):
        cls.vk: VulkanObject = initVulkanObject('vulkan', cls.registry_path)

    def test_strip_false_features(self):
        """The features set to false are removed, the other capabilities are kept."""
        json_files_dict = {"test.json": copy.deepcopy(PROFILES_FILE)}
        transform_profiles_files(self.vk, json_files_dict, strip_modes=[StripBits.FALSE_FEATURES])
        capabilities = json_files_dict["test.json"]["capabilities"]

        # 1. The features set to true MUST be kept, the structures left empty MUST be removed
        self.assertEqual(capabilities["baseline"]["features"], {"VkPhysicalDeviceFeatures": {"robustBufferAccess": True}})

        # 2. The properties set to false MUST be kept: they are compared following their limittype
        self.assertEqual(capabilities["baseline"]["properties"], PROFILES_FILE["capabilities"]["baseline"]["properties"])

        # 3. The capability blocks with a 'depends' condition MUST keep their condition and their features set to true
        self.assertEqual(capabilities["conditional"], {
            "depends": "VkPhysicalDeviceVulkan11Features::protectedMemory",
            "features": {"VkPhysicalDeviceVulkan14Features": {"pipelineProtectedAccess": True}}
        })

        # 4. A capability block with only features set to false MUST lose its 'features' member
        self.assertEqual(capabilities["false_only"], {})

    def test_strip_false_features_not_requested(self):
        """Without 'false-features', the features set to false are kept."""
        json_files_dict = {"test.json": copy.deepcopy(PROFILES_FILE)}
        transform_profiles_files(self.vk, json_files_dict, strip_modes=[StripBits.HELPER_VALUES])
        self.assertEqual(json_files_dict["test.json"]["capabilities"]["baseline"]["features"],
                         PROFILES_FILE["capabilities"]["baseline"]["features"])

    def test_library_strip_false_features(self):
        """'vkprofiles library --strip' doesn't require the devices not to support the features set to false."""
        with tempfile.TemporaryDirectory() as temp_dir:
            input_dir = Path(temp_dir) / "input"
            output_dir = Path(temp_dir) / "output"
            input_dir.mkdir()
            output_dir.mkdir()
            with open(input_dir / "VP_TEST_false_features.json", "w", encoding="utf-8") as f:
                json.dump(PROFILES_FILE, f, indent=4)

            args = argparse.Namespace(input=str(input_dir), output=str(output_dir), registry=self.registry_path,
                                      strip=True, mode=['header-only'], output_filename='vulkan_profiles', config='release')
            main_library(args)

            generated = (output_dir / "vulkan_profiles.hpp").read_text(encoding="utf-8")

            # 1. The features set to true MUST be checked
            self.assertIn("robustBufferAccess == VK_TRUE", generated)
            self.assertIn("pipelineProtectedAccess == VK_TRUE", generated)

            # 2. The features set to false MUST NOT be checked
            for feature in ["geometryShader", "tessellationShader", "protectedMemory", "samplerYcbcrConversion",
                            "hostImageCopy", "shaderFloat16"]:
                self.assertNotIn(f"{feature} == VK_FALSE", generated)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--registry', '-r', action='store', required=False, help='Use specified registry file instead of vk.xml.')
    args, unparsed = parser.parse_known_args()
    TestTransformStripFalseFeatures.registry_path = args.registry
    unittest.main(argv=[sys.argv[0]] + unparsed)
